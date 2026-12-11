"""Global exception interception middleware for metrics and consistent logging."""

from __future__ import annotations

from starlette.types import ASGIApp, Receive, Scope, Send

from core.logger import get_logger
from observability.metrics import observe_exception

logger = get_logger(__name__)


class ExceptionCaptureMiddleware:
    """Pure ASGI middleware capturing unhandled exceptions for metrics and logging."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        try:
            await self.app(scope, receive, send)
        except Exception as exc:
            observe_exception(type(exc).__name__, path)
            logger.error(
                "Unhandled exception intercepted",
                extra={"path": path, "error": str(exc)},
            )
            raise
