"""Request context middleware for request_id/trace_id propagation."""

from __future__ import annotations

import uuid

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from core.logger import clear_request_context, set_request_context
from middleware.tenant_middleware import resolve_tenant_id_from_scope
from middleware.trace_middleware import get_trace_id
from observability.context import clear_context, set_context


class RequestContextMiddleware:
    """Pure ASGI middleware populating request context for logging & observability."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        state = scope.setdefault("state", {})

        request_id = headers.get("X-Request-ID") or f"req_{uuid.uuid4().hex[:24]}"
        trace_id = (
            state.get("trace_id")
            or headers.get("X-Trace-ID")
            or get_trace_id()
            or ""
        )
        tenant_id = resolve_tenant_id_from_scope(scope)
        user_id = state.get("user_id") or ""
        user_role = state.get("user_role") or ""

        set_context(request_id=request_id, trace_id=trace_id, tenant_id=tenant_id)
        set_request_context(
            request_id=request_id,
            user_id=user_id,
            user_role=user_role,
            trace_id=trace_id,
            tenant_id=tenant_id,
        )

        async def send_with_context_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                response_headers = MutableHeaders(scope=message)
                response_headers["X-Request-ID"] = request_id
                if trace_id:
                    response_headers["X-Trace-ID"] = trace_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_context_headers)
        finally:
            clear_context()
            clear_request_context()
