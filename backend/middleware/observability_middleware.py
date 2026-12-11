"""Middleware for API observability metrics."""

from __future__ import annotations

import time

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from middleware.tenant_middleware import resolve_tenant_id_from_scope
from observability.metrics import observe_api_request


class ObservabilityMiddleware:
    """Pure ASGI middleware recording API request metrics for all HTTP routes."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        start = time.perf_counter()
        path = scope.get("path", "")
        method = scope.get("method", "GET")
        tenant_id = resolve_tenant_id_from_scope(scope)
        status_code = 500

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception:
            status_code = 500
            raise
        finally:
            elapsed = time.perf_counter() - start
            observe_api_request(method, path, status_code, tenant_id, elapsed)
