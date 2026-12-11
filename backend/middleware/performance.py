"""Performance monitoring middleware for API endpoints.

v0.8.5: Performance monitoring with slow request detection and Prometheus metrics.
- Tracks request duration for all API calls
- Logs warnings for slow requests (configurable threshold)
- Exports metrics to Prometheus histogram
- Adds X-Response-Time header for debugging
"""

import re
import time

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from core.config import settings
from core.logger import get_logger

logger = get_logger(__name__)

_UUID_RE = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
    flags=re.IGNORECASE,
)
_NUMERIC_ID_RE = re.compile(r"/\d+(?=/|$)")

# Default slow request threshold in seconds
DEFAULT_SLOW_REQUEST_THRESHOLD = 0.2  # 200ms

# Paths to exclude from performance monitoring (health checks, metrics, etc.)
EXCLUDED_PATHS = {
    "/health",
    "/health/ready",
    "/health/live",
    "/metrics",
    "/openapi.json",
    "/docs",
    "/redoc",
    "/favicon.ico",
}


class PerformanceMiddleware:
    """Pure ASGI middleware to track API response times and log slow requests.

    Features:
    - Records request duration for all API calls without buffering streaming bodies
    - Logs warnings for requests exceeding threshold
    - Adds X-Response-Time header to responses
    - Integrates with Prometheus metrics (if available)
    """

    def __init__(
        self,
        app: ASGIApp,
        slow_request_threshold: float = DEFAULT_SLOW_REQUEST_THRESHOLD,
        exclude_paths: set | None = None,
    ):
        self.app = app
        self.slow_request_threshold = slow_request_threshold
        self.exclude_paths = exclude_paths or EXCLUDED_PATHS
        self._prometheus_available = False

        # Try to import Prometheus for metrics
        try:
            from core.metrics import REQUEST_DURATION_HISTOGRAM

            self._histogram = REQUEST_DURATION_HISTOGRAM
            self._prometheus_available = True
        except ImportError:
            self._histogram = None
            self._prometheus_available = False

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        if path in self.exclude_paths or path.startswith("/static/"):
            await self.app(scope, receive, send)
            return

        start_time = time.perf_counter()
        method = scope.get("method", "GET")
        client_ip = self._get_client_ip(scope)
        state = scope.get("state")
        user_id = (
            state.get("user_id") if isinstance(state, dict) else None
        ) or "anonymous"
        status_code = 500

        async def send_with_timing(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
                duration_ms = (time.perf_counter() - start_time) * 1000
                response_headers = MutableHeaders(scope=message)
                response_headers["X-Response-Time"] = f"{duration_ms:.2f}ms"
            await send(message)

        try:
            await self.app(scope, receive, send_with_timing)
            duration = time.perf_counter() - start_time
            duration_ms = duration * 1000

            if duration > self.slow_request_threshold:
                logger.warning(
                    f"Slow request: {method} {path} "
                    f"took {duration_ms:.2f}ms (threshold: {self.slow_request_threshold * 1000:.0f}ms) "
                    f"client={client_ip} user={user_id}"
                )
            else:
                logger.debug(
                    f"Request: {method} {path} completed in {duration_ms:.2f}ms"
                )

            if self._prometheus_available and self._histogram:
                self._record_prometheus_metrics(
                    method=method,
                    path=self._normalize_path(path),
                    status=status_code,
                    duration=duration,
                )

        except Exception as e:
            duration = time.perf_counter() - start_time
            duration_ms = duration * 1000

            logger.error(
                f"Request failed: {method} {path} "
                f"after {duration_ms:.2f}ms "
                f"error={e!s} "
                f"client={client_ip} user={user_id}"
            )
            raise

    def _get_client_ip(self, scope: Scope) -> str:
        """Extract client IP from ASGI scope, handling proxies."""
        headers = Headers(scope=scope)
        forwarded = headers.get("X-Forwarded-For")
        if forwarded:
            return forwarded.split(",")[0].strip()

        client = scope.get("client")
        if client and client[0]:
            return str(client[0])
        return "unknown"

    def _normalize_path(self, path: str) -> str:
        """Normalize path for Prometheus labels (replace IDs with placeholders)."""
        path = _UUID_RE.sub("{uuid}", path)
        path = _NUMERIC_ID_RE.sub("/{id}", path)
        return path

    def _record_prometheus_metrics(
        self,
        method: str,
        path: str,
        status: int,
        duration: float,
    ):
        """Record request duration in Prometheus histogram."""
        try:
            self._histogram.labels(
                method=method,
                path=path,
                status=str(status),
            ).observe(duration)
        except Exception as e:
            logger.debug(f"Failed to record Prometheus metrics: {e}")


# Factory function for easy integration
def setup_performance_middleware(app, threshold: float | None = None):
    """Setup performance monitoring middleware on FastAPI app.

    Args:
        app: FastAPI application instance
        threshold: Slow request threshold in seconds (default: from settings or 200ms)
    """
    # Get threshold from settings or use default
    if threshold is None:
        threshold = getattr(
            settings, "slow_request_threshold", DEFAULT_SLOW_REQUEST_THRESHOLD
        )

    app.add_middleware(PerformanceMiddleware, slow_request_threshold=threshold)
    logger.info(
        f"Performance monitoring middleware enabled (threshold: {threshold * 1000:.0f}ms)"
    )


# Re-export canonical histogram from core.metrics to avoid duplicate registration.
try:
    from core.metrics import REQUEST_DURATION_HISTOGRAM
except Exception:  # pragma: no cover
    REQUEST_DURATION_HISTOGRAM = None
