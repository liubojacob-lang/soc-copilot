"""Unit tests for SOAR response plugin security hardening (AD disable & Firewall block)."""

from __future__ import annotations

import base64
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from playbook_engine.v7_dag.base_node import NodeExecutionContext
from playbook_engine.v7_dag.plugins.ad_disable_account import (
    ADDisableAccountNode,
    _validate_target_host,
    _validate_username,
)
from playbook_engine.v7_dag.plugins.firewall_block_ip import (
    FirewallBlockIPNode,
    _validate_address_group,
)


def _make_context(
    node_id: str,
    input_json: dict,
    secrets: dict | None = None,
    mode: str = "apply",
) -> NodeExecutionContext:
    return NodeExecutionContext(
        run_id="run-sec-001",
        node_id=node_id,
        node_name=node_id,
        input_json=input_json,
        secrets=secrets or {},
        mode=mode,
    )


class TestADDisableAccountSecurity:
    """Verify WinRM PowerShell injection mitigations in ADDisableAccountNode."""

    @pytest.mark.parametrize(
        "bad_username",
        [
            'admin"; whoami; #',
            "user$(calc.exe)",
            "user`id`",
            "user | Get-Process",
            "user\nDisable-ADAccount admin",
            "user with spaces",
            "admin' OR '1'='1",
            "a" * 65,
        ],
    )
    def test_rejects_malicious_username(self, bad_username: str):
        node = ADDisableAccountNode()
        with pytest.raises(ValueError, match="Invalid username"):
            node.validate_input({"username": bad_username})
        with pytest.raises(ValueError, match="Invalid username"):
            _validate_username(bad_username)

    @pytest.mark.parametrize(
        "bad_host",
        [
            "dc01; calc.exe",
            "dc01 -ScriptBlock { whoami }",
            "dc01`nwhoami",
            "ldaps://dc01.corp.local/evil?x=1",
            "-badhost.corp.local",
        ],
    )
    def test_rejects_malicious_target_host(self, bad_host: str):
        node = ADDisableAccountNode()
        with pytest.raises(ValueError, match="Invalid target_host"):
            node.validate_input({"username": "j.doe", "domain_controller": bad_host})
        with pytest.raises(ValueError, match="Invalid target_host"):
            _validate_target_host(bad_host)

    @pytest.mark.parametrize(
        ("raw_host", "expected"),
        [
            ("dc01.corp.local", "dc01.corp.local"),
            ("10.0.0.10", "10.0.0.10"),
            ("ldaps://dc01.corp.local:636", "dc01.corp.local"),
        ],
    )
    def test_accepts_valid_target_host(self, raw_host: str, expected: str):
        assert _validate_target_host(raw_host) == expected

    @pytest.mark.asyncio
    async def test_winrm_uses_encoded_command_and_env_without_interpolation(self):
        node = ADDisableAccountNode()
        ctx = _make_context(
            "ad_disable_account",
            {"username": "j.doe", "reason": 'incident "high"; $(whoami)'},
            secrets={
                "AD_LDAP_SERVER": "dc01.corp.local",
                "AD_BIND_USER": "CORP\\svc_soc",
                "AD_BIND_PASSWORD": 'S3cr3t"$Pass;whoami',
                "AD_DOMAIN": "corp.local",
            },
        )

        mock_proc = MagicMock()
        mock_proc.returncode = 0
        mock_proc.communicate = AsyncMock(
            return_value=(b"CN=John Doe,OU=Users,DC=corp,DC=local\n", b"")
        )

        with patch(
            "asyncio.create_subprocess_exec", new=AsyncMock(return_value=mock_proc)
        ) as mock_exec:
            result = await node._disable_via_winrm(
                target_host="dc01.corp.local",
                domain="corp.local",
                username="j.doe",
                reason='incident "high"; $(whoami)',
                bind_user="CORP\\svc_soc",
                bind_password='S3cr3t"$Pass;whoami',
                context=ctx,
            )

        assert result["user_dn"] == "CN=John Doe,OU=Users,DC=corp,DC=local"
        assert result["transport"] == "winrm"

        args, kwargs = mock_exec.call_args
        assert args[0] == "pwsh"
        assert "-EncodedCommand" in args
        assert "-Command" not in args

        # Verify the decoded PowerShell script is static and contains no secrets/inputs
        encoded_payload = args[args.index("-EncodedCommand") + 1]
        decoded_script = base64.b64decode(encoded_payload).decode("utf-16-le")
        assert 'S3cr3t"$Pass;whoami' not in decoded_script
        assert "j.doe" not in decoded_script
        assert "dc01.corp.local" not in decoded_script
        assert "$(whoami)" not in decoded_script
        assert "$env:SOC_AD_BIND_PASSWORD" in decoded_script
        assert "-ArgumentList $env:SOC_AD_USERNAME, $env:SOC_AD_DESCRIPTION" in decoded_script

        # Verify dynamic values are passed strictly via env
        env = kwargs["env"]
        assert env["SOC_AD_TARGET_HOST"] == "dc01.corp.local"
        assert env["SOC_AD_USERNAME"] == "j.doe"
        assert env["SOC_AD_BIND_PASSWORD"] == 'S3cr3t"$Pass;whoami'

    @pytest.mark.asyncio
    async def test_winrm_direct_call_rejects_injection_payload(self):
        node = ADDisableAccountNode()
        ctx = _make_context("ad_disable_account", {"username": "ok"})
        with pytest.raises(ValueError, match="Invalid username"):
            await node._disable_via_winrm(
                target_host="dc01.corp.local",
                domain="corp.local",
                username='victim"; calc.exe; #',
                reason="test",
                bind_user="CORP\\svc",
                bind_password="pw",
                context=ctx,
            )


class TestFirewallBlockIPSecurity:
    """Verify TLS default, address_group whitelist, and duration_min warning."""

    @pytest.mark.parametrize(
        "bad_group",
        [
            "blocked']|//*",
            "../admin",
            "group name",
            "blocked;drop",
            "",
        ],
    )
    def test_rejects_malicious_address_group(self, bad_group: str):
        node = FirewallBlockIPNode()
        with pytest.raises(ValueError, match="Invalid address_group"):
            node.validate_input(
                {"ip": "203.0.113.10", "platform": "paloalto", "address_group": bad_group}
            )
        with pytest.raises(ValueError, match="Invalid address_group"):
            _validate_address_group(bad_group)

    @pytest.mark.asyncio
    async def test_paloalto_defaults_verify_ssl_true_and_warns_duration(self):
        node = FirewallBlockIPNode()
        ctx = _make_context(
            "firewall_block_ip",
            {
                "ip": "203.0.113.10",
                "platform": "paloalto",
                "firewall_url": "https://fw.example.com/api/",
                "address_group": "soc-blocked_01",
                "duration_min": 60,
            },
            secrets={"FW_API_KEY": "test-fw-key"},
        )

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.text = "<response status='success'/>"

        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=mock_resp)
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        verify_flags: list[bool] = []

        def fake_async_client(*args, **kwargs):
            verify_flags.append(kwargs.get("verify"))
            return mock_client

        with (
            patch.object(FirewallBlockIPNode, "_validate_url_safe", return_value=(True, "")),
            patch("httpx.AsyncClient", side_effect=fake_async_client),
        ):
            result = await node.execute(ctx)

        assert result["status"] == "success"
        assert result["blocked"] is True
        assert result["auto_unblock_supported"] is False
        assert "warning" in result
        assert "automatic firewall unblocking is not implemented" in result["warning"]
        # Both set-config and commit clients default to verify=True
        assert verify_flags == [True, True]

    @pytest.mark.asyncio
    async def test_fortinet_defaults_verify_ssl_true(self):
        node = FirewallBlockIPNode()
        ctx = _make_context(
            "firewall_block_ip",
            {
                "ip": "198.51.100.7",
                "platform": "fortinet",
                "firewall_url": "https://fgt.example.com",
                "address_group": "blocked_ips",
            },
            secrets={"FW_API_KEY": "test-fgt-key"},
        )

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.text = '{"status": "success"}'

        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=mock_resp)
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        verify_flags: list[bool] = []

        def fake_async_client(*args, **kwargs):
            verify_flags.append(kwargs.get("verify"))
            return mock_client

        with (
            patch.object(FirewallBlockIPNode, "_validate_url_safe", return_value=(True, "")),
            patch("httpx.AsyncClient", side_effect=fake_async_client),
        ):
            result = await node.execute(ctx)

        assert result["status"] == "success"
        assert verify_flags == [True]
