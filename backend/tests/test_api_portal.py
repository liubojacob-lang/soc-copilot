"""Tests for the Chinese API portal, content negotiation, and interactive docs."""

import re
import sys
from pathlib import Path

import pytest

# Ensure backend directory is importable
_BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from core.config import Settings


def test_api_docs_enabled_switch():
    """api_docs_enabled defaults to True in dev, False in prod, and respects explicit override."""
    assert Settings(environment="development", enable_api_docs=None).api_docs_enabled is True
    assert Settings(environment="development", enable_api_docs=False).api_docs_enabled is False
    assert Settings(environment="development", enable_api_docs=True).api_docs_enabled is True


def test_portal_and_docs_endpoints(monkeypatch: pytest.MonkeyPatch):
    """Verify GET / (HTML & JSON), /docs, /redoc, /openapi.json, and strict CSP compliance."""
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("ENABLE_API_DOCS", "true")

    from fastapi.testclient import TestClient

    import main as app_main

    client = TestClient(app_main.app)

    # 1. HTML portal via browser Accept header
    r_html = client.get("/", headers={"Accept": "text/html,application/xhtml+xml"})
    assert r_html.status_code == 200
    assert "text/html" in r_html.headers["content-type"]
    assert "SOC Copilot 后端 API 门户" in r_html.text
    assert r_html.headers.get("vary") == "Accept"
    # Verify route catalog introspection actually populated module cards (handles _IncludedRouter too)
    assert r_html.text.count('class="module-card"') >= 20
    assert "SIEM" in r_html.text
    assert "/api/v1/health" in r_html.text

    csp = r_html.headers.get("content-security-policy", "")
    m = re.search(r"'nonce-([^']+)'", csp)
    assert m is not None, f"Missing CSP nonce in header: {csp}"
    nonce = m.group(1)
    assert f'<style nonce="{nonce}">' in r_html.text
    assert f'<script nonce="{nonce}">' in r_html.text
    # Ensure strict production CSP compliance: zero inline style= or on*= attributes
    assert not re.search(r"\sstyle=", r_html.text)
    assert not re.search(r"\son(click|change|input|load)=", r_html.text)

    # 2. JSON root via Accept: application/json (backwards compatible)
    r_json = client.get("/", headers={"Accept": "application/json"})
    assert r_json.status_code == 200
    payload = r_json.json()
    assert payload["message"].startswith("SOC Copilot API v")
    assert payload["auth"] == "enabled"
    assert payload["status"] == "ok"
    assert payload["health"] == "/api/v1/health"

    # 3. JSON root via ?format=json even when Accept includes text/html
    r_fmt = client.get("/?format=json", headers={"Accept": "text/html"})
    assert r_fmt.status_code == 200
    assert r_fmt.json()["auth"] == "enabled"

    # 4. Branded Swagger UI, ReDoc, and OpenAPI schema (when enabled)
    if app_main._docs_enabled:
        r_docs = client.get("/docs")
        assert r_docs.status_code == 200
        assert "SwaggerUIBundle" in r_docs.text
        assert "SOC Copilot API" in r_docs.text
        docs_csp = r_docs.headers.get("content-security-policy", "")
        assert "'unsafe-inline'" in docs_csp
        assert "'nonce-" not in docs_csp
        assert "worker-src 'self' blob:" in docs_csp

        r_redoc = client.get("/redoc")
        assert r_redoc.status_code == 200
        assert "redoc.standalone.js" in r_redoc.text

        r_oa = client.get("/openapi.json")
        assert r_oa.status_code == 200
        oa = r_oa.json()
        assert len(oa.get("paths", {})) > 50
        assert len(oa.get("tags", [])) >= 30
