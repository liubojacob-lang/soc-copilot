"""Access control for the Prometheus scrape endpoints.

``/metrics`` (hand-rolled health metrics) and ``/metrics/prometheus``
(instrumentator) leak environment name, uptime, DB/Redis latency and per-route
request counts. They are not reachable through nginx, but the backend port is
published directly in development and scraped over the container network in
production, so they must not be open by default forever.

Behaviour:
- ``metrics_token`` set -> require ``Authorization: Bearer <token>``.
- unset in production   -> 404, the endpoints do not exist until a token is set.
- unset elsewhere       -> allowed, so local sims and tests keep working.
"""

from __future__ import annotations

from collections.abc import Callable

from fastapi import Request, Response
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from core.config import settings
from core.logger import get_logger

METRICS_PATHS = frozenset({"/metrics", "/metrics/prometheus"})
_NORMALIZED_METRICS_PATHS = frozenset(p.rstrip("/") for p in METRICS_PATHS)

logger = get_logger(__name__)
_disabled_warned = False


class MetricsAuthMiddleware:
    """Pure ASGI middleware gating Prometheus scrape endpoints behind METRICS_TOKEN."""

    def __init__(self, app: ASGIApp):
        self.app = app

    @staticmethod
    def _reject_response(path: str, auth_header: str) -> Response | None:
        global _disabled_warned

        if path.rstrip("/") not in _NORMALIZED_METRICS_PATHS:
            return None

        expected = settings.metrics_token

        if not expected and settings.environment == "production":
            if not _disabled_warned:
                logger.warning(
                    "METRICS_TOKEN is unset in production; /metrics is disabled. "
                    "Set it to enable Prometheus scraping."
                )
                _disabled_warned = True
            return Response(status_code=404)

        if expected:
            supplied = auth_header.removeprefix("Bearer ").strip()
            if supplied != expected:
                return Response(
                    status_code=401,
                    headers={"WWW-Authenticate": "Bearer"},
                )

        return None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        if path.rstrip("/") in _NORMALIZED_METRICS_PATHS:
            auth_header = Headers(scope=scope).get("authorization", "")
            rejection = self._reject_response(path, auth_header)
            if rejection is not None:
                await rejection(scope, receive, send)
                return

        await self.app(scope, receive, send)

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Compatibility shim for direct unit tests invoking `.dispatch()`."""
        rejection = self._reject_response(
            request.url.path, request.headers.get("authorization", "")
        )
        if rejection is not None:
            return rejection
        return await call_next(request)
