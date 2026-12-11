"""Unit tests for security-modules/log-forwarder/main.py."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

_FORWARDER_PATH = (
    Path(__file__).resolve().parent.parent.parent
    / "security-modules"
    / "log-forwarder"
    / "main.py"
)


def _load_forwarder_module():
    spec = importlib.util.spec_from_file_location("wazuh_log_forwarder", _FORWARDER_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def forwarder(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("WAZUH_API_PASSWORD", "test-wazuh-pw")
    monkeypatch.setenv("ELASTICSEARCH_PASSWORD", "test-es-pw")
    monkeypatch.setenv("SOC_COPILOT_API_URL", "http://soc-backend:8000/")
    monkeypatch.setenv("SOC_COPILOT_API_KEY", "test-api-key")
    monkeypatch.delenv("WAZUH_ALERTS_FILE", raising=False)
    mod = _load_forwarder_module()
    return mod.WazuhLogForwarder()


@pytest.mark.asyncio
async def test_send_alert_uses_security_alerts_ingest_path(forwarder):
    mock_resp = MagicMock(status_code=200, text='{"status": "ok"}')
    forwarder.http_client.post = AsyncMock(return_value=mock_resp)

    ok = await forwarder.send_alert_to_soc({"source": "wazuh", "event_id": "evt-1"})

    assert ok is True
    url = forwarder.http_client.post.await_args.args[0]
    assert url == "http://soc-backend:8000/api/v1/security-alerts/ingest"
    headers = forwarder.http_client.post.await_args.kwargs["headers"]
    assert headers["X-API-Key"] == "test-api-key"
    await forwarder.close()


@pytest.mark.asyncio
async def test_cursor_advances_and_deduplicates_alerts(forwarder):
    alert_1 = {
        "id": "wazuh-1",
        "@timestamp": "2026-12-09T10:00:00Z",
        "rule": {"id": "31101", "level": 12, "description": "SQLi", "groups": ["web"]},
        "agent": {"id": "001", "name": "web-01"},
    }
    alert_2 = {
        "id": "wazuh-2",
        "@timestamp": "2026-12-09T10:01:00Z",
        "rule": {"id": "31102", "level": 8, "description": "XSS", "groups": ["web"]},
        "agent": {"id": "001", "name": "web-01"},
    }

    forwarder.http_client.post = AsyncMock(
        return_value=MagicMock(status_code=200, text='{"status": "ok"}')
    )

    stats1 = await forwarder.forward_to_soc([alert_1, alert_2])
    assert stats1 == {"success": 2, "failed": 0, "skipped": 0}
    assert forwarder._last_timestamp == "2026-12-09T10:01:00Z"

    # Second batch with overlapping alert_1 & alert_2 should be skipped
    stats2 = await forwarder.forward_to_soc([alert_1, alert_2])
    assert stats2 == {"success": 0, "failed": 0, "skipped": 2}
    assert forwarder.http_client.post.await_count == 2

    # Next ES query uses the cursor instead of alert_time_window
    mock_es = AsyncMock()
    mock_es.search = AsyncMock(
        return_value={"hits": {"hits": [{"_source": alert_2}]}}
    )
    forwarder.es_client = mock_es

    fetched = await forwarder.fetch_new_alerts()
    assert fetched == []  # alert_2 already seen
    query_used = mock_es.search.await_args.kwargs["body"]
    assert query_used["query"]["range"]["@timestamp"]["gte"] == "2026-12-09T10:01:00Z"

    await forwarder.close()


@pytest.mark.asyncio
async def test_wazuh_fallback_uses_jwt_auth_not_nonexistent_endpoint(forwarder):
    forwarder.wazuh_http_client.post = AsyncMock(
        return_value=MagicMock(
            status_code=200,
            json=MagicMock(return_value={"data": {"token": "jwt-token-123"}}),
        )
    )
    forwarder.wazuh_http_client.get = AsyncMock(
        return_value=MagicMock(status_code=200, json=MagicMock(return_value={}))
    )

    alerts = await forwarder.fetch_from_wazuh_api()
    assert alerts == []
    auth_url = forwarder.wazuh_http_client.post.await_args.args[0]
    assert auth_url.endswith("/security/user/authenticate")
    status_url = forwarder.wazuh_http_client.get.await_args.args[0]
    assert status_url.endswith("/manager/status")
    assert (
        forwarder.wazuh_http_client.get.await_args.kwargs["headers"]["Authorization"]
        == "Bearer jwt-token-123"
    )
    await forwarder.close()


@pytest.mark.asyncio
async def test_close_closes_all_clients(forwarder):
    mock_es = AsyncMock()
    forwarder.es_client = mock_es
    forwarder.http_client.aclose = AsyncMock()
    forwarder.wazuh_http_client.aclose = AsyncMock()

    await forwarder.close()

    mock_es.close.assert_awaited_once()
    forwarder.http_client.aclose.assert_awaited_once()
    forwarder.wazuh_http_client.aclose.assert_awaited_once()
    assert forwarder.es_client is None
