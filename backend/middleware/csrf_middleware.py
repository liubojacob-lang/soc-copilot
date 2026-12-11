"""CSRF Protection Middleware.

Validates CSRF tokens for mutating requests (POST, PUT, DELETE, PATCH).
Uses double-submit cookie pattern for protection.
"""

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from core.config import settings
from core.logger import get_logger
from services.user.cookie_auth import validate_csrf_token

logger = get_logger(__name__)

# Paths that don't require CSRF validation
CSRF_EXEMPT_PATHS = {
    "/api/auth/login",
    "/api/v1/auth/login",  # v1.1: versioned login endpoint is also exempt
    "/api/auth/refresh",
    "/api/v1/auth/refresh",  # refresh rotates its own HttpOnly cookie
    "/api/auth/logout",
    "/api/v1/auth/logout",
    "/api/health",
    "/api/ready",
    "/metrics",
    "/docs",
    "/openapi.json",
}

# Methods that don't require CSRF validation
CSRF_SAFE_METHODS = {"GET", "HEAD", "OPTIONS", "TRACE"}


class CSRFMiddleware:
    """Pure ASGI middleware for CSRF protection using double-submit cookie pattern.

    For mutating requests (POST, PUT, DELETE, PATCH):
    1. Reads CSRF token from cookie
    2. Reads CSRF token from X-CSRF-Token header
    3. Validates they match

    If validation fails, returns 403 Forbidden.
    """

    def __init__(
        self,
        app: ASGIApp,
        exempt_paths: set = None,
        safe_methods: set = None,
    ):
        """Initialize CSRF middleware.

        Args:
            app: ASGI application
            exempt_paths: Paths that don't require CSRF validation
            safe_methods: HTTP methods that don't require CSRF validation
        """
        self.app = app
        self.exempt_paths = exempt_paths or CSRF_EXEMPT_PATHS
        self.safe_methods = safe_methods or CSRF_SAFE_METHODS

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "GET")
        if method in self.safe_methods:
            await self.app(scope, receive, send)
            return

        # Skip CSRF for exempt paths (exact match only — never prefix-match:
        # a startswith here let legacy alias paths cover live /api/v1 routes)
        path = scope.get("path", "")
        if path in self.exempt_paths:
            await self.app(scope, receive, send)
            return

        # Skip CSRF for webhook endpoints (they have their own HMAC validation)
        if path.startswith("/api/webhooks/") or path.startswith("/api/v1/webhooks/"):
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)

        # Skip CSRF for API key or Bearer token authenticated requests
        if headers.get("X-API-Key"):
            await self.app(scope, receive, send)
            return

        auth_header = headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            await self.app(scope, receive, send)
            return

        # Validate CSRF token (cookie-based auth path)
        request = Request(scope, receive)
        if not await validate_csrf_token(request):
            client = scope.get("client")
            client_ip = client[0] if client else None

            if settings.environment == "development":
                logger.warning(
                    f"CSRF validation failed in development for {method} {path} - bypassing with dev grace",
                    extra={
                        "path": path,
                        "method": method,
                        "client_ip": client_ip,
                    },
                )
                await self.app(scope, receive, send)
                return

            logger.warning(
                "CSRF validation failed",
                extra={
                    "path": path,
                    "method": method,
                    "client_ip": client_ip,
                },
            )

            response = JSONResponse(
                status_code=403,
                content={
                    "error": "csrf_validation_failed",
                    "message": "CSRF token validation failed. Please refresh the page and try again.",
                },
            )
            await response(scope, receive, send)
            return

        await self.app(scope, receive, send)


def setup_csrf_middleware(app, exempt_paths: set = None):
    """Setup CSRF middleware on the FastAPI app.

    Args:
        app: FastAPI application
        exempt_paths: Additional paths to exempt from CSRF validation
    """
    all_exempt_paths = CSRF_EXEMPT_PATHS.copy()
    if exempt_paths:
        all_exempt_paths.update(exempt_paths)

    app.add_middleware(CSRFMiddleware, exempt_paths=all_exempt_paths)
    logger.info(f"CSRF middleware enabled with {len(all_exempt_paths)} exempt paths")
