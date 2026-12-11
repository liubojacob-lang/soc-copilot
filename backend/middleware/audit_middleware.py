"""Audit middleware for automatic request logging with sensitive data redaction."""

import time
from urllib.parse import parse_qsl

from fastapi import Request
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from core.logger import get_logger
from core.sensitive_data import redact_dict, redact_headers, redact_request_body
from repositories.audit_repository import AuditRepository
from utils.client_ip import get_client_ip

logger = get_logger(__name__)

# Paths to exclude from audit logging
# IMPORTANT: All versioned API paths must include the /api/v1/ prefix.
# The /api/* variants are kept for backward-compat with any unversioned endpoints.
EXCLUDED_PATHS = {
    "/api/auth/login",
    "/api/auth/refresh",
    "/api/auth/logout",
    "/api/v1/auth/login",  # versioned — fix for gap where /api/* pattern missed these
    "/api/v1/auth/refresh",
    "/api/v1/auth/logout",
    "/api/health",
    "/health",
    "/metrics",
    "/docs",
    "/openapi.json",
    "/redoc",
    "/api/audit-logs",
    "/api/audit-logs/stats",
    "/api/v1/audit-logs",
    "/api/v1/audit-logs/stats",
    "/favicon.ico",
    "/_next",
    "/static",
}

# Paths where request body should not be logged at all (credentials protection)
# IMPORTANT: Both /api/* and /api/v1/* must be listed — middleware checks exact prefix.
BODY_EXCLUDED_PATHS = {
    "/api/auth/login",
    "/api/auth/change-password",
    "/api/secrets",
    "/api/admin/secrets",
    "/api/v1/auth/login",  # Login credentials must never appear in audit logs
    "/api/v1/auth/change-password",  # Password change payloads must never appear in audit logs
    "/api/v1/secrets",
    "/api/v1/admin/secrets",
}


# Maximum body size to capture (in bytes)
MAX_BODY_SIZE = 100000

# Methods that typically have request bodies
METHODS_WITH_BODY = {"POST", "PUT", "PATCH", "DELETE"}


class AuditMiddleware:
    """Pure ASGI middleware to automatically log all API requests with redaction."""

    def __init__(self, app: ASGIApp):
        self.app = app
        self.excluded_paths = EXCLUDED_PATHS
        self.body_excluded_paths = BODY_EXCLUDED_PATHS

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        method = scope.get("method", "GET")

        # Skip excluded paths
        if any(path.startswith(excluded) for excluded in self.excluded_paths):
            await self.app(scope, receive, send)
            return

        start_time = time.time()
        headers = Headers(scope=scope)
        client_ip = self._get_client_ip(Request(scope))
        user_agent = headers.get("user-agent", "")
        content_type = headers.get("content-type", "")

        raw_query = scope.get("query_string", b"")
        query_dict = dict(parse_qsl(raw_query.decode("latin-1"), keep_blank_values=True))
        query_params = self._sanitize_params(query_dict)

        state = scope.setdefault("state", {})
        pre_user_id = state.get("user_id")
        pre_trace_id = state.get("trace_id")

        should_capture_body = method in METHODS_WITH_BODY and not any(
            path.startswith(excluded) for excluded in self.body_excluded_paths
        )

        body_too_large_msg: str | None = None
        if should_capture_body:
            try:
                content_length = int(headers.get("content-length", 0))
            except ValueError:
                content_length = 0
            if content_length > MAX_BODY_SIZE:
                body_too_large_msg = f"[body too large: {content_length} bytes]"
                should_capture_body = False

        body_chunks: list[bytes] = []
        captured_bytes = 0
        body_overflow = False

        async def receive_with_capture() -> Message:
            nonlocal captured_bytes, body_overflow
            message = await receive()
            if should_capture_body and isinstance(message, dict) and message.get("type") == "http.request":
                chunk = message.get("body", b"")
                if chunk:
                    if captured_bytes + len(chunk) <= MAX_BODY_SIZE:
                        body_chunks.append(chunk)
                        captured_bytes += len(chunk)
                    else:
                        body_overflow = True
            return message

        response_status: int | None = None
        response_headers: dict[str, str] | None = None

        async def send_with_capture(message: Message) -> None:
            nonlocal response_status, response_headers
            if isinstance(message, dict) and message.get("type") == "http.response.start":
                response_status = int(message.get("status", 200))
                response_headers = {
                    k.decode("latin-1"): v.decode("latin-1")
                    for k, v in message.get("headers", [])
                }
            await send(message)

        def _finalize_request_body() -> str | None:
            if body_too_large_msg is not None:
                return body_too_large_msg
            if body_overflow:
                return f"[body too large: >{MAX_BODY_SIZE} bytes]"
            if not body_chunks:
                return None
            try:
                return redact_request_body(
                    b"".join(body_chunks), content_type, MAX_BODY_SIZE
                )
            except Exception as e:
                logger.warning(f"Failed to capture request body: {e}")
                return f"[body capture failed: {e!s}]"

        try:
            await self.app(
                scope,
                receive_with_capture if should_capture_body else receive,
                send_with_capture,
            )
            duration_ms = int((time.time() - start_time) * 1000)

            # Re-read state after downstream finishes so inner middlewares or
            # auth dependencies that populate scope["state"] are also captured.
            post_state = scope.get("state", {})
            user_id = post_state.get("user_id") or pre_user_id
            trace_id = post_state.get("trace_id") or pre_trace_id
            request_body = _finalize_request_body()

            await self._log_audit(
                user_id=user_id,
                method=method,
                path=path,
                status_code=response_status if response_status is not None else 200,
                ip_address=client_ip,
                user_agent=user_agent,
                duration_ms=duration_ms,
                query_params=query_params,
                request_body=request_body,
                response_headers=response_headers,
                trace_id=trace_id,
            )

        except Exception as e:
            duration_ms = int((time.time() - start_time) * 1000)
            logger.error(f"Request failed: {method} {path} - {e}")

            post_state = scope.get("state", {})
            user_id = post_state.get("user_id") or pre_user_id
            trace_id = post_state.get("trace_id") or pre_trace_id
            request_body = _finalize_request_body()

            # Log failed request - never block the request due to audit logging failures
            try:
                await self._log_audit(
                    user_id=user_id,
                    method=method,
                    path=path,
                    status_code=500,
                    ip_address=client_ip,
                    user_agent=user_agent,
                    duration_ms=duration_ms,
                    query_params=query_params,
                    request_body=request_body,
                    response_headers=response_headers,
                    trace_id=trace_id,
                    error=str(e),
                )
            except Exception as log_error:
                # Audit logging failure should NEVER block the request
                logger.error(f"Failed to log audit (non-blocking): {log_error}")

            # Re-raise the original exception to maintain error handling
            raise

    def _get_client_ip(self, request: Request) -> str:
        """Get the real client IP (nginx-trusted resolution, rightmost XFF)."""
        return get_client_ip(request)

    def _sanitize_params(self, params: dict) -> dict:
        """Remove sensitive parameters from query params."""
        return redact_dict(params)

    async def _log_audit(
        self,
        user_id: str | None,
        method: str,
        path: str,
        status_code: int,
        ip_address: str,
        user_agent: str,
        duration_ms: int,
        query_params: dict,
        request_body: str | None = None,
        response_headers: dict[str, str] | None = None,
        trace_id: str | None = None,
        error: str | None = None,
    ) -> None:
        """Write audit log to database."""
        try:
            # Get session from app state
            from db.session import AsyncSessionLocal

            async with AsyncSessionLocal() as session:
                audit_repo = AuditRepository(session)

                # Determine action
                action = self._get_action(method, path)

                # Build extra JSON with request details
                extra_json: dict = {
                    "query_params": query_params,
                    "trace_id": trace_id,
                }

                # Add request body if captured
                if request_body:
                    extra_json["request_body"] = request_body

                # Add response info
                if response_headers is not None:
                    extra_json["response_status"] = status_code
                    extra_json["response_headers"] = redact_headers(response_headers)

                if error:
                    extra_json["error"] = error

                await audit_repo.create(
                    action=action,
                    method=method,
                    path=path,
                    status_code=status_code,
                    user_id=user_id,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    duration_ms=duration_ms,
                    extra_json=extra_json,
                )

                await session.commit()

        except Exception as e:
            # Don't fail the request if audit logging fails
            logger.error(f"Audit logging failed: {e}")

    def _get_action(self, method: str, path: str) -> str:
        """Determine audit action from method and path."""
        # Extract resource type from path
        parts = path.strip("/").split("/")
        if len(parts) >= 2:
            resource = parts[1]  # e.g., "users", "playbook"
        else:
            resource = "unknown"

        # Map to actions
        action_map = {
            "GET": f"{resource}:read",
            "POST": f"{resource}:create",
            "PATCH": f"{resource}:update",
            "PUT": f"{resource}:update",
            "DELETE": f"{resource}:delete",
        }
        return action_map.get(method, f"{resource}:{method.lower()}")
