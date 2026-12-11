"""Tenant context middleware."""

from __future__ import annotations

from fastapi import Request
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from core.config import settings


def resolve_tenant_id_from_scope(scope: Scope) -> str:
    """Resolve deployment tenant directly from an ASGI scope without allocating Request."""
    state = scope.get("state")
    if isinstance(state, dict) and state.get("tenant_id"):
        return str(state["tenant_id"])
    return settings.default_tenant_id


def resolve_tenant_id(request: Request) -> str:
    """Single source of truth for the request tenant.

    The ``x-tenant-id`` header is deliberately ignored: it is attacker-controlled
    and there is no tenant model to authorise it against yet, so honouring it
    only let clients mislabel their own logs and metrics. Derive the tenant from
    the authenticated user here once real tenancy lands.
    """
    return getattr(request.state, "tenant_id", None) or settings.default_tenant_id


class TenantMiddleware:
    """Pure ASGI middleware pinning ``request.state.tenant_id`` to the configured tenant."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        tenant_id = resolve_tenant_id_from_scope(scope)
        scope.setdefault("state", {})["tenant_id"] = tenant_id

        async def send_with_tenant(message: Message) -> None:
            if message["type"] == "http.response.start":
                response_headers = MutableHeaders(scope=message)
                response_headers["x-tenant-id"] = tenant_id
            await send(message)

        await self.app(scope, receive, send_with_tenant)
