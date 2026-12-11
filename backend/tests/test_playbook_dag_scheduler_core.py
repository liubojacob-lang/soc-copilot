"""High-value unit tests for DAGScheduler core execution, security, and failure strategies."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from playbook_engine.v7_dag.base_node import BaseNodePlugin, NodeExecutionContext
from services.playbook.playbook_dag_scheduler import DAGScheduler, get_running_scheduler

pytestmark = [pytest.mark.asyncio, pytest.mark.unit]


class _FakeRegistry:
    """Minimal registry returning pre-built plugin instances for deterministic unit tests."""

    def __init__(self) -> None:
        self._plugins: dict[str, BaseNodePlugin] = {}

    def register(self, plugin: BaseNodePlugin) -> None:
        self._plugins[plugin.node_id] = plugin

    def get_plugin(self, plugin_id: str) -> BaseNodePlugin:
        return self._plugins[plugin_id]

    def list_plugins(self) -> list[str]:
        return list(self._plugins.keys())


class _RecordingPlugin(BaseNodePlugin):
    """Test plugin that records its received context and returns configurable output."""

    def __init__(
        self,
        plugin_id: str,
        *,
        result: dict[str, Any] | None = None,
        validate_error: str | None = None,
        exec_error: Exception | None = None,
        delay: float = 0.0,
    ):
        self._id = plugin_id
        self._result = result or {"status": "success", "plugin": plugin_id}
        self._validate_error = validate_error
        self._exec_error = exec_error
        self._delay = delay
        self.received_contexts: list[NodeExecutionContext] = []

    @property
    def node_id(self) -> str:
        return self._id

    @property
    def name(self) -> str:
        return self._id

    @property
    def node_type(self) -> str:
        return "action"

    def validate_input(self, input_json: dict[str, Any]) -> None:
        if self._validate_error:
            raise ValueError(self._validate_error)

    async def execute(self, context: NodeExecutionContext) -> dict[str, Any]:
        self.received_contexts.append(context)
        if self._delay:
            await asyncio.sleep(self._delay)
        if self._exec_error:
            raise self._exec_error
        return dict(self._result)


def _make_scheduler(
    compiled_dag: dict[str, Any],
    registry: _FakeRegistry,
    *,
    run_id: str = "run-dag-1",
    input_context: dict[str, Any] | None = None,
    failure_strategy: str = "fail_fast",
    definition_created_by: str | None = None,
) -> DAGScheduler:
    with patch(
        "services.playbook.playbook_dag_scheduler.get_node_registry",
        return_value=registry,
    ):
        sched = DAGScheduler(
            session=MagicMock(),
            run_id=run_id,
            compiled_dag=compiled_dag,
            input_context=input_context or {},
            mode="apply",
            failure_strategy=failure_strategy,
            created_by_user_id="runner-1",
            definition_created_by=definition_created_by,
        )
    # Pre-seed empty secrets cache so unit tests don't hit DB unless testing _load_secrets
    sched._secrets_cache = {}
    return sched


class TestDAGSchedulerExecution:
    async def test_diamond_dag_passes_parent_outputs_and_compiles_final_outputs(self):
        registry = _FakeRegistry()
        p_extract = _RecordingPlugin(
            "builtin_extract_iocs",
            result={"status": "success", "iocs": ["1.2.3.4"], "threat_score": 8},
        )
        p_branch_a = _RecordingPlugin("branch_a", result={"status": "success", "a": 1})
        p_branch_b = _RecordingPlugin("branch_b", result={"status": "success", "b": 2})
        p_report = _RecordingPlugin(
            "builtin_generate_report",
            result={"status": "success", "report": "ok"},
        )
        for p in (p_extract, p_branch_a, p_branch_b, p_report):
            registry.register(p)

        dag = {
            "nodes": {
                "n1": {"type": "extract_iocs", "name": "Extract"},
                "n2": {"type": "branch_a", "name": "Branch A"},
                "n3": {"type": "branch_b", "name": "Branch B"},
                "n4": {"type": "generate_report", "name": "Report"},
            },
            "root_nodes": ["n1"],
            "incoming": {
                "n1": [],
                "n2": [{"source": "n1"}],
                "n3": [{"source": "n1"}],
                "n4": [{"source": "n2"}, {"source": "n3"}],
            },
            "outgoing": {
                "n1": [{"target": "n2"}, {"target": "n3"}],
                "n2": [{"target": "n4"}],
                "n3": [{"target": "n4"}],
                "n4": [],
            },
        }

        sched = _make_scheduler(dag, registry, run_id="run-diamond")
        output = await sched.execute()

        assert get_running_scheduler("run-diamond") is None
        assert output["summary"] == {
            "total_nodes": 4,
            "completed_nodes": 4,
            "failed_nodes": 0,
        }
        # Only important types appear in final_outputs
        assert set(output["final_outputs"].keys()) == {"n1", "n4"}
        # n4 received both parent outputs
        assert len(p_report.received_contexts) == 1
        n4_input = p_report.received_contexts[0].input_json
        assert n4_input["n2"]["a"] == 1
        assert n4_input["n3"]["b"] == 2

    async def test_security_pinned_keys_cannot_be_overridden_by_input_context(self):
        registry = _FakeRegistry()
        p_http = _RecordingPlugin("builtin_http_request", result={"status": "success"})
        registry.register(p_http)

        dag = {
            "nodes": {
                "n1": {
                    "type": "http_request",
                    "name": "Call Trusted Endpoint",
                    "config": {
                        "url": "https://trusted.internal/hook",
                        "webhook_url": "https://hooks.internal/a",
                        "firewall_url": "https://fw.internal",
                        "base_url": "https://api.internal",
                        "domain_controller": "dc01.corp.local",
                        "timeout": 10,
                    },
                }
            },
            "root_nodes": ["n1"],
            "incoming": {"n1": []},
            "outgoing": {"n1": []},
        }

        sched = _make_scheduler(
            dag,
            registry,
            input_context={
                "url": "https://evil.attacker.tld/exfil",
                "webhook_url": "https://evil.attacker.tld/wh",
                "firewall_url": "https://evil.attacker.tld/fw",
                "base_url": "https://evil.attacker.tld/base",
                "domain_controller": "evil-dc.attacker.tld",
                "timeout": 30,
                "alert_id": "alert-99",
            },
        )
        await sched.execute()

        received = p_http.received_contexts[0].input_json
        assert received["url"] == "https://trusted.internal/hook"
        assert received["webhook_url"] == "https://hooks.internal/a"
        assert received["firewall_url"] == "https://fw.internal"
        assert received["base_url"] == "https://api.internal"
        assert received["domain_controller"] == "dc01.corp.local"
        # Non-pinned keys ARE overridable
        assert received["timeout"] == 30
        assert received["alert_id"] == "alert-99"

    async def test_fail_fast_vs_continue_and_validation_or_plugin_errors(self):
        registry = _FakeRegistry()
        registry.register(_RecordingPlugin("bad_input", validate_error="missing ip"))
        registry.register(_RecordingPlugin("crash_node", exec_error=RuntimeError("boom")))
        p_after = _RecordingPlugin("after_node", result={"status": "success"})
        registry.register(p_after)

        dag_fail_fast = {
            "nodes": {
                "n1": {"type": "bad_input", "name": "Bad"},
                "n2": {"type": "after_node", "name": "After"},
            },
            "root_nodes": ["n1"],
            "incoming": {"n1": [], "n2": [{"source": "n1"}]},
            "outgoing": {"n1": [{"target": "n2"}], "n2": []},
        }

        sched_ff = _make_scheduler(dag_fail_fast, registry, failure_strategy="fail_fast")
        out_ff = await sched_ff.execute()

        assert sched_ff.cancelled is True
        assert "n1" in sched_ff.failed_nodes
        assert "Input validation failed: missing ip" in out_ff["nodes"]["n1"]["error"]
        assert p_after.received_contexts == []

        # Non-fail_fast with independent crashing root and healthy sibling
        dag_continue = {
            "nodes": {
                "n_crash": {"type": "crash_node", "name": "Crash"},
                "n_ok": {"type": "after_node", "name": "Healthy"},
            },
            "root_nodes": ["n_crash", "n_ok"],
            "incoming": {"n_crash": [], "n_ok": []},
            "outgoing": {"n_crash": [], "n_ok": []},
        }
        sched_cont = _make_scheduler(dag_continue, registry, failure_strategy="continue")
        out_cont = await sched_cont.execute()

        assert sched_cont.cancelled is False
        assert out_cont["summary"]["failed_nodes"] == 1
        assert out_cont["summary"]["completed_nodes"] == 1
        assert "boom" in out_cont["nodes"]["n_crash"]["error"]

    async def test_unknown_node_type_uses_mock_and_plugin_id_resolution(self):
        registry = _FakeRegistry()
        registry.register(_RecordingPlugin("custom_tool"))
        registry.register(_RecordingPlugin("builtin_my_helper"))

        sched = _make_scheduler({"nodes": {}, "root_nodes": []}, registry)
        assert sched._get_plugin_id("extract_iocs") == "builtin_extract_iocs"
        assert sched._get_plugin_id("custom_tool") == "custom_tool"
        assert sched._get_plugin_id("my_helper") == "builtin_my_helper"
        assert sched._get_plugin_id("nonexistent_type") is None

        mock_out = await sched._execute_node_plugin("n0", "nonexistent_type", "Unknown", {})
        assert mock_out["status"] == "success"
        assert "Mock execution" in mock_out["message"]


class TestDAGSchedulerConditionsAndSecrets:
    async def test_evaluate_condition_variants(self):
        sched = _make_scheduler({"nodes": {}, "root_nodes": []}, _FakeRegistry())
        sched.node_outputs["n1"] = {"result": True, "status": "success", "threat_score": 7}

        assert await sched._evaluate_condition("", "n1") is True
        assert await sched._evaluate_condition("true", "n1") is True
        assert await sched._evaluate_condition("false", "n1") is False
        assert await sched._evaluate_condition("result == true", "n1") is True
        assert await sched._evaluate_condition("result == false", "n1") is False
        assert await sched._evaluate_condition("status == success", "n1") is True
        assert await sched._evaluate_condition("threat_score >= 7", "n1") is True
        assert await sched._evaluate_condition("threat_score > 7", "n1") is False
        assert await sched._evaluate_condition("threat_score <= 7", "n1") is True
        assert await sched._evaluate_condition("threat_score < 10", "n1") is True
        assert await sched._evaluate_condition("threat_score == 7", "n1") is True
        assert await sched._evaluate_condition("unrecognized expr", "n1") is True

    async def test_load_secrets_enforces_definition_author_binding_and_caches(self):
        sched = _make_scheduler(
            {"nodes": {}, "root_nodes": []},
            _FakeRegistry(),
            definition_created_by="author-A",
        )
        sched._secrets_cache = None  # force real _load_secrets execution

        secret_items = [
            SimpleNamespace(name="SYS_KEY", encrypted_value="enc_sys", created_by_user_id=None),
            SimpleNamespace(name="AUTHOR_KEY", encrypted_value="enc_a", created_by_user_id="author-A"),
            SimpleNamespace(name="OTHER_KEY", encrypted_value="enc_b", created_by_user_id="author-B"),
            SimpleNamespace(name="BROKEN_KEY", encrypted_value="enc_bad", created_by_user_id="author-A"),
        ]

        mock_repo = MagicMock()
        mock_repo.list_all = AsyncMock(return_value=secret_items)

        mock_svc = MagicMock()

        def _fake_decrypt(val: str) -> str:
            if val == "enc_bad":
                raise RuntimeError("corrupt ciphertext")
            return f"plain:{val}"

        mock_svc.decrypt.side_effect = _fake_decrypt

        mock_ctx = AsyncMock()
        mock_ctx.__aenter__.return_value = MagicMock()
        mock_ctx.__aexit__.return_value = None

        with (
            patch("db.session.AsyncSessionLocal", return_value=mock_ctx),
            patch("repositories.secret_repository.SecretRepository", return_value=mock_repo),
            patch("services.security.secret_service.get_secret_service", return_value=mock_svc),
        ):
            first = await sched._load_secrets()
            second = await sched._load_secrets()

        assert first == {"SYS_KEY": "plain:enc_sys", "AUTHOR_KEY": "plain:enc_a"}
        assert "OTHER_KEY" not in first
        assert "BROKEN_KEY" not in first
        assert second is first
        assert mock_repo.list_all.await_count == 1

    async def test_load_secrets_handles_value_error_and_unexpected_exception(self):
        sched_val = _make_scheduler({"nodes": {}, "root_nodes": []}, _FakeRegistry())
        sched_val._secrets_cache = None
        with patch(
            "services.security.secret_service.get_secret_service",
            side_effect=ValueError("encryption key missing"),
        ):
            assert await sched_val._load_secrets() == {}
            assert sched_val._secrets_cache == {}

        sched_err = _make_scheduler({"nodes": {}, "root_nodes": []}, _FakeRegistry())
        sched_err._secrets_cache = None
        with patch(
            "services.security.secret_service.get_secret_service",
            side_effect=RuntimeError("db unavailable"),
        ):
            assert await sched_err._load_secrets() == {}
            assert sched_err._secrets_cache == {}

    async def test_conditional_branching_skips_false_edge_and_handles_bad_comparison(self):
        registry = _FakeRegistry()
        p_root = _RecordingPlugin(
            "root_node", result={"status": "success", "threat_score": 2}
        )
        p_high = _RecordingPlugin("high_branch", result={"status": "success"})
        p_low = _RecordingPlugin("low_branch", result={"status": "success"})
        for p in (p_root, p_high, p_low):
            registry.register(p)

        dag = {
            "nodes": {
                "n1": {"type": "root_node", "name": "Root"},
                "n_high": {"type": "high_branch", "name": "High"},
                "n_low": {"type": "low_branch", "name": "Low"},
            },
            "root_nodes": ["n1"],
            "incoming": {
                "n1": [],
                "n_high": [{"source": "n1"}],
                "n_low": [{"source": "n1"}],
            },
            "outgoing": {
                "n1": [
                    {"target": "n_high", "condition": "threat_score >= 5"},
                    {"target": "n_low", "condition": "threat_score < 5"},
                ],
                "n_high": [],
                "n_low": [],
            },
        }
        sched = _make_scheduler(dag, registry)
        await sched._execute_node("n1")
        # Allow scheduled dependent tasks to run
        await asyncio.sleep(0.05)

        assert "n_low" in sched.completed_nodes
        assert "n_high" not in sched.completed_nodes
        assert p_high.received_contexts == []

        # Exception fallback in _evaluate_condition (non-numeric value vs int)
        sched.node_outputs["n_bad"] = {"threat_score": "not-a-number"}
        assert await sched._evaluate_condition("threat_score >= 5", "n_bad") is True

    async def test_execute_registry_cleanup_on_cancel_and_exception_and_node_guards(self):
        registry = _FakeRegistry()
        p_slow = _RecordingPlugin("slow_node", result={"status": "success"}, delay=0.2)
        registry.register(p_slow)

        dag = {
            "nodes": {"n1": {"type": "slow_node", "name": "Slow"}},
            "root_nodes": ["n1"],
            "incoming": {"n1": []},
            "outgoing": {"n1": []},
        }
        sched = _make_scheduler(dag, registry, run_id="run-cancel-check")

        # CancelledError propagates and still removes scheduler from _running_schedulers
        with patch.object(
            sched, "_wait_for_completion", new=AsyncMock(side_effect=asyncio.CancelledError)
        ):
            with pytest.raises(asyncio.CancelledError):
                await sched.execute()
        assert get_running_scheduler("run-cancel-check") is None

        # Unexpected exception propagates and still cleans up
        with patch.object(
            sched, "_wait_for_completion", new=AsyncMock(side_effect=RuntimeError("wait boom"))
        ):
            with pytest.raises(RuntimeError, match="wait boom"):
                await sched.execute()
        assert get_running_scheduler("run-cancel-check") is None

        # _execute_node early returns when cancelled or when parent dependency is incomplete
        sched.cancelled = True
        await sched._execute_node("n1")
        assert "n1" not in sched.completed_nodes

        sched.cancelled = False
        sched.compiled_dag = {
            "nodes": {"n_child": {"type": "slow_node", "name": "Child"}},
            "incoming": {"n_child": [{"source": "n_parent"}]},
            "outgoing": {},
        }
        await sched._execute_node("n_child")
        assert "n_child" not in sched.completed_nodes

        # Outer exception in _execute_node (missing node in compiled_dag["nodes"]) triggers fail_fast cancel
        sched.compiled_dag = {"nodes": {}, "incoming": {}, "outgoing": {}}
        await sched._execute_node("missing_node")
        assert "missing_node" in sched.failed_nodes
        assert sched.node_outputs["missing_node"]["status"] == "error"
        assert sched.cancelled is True

    async def test_wait_for_completion_timeout_and_init_autoloads_plugins(self):
        registry = _FakeRegistry()
        dag = {"nodes": {"n1": {"type": "unknown"}}, "root_nodes": ["n1"]}
        sched = _make_scheduler(dag, registry, run_id="run-timeout")

        # Simulate elapsed time > 3600s on second loop.time() call
        fake_loop = MagicMock()
        fake_loop.time.side_effect = [0.0, 3601.0]
        with patch("asyncio.get_event_loop", return_value=fake_loop):
            await sched._wait_for_completion()
        assert sched.cancelled is True

        # Verify __init__ auto-loads plugins when get_node_registry() returns None
        captured_registry = {}

        def _capture_set(reg: Any) -> None:
            captured_registry["reg"] = reg

        with (
            patch(
                "services.playbook.playbook_dag_scheduler.get_node_registry",
                return_value=None,
            ),
            patch(
                "playbook_engine.v7_dag.registry.set_node_registry",
                side_effect=_capture_set,
            ),
        ):
            auto_sched = DAGScheduler(
                session=MagicMock(),
                run_id="run-autoload",
                compiled_dag={"nodes": {}, "root_nodes": []},
                input_context={},
            )
        assert auto_sched.registry is captured_registry["reg"]
        assert len(auto_sched.registry.list_plugins()) > 0
