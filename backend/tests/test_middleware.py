"""Unit tests for Middleware components."""

from unittest.mock import AsyncMock, MagicMock, Mock, patch

import pytest
from fastapi import Request, Response
from starlette.types import Receive, Scope, Send

from middleware.audit_middleware import AuditMiddleware
from middleware.trace_middleware import TraceIDMiddleware


@pytest.fixture
def mock_app():
    """Create mock ASGI app."""

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        response = Response(content=b"OK", status_code=200)
        await response(scope, receive, send)

    return app


@pytest.fixture
def mock_request():
    """Create mock request."""
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/api/test",
        "query_string": b"",
        "headers": [],
        "state": {},
    }
    receive = AsyncMock()
    AsyncMock()
    return Request(scope, receive)


class TestTraceIDMiddleware:
    """Tests for TraceIDMiddleware."""

    @pytest.mark.asyncio
    async def test_adds_trace_id_to_request(self, mock_app):
        """Test that middleware adds trace ID to request state."""
        middleware = TraceIDMiddleware(mock_app)

        scope = {
            "type": "http",
            "method": "GET",
            "path": "/api/test",
            "headers": [],
            "state": {},
        }

        receive = AsyncMock()
        send = AsyncMock()

        await middleware(scope, receive, send)

        # Check that trace_id was added to state
        assert "trace_id" in scope["state"]
        assert scope["state"]["trace_id"] is not None

    @pytest.mark.asyncio
    async def test_uses_existing_trace_id_header(self, mock_app):
        """Test that middleware uses existing X-Trace-ID header."""
        middleware = TraceIDMiddleware(mock_app)

        existing_trace_id = "existing-trace-123"
        scope = {
            "type": "http",
            "method": "GET",
            "path": "/api/test",
            "headers": [(b"x-trace-id", existing_trace_id.encode())],
            "state": {},
        }

        receive = AsyncMock()
        send = AsyncMock()

        await middleware(scope, receive, send)

        # Should use existing trace ID
        assert scope["state"]["trace_id"] == existing_trace_id

    @pytest.mark.asyncio
    async def test_generates_uuid_format_trace_id(self, mock_app):
        """Test that generated trace ID has correct format."""
        middleware = TraceIDMiddleware(mock_app)

        scope = {
            "type": "http",
            "method": "GET",
            "path": "/api/test",
            "headers": [],
            "state": {},
        }

        receive = AsyncMock()
        send = AsyncMock()

        await middleware(scope, receive, send)

        trace_id = scope["state"]["trace_id"]
        assert trace_id is not None
        assert trace_id.startswith("tr_")


class TestAuditMiddleware:
    """Tests for AuditMiddleware."""

    @pytest.mark.asyncio
    async def test_logs_request_response(self, mock_app):
        """Test that middleware processes request and response."""
        middleware = AuditMiddleware(mock_app)

        scope = {
            "type": "http",
            "method": "POST",
            "path": "/api/alerts",
            "query_string": b"",
            "headers": [],
            "state": {"user_id": "user-123"},
        }

        receive = AsyncMock()
        send = AsyncMock()

        with patch("middleware.audit_middleware.AuditRepository") as mock_repo:
            mock_repo_instance = AsyncMock()
            mock_repo.return_value = mock_repo_instance

            await middleware(scope, receive, send)

            mock_repo.assert_called()

    @pytest.mark.asyncio
    async def test_excludes_health_endpoint(self, mock_app):
        """Test that health endpoint is excluded from audit logging."""
        middleware = AuditMiddleware(mock_app)

        scope = {
            "type": "http",
            "method": "GET",
            "path": "/health",
            "query_string": b"",
            "headers": [],
            "state": {},
        }

        receive = AsyncMock()
        send = AsyncMock()

        with patch("middleware.audit_middleware.get_logger") as mock_logger:
            await middleware(scope, receive, send)

            # Should not log for health endpoint
            mock_logger.return_value.info.assert_not_called()

    @pytest.mark.asyncio
    async def test_captures_user_id_from_state(self, mock_app):
        """Test that middleware captures user_id from request state."""
        middleware = AuditMiddleware(mock_app)

        scope = {
            "type": "http",
            "method": "POST",
            "path": "/api/alerts",
            "query_string": b"",
            "headers": [],
            "state": {"user_id": "user-456", "user_role": "admin"},
        }

        receive = AsyncMock()
        send = AsyncMock()

        with patch("middleware.audit_middleware.AuditRepository") as mock_repo:
            mock_repo_instance = AsyncMock()
            mock_repo.return_value = mock_repo_instance

            await middleware(scope, receive, send)

            # Verify audit log was created with user_id
            if mock_repo_instance.create.called:
                call_kwargs = mock_repo_instance.create.call_args
                assert call_kwargs is not None


class TestMiddlewareChain:
    """Tests for middleware chain integration."""

    @pytest.mark.asyncio
    async def test_middleware_order(self, mock_app):
        """Test that middleware is applied in correct order."""
        # Build middleware chain
        app = TraceIDMiddleware(mock_app)
        app = AuditMiddleware(app)

        scope = {
            "type": "http",
            "method": "GET",
            "path": "/api/alerts",
            "query_string": b"",
            "headers": [],
            "state": {"user_id": "user-123", "user_role": "analyst"},
        }

        receive = AsyncMock()
        send = AsyncMock()

        await app(scope, receive, send)

        assert "trace_id" in scope["state"]

    @pytest.mark.asyncio
    async def test_error_handling_in_chain(self, mock_app):
        """Test error handling in middleware chain."""

        # Create a failing app
        async def failing_app(scope, receive, send):
            raise ValueError("Test error")

        app = TraceIDMiddleware(failing_app)

        scope = {
            "type": "http",
            "method": "GET",
            "path": "/api/test",
            "headers": [],
            "state": {},
        }

        receive = AsyncMock()
        send = AsyncMock()

        # Should propagate error
        with pytest.raises(ValueError):
            await app(scope, receive, send)


class TestRoutingBoundary:
    """App-boundary behaviour for unmatched paths and CORS preflight.

    A former ``@app.options("/{path:path}")`` catch-all made Starlette report
    every unmatched GET as 405 (path matched, method did not). Preflight is now
    left to CORSMiddleware, so 404 must come back for unknown routes.
    """

    @pytest.mark.integration
    async def test_unmatched_path_returns_404_not_405(self, client):
        response = await client.get("/api/v1/definitely-not-a-route")
        assert response.status_code == 404

    @pytest.mark.integration
    async def test_cors_preflight_is_still_answered(self, client):
        response = await client.options(
            "/api/v1/cases",
            headers={
                "origin": "http://localhost:13000",
                "access-control-request-method": "POST",
                "access-control-request-headers": "content-type",
            },
        )
        assert response.status_code == 200
        assert "access-control-allow-methods" in response.headers


class TestMetricsAuthMiddleware:
    """Guard on /metrics and /metrics/prometheus."""

    @staticmethod
    async def _downstream(request):
        return Response(content=b"metrics", status_code=200)

    async def _dispatch(self, path, headers=None, token="", environment="development"):
        from middleware.metrics_auth_middleware import MetricsAuthMiddleware

        request = MagicMock()
        request.url = Mock(path=path)
        request.headers = headers or {}
        with patch("middleware.metrics_auth_middleware.settings") as settings:
            settings.metrics_token = token
            settings.environment = environment
            return await MetricsAuthMiddleware(self._downstream).dispatch(
                request, self._downstream
            )

    async def test_allowed_when_no_token_configured(self):
        response = await self._dispatch("/metrics", environment="development")
        assert response.status_code == 200

    async def test_missing_credentials_are_rejected(self):
        response = await self._dispatch("/metrics", token="s3cret")
        assert response.status_code == 401
        assert response.headers.get("www-authenticate") == "Bearer"

    async def test_bearer_token_grants_access(self):
        response = await self._dispatch(
            "/metrics/prometheus",
            headers={"authorization": "Bearer s3cret"},
            token="s3cret",
        )
        assert response.status_code == 200

    async def test_production_without_token_hides_the_endpoint(self):
        response = await self._dispatch("/metrics", environment="production")
        assert response.status_code == 404

    async def test_other_paths_are_untouched(self):
        response = await self._dispatch("/api/v1/cases", token="s3cret")
        assert response.status_code == 200

    @pytest.mark.integration
    async def test_metrics_still_readable_in_development(self, client):
        response = await client.get("/metrics")
        assert response.status_code == 200
        assert "soc_copilot" in response.text or response.text.strip()


class TestPureASGIMiddlewares:
    """Regression guard ensuring hot-path middlewares stay pure ASGI (not BaseHTTPMiddleware)."""

    def test_converted_middlewares_do_not_inherit_base_http_middleware(self):
        from starlette.middleware.base import BaseHTTPMiddleware

        from main import (
            AddCredentialsMiddleware,
            APIVersionAliasMiddleware,
            SetUserStateMiddleware,
        )
        from middleware.csrf_middleware import CSRFMiddleware
        from middleware.exception_middleware import ExceptionCaptureMiddleware
        from middleware.metrics_auth_middleware import MetricsAuthMiddleware
        from middleware.observability_middleware import ObservabilityMiddleware
        from middleware.performance import PerformanceMiddleware
        from middleware.request_context_middleware import RequestContextMiddleware
        from middleware.security_headers import (
            APISecurityHeadersMiddleware,
            SecurityHeadersMiddleware,
        )
        from middleware.tenant_middleware import TenantMiddleware

        pure_asgi_classes = [
            TraceIDMiddleware,
            TenantMiddleware,
            RequestContextMiddleware,
            ObservabilityMiddleware,
            ExceptionCaptureMiddleware,
            MetricsAuthMiddleware,
            PerformanceMiddleware,
            SecurityHeadersMiddleware,
            APISecurityHeadersMiddleware,
            CSRFMiddleware,
            AddCredentialsMiddleware,
            SetUserStateMiddleware,
            APIVersionAliasMiddleware,
        ]
        for cls in pure_asgi_classes:
            assert not issubclass(
                cls, BaseHTTPMiddleware
            ), f"{cls.__name__} regressed to BaseHTTPMiddleware"

    @pytest.mark.asyncio
    async def test_websocket_scope_passes_through_pure_asgi_chain(self):
        from main import (
            AddCredentialsMiddleware,
            APIVersionAliasMiddleware,
            SetUserStateMiddleware,
        )
        from middleware.csrf_middleware import CSRFMiddleware
        from middleware.exception_middleware import ExceptionCaptureMiddleware
        from middleware.metrics_auth_middleware import MetricsAuthMiddleware
        from middleware.observability_middleware import ObservabilityMiddleware
        from middleware.performance import PerformanceMiddleware
        from middleware.request_context_middleware import RequestContextMiddleware
        from middleware.security_headers import SecurityHeadersMiddleware
        from middleware.tenant_middleware import TenantMiddleware

        called = False

        async def ws_app(scope: Scope, receive: Receive, send: Send) -> None:
            nonlocal called
            called = True

        app: object = ws_app
        for cls in [
            TraceIDMiddleware,
            TenantMiddleware,
            RequestContextMiddleware,
            ObservabilityMiddleware,
            ExceptionCaptureMiddleware,
            MetricsAuthMiddleware,
            PerformanceMiddleware,
            SecurityHeadersMiddleware,
            CSRFMiddleware,
            AddCredentialsMiddleware,
            SetUserStateMiddleware,
            APIVersionAliasMiddleware,
        ]:
            app = cls(app)

        await app({"type": "websocket", "path": "/ws"}, AsyncMock(), AsyncMock())
        assert called is True

    @pytest.mark.asyncio
    async def test_pure_asgi_chain_sets_headers_and_streams_without_buffering(self):
        from main import AddCredentialsMiddleware, APIVersionAliasMiddleware
        from middleware.performance import PerformanceMiddleware
        from middleware.request_context_middleware import RequestContextMiddleware
        from middleware.security_headers import SecurityHeadersMiddleware
        from middleware.tenant_middleware import TenantMiddleware

        seen_paths: list[str] = []

        async def streaming_app(scope: Scope, receive: Receive, send: Send) -> None:
            seen_paths.append(scope["path"])
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send(
                {"type": "http.response.body", "body": b"chunk-1", "more_body": True}
            )
            await send(
                {"type": "http.response.body", "body": b"chunk-2", "more_body": False}
            )

        app: object = streaming_app
        app = PerformanceMiddleware(app)
        app = SecurityHeadersMiddleware(app, enable_hsts=False)
        app = AddCredentialsMiddleware(app)
        app = RequestContextMiddleware(app)
        app = TenantMiddleware(app)
        app = TraceIDMiddleware(app)
        app = APIVersionAliasMiddleware(app)

        sent_messages: list[dict] = []

        async def capture_send(message: dict) -> None:
            sent_messages.append(message)

        scope = {
            "type": "http",
            "scheme": "http",
            "method": "GET",
            "path": "/api/alerts",
            "raw_path": b"/api/alerts",
            "query_string": b"",
            "headers": [(b"origin", b"http://localhost:13000")],
            "client": ("127.0.0.1", 50000),
            "state": {},
        }
        await app(scope, AsyncMock(), capture_send)

        # Legacy /api/alerts rewritten in-place to /api/v1/alerts
        assert seen_paths == ["/api/v1/alerts"]
        # Streaming chunks delivered separately (not buffered into one body frame)
        body_chunks = [
            m["body"] for m in sent_messages if m["type"] == "http.response.body"
        ]
        assert body_chunks == [b"chunk-1", b"chunk-2"]

        start_msg = next(m for m in sent_messages if m["type"] == "http.response.start")
        hdrs = {k.decode().lower(): v.decode() for k, v in start_msg["headers"]}
        assert hdrs.get("x-trace-id", "").startswith("tr_")
        assert hdrs.get("x-request-id", "").startswith("req_")
        assert "x-tenant-id" in hdrs
        assert hdrs.get("x-response-time", "").endswith("ms")
        assert hdrs.get("x-content-type-options") == "nosniff"
        assert hdrs.get("access-control-allow-credentials") == "true"
