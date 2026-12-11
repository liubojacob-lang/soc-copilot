"""Tests verifying Starlette LIFO middleware ordering and AuditMiddleware Pure ASGI behavior."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from starlette.middleware.base import BaseHTTPMiddleware

from core.security import create_access_token
from main import SetUserStateMiddleware, app
from middleware.audit_middleware import AuditMiddleware
from middleware.csrf_middleware import CSRFMiddleware
from middleware.metrics_auth_middleware import MetricsAuthMiddleware
from middleware.security_headers import SecurityHeadersMiddleware
from middleware.trace_middleware import TraceIDMiddleware


class TestMiddlewareStackOrdering:
    """Verify outer-to-inner middleware order in main.app (Starlette LIFO)."""

    def test_audit_middleware_is_pure_asgi(self):
        assert not issubclass(AuditMiddleware, BaseHTTPMiddleware)

    def test_outer_middlewares_wrap_inner_guards_and_audit(self):
        # In Starlette, app.user_middleware[0] is the OUTERMOST middleware
        # (last registered via app.add_middleware).
        classes = [m.cls for m in app.user_middleware]

        from fastapi.middleware.cors import CORSMiddleware

        idx_cors = classes.index(CORSMiddleware)
        idx_sec_headers = classes.index(SecurityHeadersMiddleware)
        idx_trace = classes.index(TraceIDMiddleware)
        idx_user_state = classes.index(SetUserStateMiddleware)
        idx_audit = classes.index(AuditMiddleware)
        idx_csrf = classes.index(CSRFMiddleware)
        idx_metrics = classes.index(MetricsAuthMiddleware)

        assert idx_cors < idx_sec_headers < idx_trace < idx_user_state < idx_audit
        assert idx_audit < idx_csrf
        assert idx_audit < idx_metrics


class TestEarlyRejectionHeadersAndAuditAttribution:
    """Verify 403/401 early rejections carry security/CORS/trace headers and audit captures user_id & trace_id."""

    @pytest.mark.asyncio
    async def test_csrf_403_has_security_cors_and_trace_headers(self):
        transport = ASGITransport(app=app)
        with patch("middleware.audit_middleware.AuditRepository") as mock_repo_cls:
            mock_repo = AsyncMock()
            mock_repo_cls.return_value = mock_repo

            async with AsyncClient(transport=transport, base_url="http://test") as ac:
                resp = await ac.post(
                    "/api/v1/cases",
                    headers={"Origin": "http://localhost:13000"},
                    json={"title": "csrf-probe"},
                )

        assert resp.status_code == 403
        assert resp.headers.get("x-content-type-options") == "nosniff"
        assert resp.headers.get("x-frame-options") == "DENY"
        assert resp.headers.get("x-trace-id", "").startswith("tr_")
        assert "access-control-allow-origin" in resp.headers

    @pytest.mark.asyncio
    async def test_metrics_401_has_security_cors_and_trace_headers(self):
        transport = ASGITransport(app=app)
        with patch("middleware.metrics_auth_middleware.settings") as mock_settings:
            mock_settings.metrics_token = "expected-scrape-token"
            mock_settings.environment = "test"

            async with AsyncClient(transport=transport, base_url="http://test") as ac:
                resp = await ac.get(
                    "/metrics",
                    headers={"Origin": "http://localhost:13000"},
                )

        assert resp.status_code == 401
        assert resp.headers.get("www-authenticate") == "Bearer"
        assert resp.headers.get("x-content-type-options") == "nosniff"
        assert resp.headers.get("x-frame-options") == "DENY"
        assert resp.headers.get("x-trace-id", "").startswith("tr_")
        assert "access-control-allow-origin" in resp.headers

    @pytest.mark.asyncio
    async def test_audit_middleware_captures_user_id_and_trace_id(self):
        token = create_access_token(
            data={"sub": "user-audit-42", "username": "auditor", "role": "analyst"}
        )
        transport = ASGITransport(app=app)

        with patch("middleware.audit_middleware.AuditRepository") as mock_repo_cls:
            mock_repo = AsyncMock()
            mock_repo_cls.return_value = mock_repo

            async with AsyncClient(transport=transport, base_url="http://test") as ac:
                resp = await ac.get(
                    "/api/v1/definitely-not-a-route",
                    headers={
                        "Authorization": f"Bearer {token}",
                        "X-Trace-ID": "tr_custom_audit_trace_01",
                    },
                )

        assert resp.status_code == 404
        assert resp.headers.get("x-trace-id") == "tr_custom_audit_trace_01"
        assert mock_repo.create.await_count == 1
        kwargs = mock_repo.create.await_args.kwargs
        assert kwargs["user_id"] == "user-audit-42"
        assert kwargs["extra_json"]["trace_id"] == "tr_custom_audit_trace_01"
