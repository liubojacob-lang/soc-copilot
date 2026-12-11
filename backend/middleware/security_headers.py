"""Security headers middleware for HTTP responses."""

import secrets

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from core.config import settings
from core.logger import get_logger

logger = get_logger(__name__)

_DOCS_CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
    "img-src 'self' data: blob: https:; "
    "font-src 'self' data: https://fonts.gstatic.com; "
    "worker-src 'self' blob:; "
    "connect-src 'self' ws: wss: https:; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "object-src 'none'; "
)

_PERMISSIONS_POLICY = (
    "accelerometer=(), camera=(), geolocation=(), gyroscope=(), "
    "magnetometer=(), microphone=(), payment=(), usb=()"
)


class SecurityHeadersMiddleware:
    """Pure ASGI middleware adding security-related HTTP headers to all responses.

    Headers added:
    - Content-Security-Policy: Prevents XSS and data injection attacks
    - X-Frame-Options: Prevents clickjacking
    - X-Content-Type-Options: Prevents MIME type sniffing
    - Strict-Transport-Security: Forces HTTPS connections
    - X-XSS-Protection: Legacy XSS protection (deprecated but still useful)
    - Referrer-Policy: Controls referrer information
    - Permissions-Policy: Restricts browser features
    """

    def __init__(
        self,
        app: ASGIApp,
        csp_policy: str | None = None,
        hsts_max_age: int = 31536000,
        frame_options: str = "DENY",
        enable_hsts: bool = True,
    ):
        self.app = app
        self.hsts_max_age = hsts_max_age
        self.frame_options = frame_options
        self.enable_hsts = enable_hsts

        if csp_policy:
            self.csp_policy = csp_policy
        else:
            self.csp_policy = self._get_default_csp()

    def _get_default_csp(self) -> str:
        return (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob: https:; "
            "font-src 'self' data:; "
            "connect-src 'self' ws: wss: https:; "
            "frame-ancestors 'none'; "
            "base-uri 'self'; "
            "form-action 'self'; "
            "object-src 'none'; "
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        nonce = secrets.token_urlsafe(16)
        scope.setdefault("state", {})["csp_nonce"] = nonce
        path = scope.get("path", "")
        scheme = scope.get("scheme", "http")

        async def send_with_security_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = self.frame_options
                headers["X-XSS-Protection"] = "1; mode=block"
                headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
                headers["Permissions-Policy"] = _PERMISSIONS_POLICY

                if "content-security-policy" not in headers:
                    if (
                        path == "/docs"
                        or path.startswith("/docs/")
                        or path == "/redoc"
                        or path.startswith("/redoc/")
                    ):
                        headers["Content-Security-Policy"] = _DOCS_CSP
                    elif settings.environment == "production":
                        headers["Content-Security-Policy"] = (
                            "default-src 'self'; "
                            f"script-src 'self' 'nonce-{nonce}'; "
                            f"style-src 'self' 'nonce-{nonce}'; "
                            "img-src 'self' data: blob: https:; "
                            "font-src 'self' data:; "
                            "connect-src 'self' ws: wss: https:; "
                            "frame-ancestors 'none'; "
                            "base-uri 'self'; "
                            "form-action 'self'; "
                            "object-src 'none'; "
                        )
                    else:
                        headers["Content-Security-Policy"] = (
                            "default-src 'self'; "
                            f"script-src 'self' 'unsafe-inline' 'nonce-{nonce}'; "
                            f"style-src 'self' 'unsafe-inline' 'nonce-{nonce}'; "
                            "img-src 'self' data: blob: https:; "
                            "font-src 'self' data:; "
                            "connect-src 'self' ws: wss: https:; "
                            "frame-ancestors 'none'; "
                            "base-uri 'self'; "
                            "form-action 'self'; "
                            "object-src 'none'; "
                        )

                if self.enable_hsts and scheme == "https":
                    headers["Strict-Transport-Security"] = (
                        f"max-age={self.hsts_max_age}; includeSubDomains; preload"
                    )

                headers["Cache-Control"] = (
                    "no-store, no-cache, must-revalidate, proxy-revalidate"
                )
                headers["Pragma"] = "no-cache"
                headers["Expires"] = "0"
                logger.debug(f"Security headers added for {path}")

            await send(message)

        await self.app(scope, receive, send_with_security_headers)


class APISecurityHeadersMiddleware:
    """Simplified pure ASGI security headers middleware for API-only responses."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        nonce = secrets.token_urlsafe(16)
        scope.setdefault("state", {})["csp_nonce"] = nonce

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["X-XSS-Protection"] = "1; mode=block"
                headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
                headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
                headers["Pragma"] = "no-cache"
            await send(message)

        await self.app(scope, receive, send_with_headers)
