"""SOC Copilot API - Main application entry point.

Refactored with lifecycle management for cleaner startup/shutdown.
"""

import os
import sys
from pathlib import Path

# Add backend directory to Python path
backend_dir = Path(__file__).parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from core.config import settings
from core.logger import get_logger
from db.session import AsyncSessionLocal
from middleware import (
    AuditMiddleware,
    ExceptionCaptureMiddleware,
    MetricsAuthMiddleware,
    ObservabilityMiddleware,
    RequestContextMiddleware,
    TraceIDMiddleware,
    setup_exception_handlers,
    setup_trace_logging,
)
from middleware.csrf_middleware import setup_csrf_middleware
from middleware.performance import PerformanceMiddleware
from middleware.security_headers import SecurityHeadersMiddleware
from middleware.tenant_middleware import TenantMiddleware
from observability.logging import setup_json_logging
from observability.tracing import setup_tracing
from routers import (
    admin_settings,
    ai,
    ai_models,
    ai_tasks,
    alert,
    alert_enrichment,
    alert_stream,
    alerts_to_loki,
    api_keys,
    assets,
    audit,
    auth,
    blocked_ips,
    cases,
    cloud_native,
    correlation,
    dashboard,
    export,
    health,
    history,
    ioc_hits,
    marketplace,
    monitor,
    monitoring_alerts,
    notifications,
    playbook,
    playbook_definitions,
    prompt_registry,
    report,
    root_cause,
    secrets,
    security_alerts,
    security_vulnerabilities,
    siem,
    system_dashboard,
    threat_hunting,
    threat_intel,
    timeline,
    triggers,
    two_factor,
    ueba,
    users,
    webhooks,
    websocket_filters,
)
from routers import websocket as ws_router
from routers.playbook import internal as playbook_internal
from services.api_portal import (
    OPENAPI_DESCRIPTION,
    OPENAPI_TAGS_METADATA,
    render_api_portal_html,
    render_redoc_html,
    render_swagger_ui_html,
)

setup_json_logging(settings.log_level)
logger = get_logger(__name__)


class AddCredentialsMiddleware:
    """Pure ASGI middleware adding credentials header for trusted local origins.

    Exact host matching (audit-run1): a substring match granted
    Access-Control-Allow-Credentials to attacker origins like
    https://localhost.attacker.com.
    """

    _TRUSTED_LOCAL_HOSTS = {
        "localhost",
        "127.0.0.1",
        "::1",
        "0.0.0.0",
    }

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        origin = Headers(scope=scope).get("origin", "")
        hostname = ""
        if origin:
            try:
                hostname = (urlsplit(origin).hostname or "").lower()
            except ValueError:
                hostname = ""

        if hostname not in self._TRUSTED_LOCAL_HOSTS:
            await self.app(scope, receive, send)
            return

        async def send_with_credentials(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["Access-Control-Allow-Credentials"] = "true"
            await send(message)

        await self.app(scope, receive, send_with_credentials)


async def create_bootstrap_admin():
    """Create bootstrap admin user if no users exist."""
    from core.security import get_password_hash
    from models.user import UserRole
    from repositories.user_repository import UserRepository

    async with AsyncSessionLocal() as session:
        user_repo = UserRepository(session)
        user_count = await user_repo.count()

        if user_count == 0:
            logger.info("No users found. Creating bootstrap admin user...")
            logger.info(
                f"Bootstrap admin username: {settings.bootstrap_admin_username}"
            )
            logger.info(f"Bootstrap admin email: {settings.bootstrap_admin_email}")
            logger.info("Bootstrap admin password: [REDACTED for security]")
            logger.warning("CHANGE THE DEFAULT PASSWORD AFTER FIRST LOGIN!")

            hashed_password = get_password_hash(settings.bootstrap_admin_password)
            admin_user = await user_repo.create(
                username=settings.bootstrap_admin_username,
                email=settings.bootstrap_admin_email,
                hashed_password=hashed_password,
                role=UserRole.ADMIN,
                must_change_password=True,
            )

            logger.info(f"Bootstrap admin created with ID: {admin_user.id}")
            logger.warning("Bootstrap admin must change password on first login!")

            from repositories.audit_repository import AuditRepository

            audit_repo = AuditRepository(session)
            await audit_repo.create(
                action="user:create",
                method="bootstrap",
                path="/bootstrap",
                status_code=200,
                user_id=admin_user.id,
                target_type="user",
                target_id=admin_user.id,
                extra_json={"bootstrap": True, "must_change_password": True},
            )
            await session.commit()

            logger.info("Bootstrap admin creation complete!")


async def run_migrations():
    """Run Alembic database migrations on startup."""
    if not getattr(settings, "auto_run_migrations", True):
        logger.info(
            "Automatic database migrations on startup disabled via AUTO_RUN_MIGRATIONS=false; skipping"
        )
        return

    from pathlib import Path

    from alembic.config import Config

    alembic_dir = Path(__file__).parent / "migrations_alembic"
    ini_path = Path(__file__).parent / "alembic.ini"

    if alembic_dir.exists() and ini_path.exists():
        try:
            config = Config(str(ini_path))
            config.set_main_option("script_location", str(alembic_dir))
            import logging

            logging.getLogger("alembic").setLevel(logging.WARNING)
            import asyncio
            import subprocess
            import sys

            # Run migrations in thread pool to avoid blocking event loop
            def run_migrations_sync():
                return subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "alembic",
                        "-c",
                        str(ini_path),
                        "upgrade",
                        "head",
                    ],
                    capture_output=True,
                    text=True,
                    cwd=str(Path(__file__).parent),
                )

            try:
                from services.migration_lock import migration_process_lock
            except ImportError:  # pragma: no cover - Windows dev only
                migration_process_lock = None

            def run_migrations_locked():
                if migration_process_lock is None:
                    return run_migrations_sync()
                with migration_process_lock():
                    return run_migrations_sync()

            result = await asyncio.to_thread(run_migrations_locked)
            if result.returncode == 0:
                logger.info("Database migrations completed")
            else:
                detail = result.stderr or result.stdout
                if settings.environment == "production":
                    raise RuntimeError(f"Database migration failed: {detail}")
                logger.warning(f"Migration output: {detail}")
        except Exception as e:
            if settings.environment == "production":
                # Fail fast: running with an unverified schema in production is worse
                # than a crashed container (restart policy will retry after fix).
                raise
            logger.warning(f"Migration failed (might be ok if already applied): {e}")


def register_lifecycle_services():
    """Register all lifecycle services with the manager.

    Services are registered in order of priority:
    1. CRITICAL: Database
    2. ESSENTIAL: Queue Manager, Cron Scheduler, Rate Limiter
    3. NORMAL: AI Task Processor, Alert Pipeline, WebSocket Monitoring, Alert Evaluator
    4. OPTIONAL: Audit Archive
    """
    from services.lifecycle import (
        AITaskProcessorService,
        AlertEvaluatorService,
        AlertPipelineService,
        AuditArchiveService,
        CronSchedulerServiceWrapper,
        DatabaseService,
        DataRetentionService,
        QueueManagerService,
        RateLimiterService,
        WebSocketMonitoringService,
        get_lifecycle_manager,
    )

    manager = get_lifecycle_manager()

    # CRITICAL priority
    manager.register(DatabaseService())

    # ESSENTIAL priority
    manager.register(QueueManagerService())
    manager.register(CronSchedulerServiceWrapper())
    manager.register(RateLimiterService())

    # NORMAL priority
    manager.register(AITaskProcessorService())
    manager.register(AlertPipelineService())
    manager.register(WebSocketMonitoringService())
    manager.register(AlertEvaluatorService())

    # OPTIONAL priority
    if settings.audit_log_cleanup_enabled:
        manager.register(AuditArchiveService())
    if settings.data_retention_enabled:
        manager.register(DataRetentionService())

    return manager


def _init_sentry(app_instance: FastAPI) -> None:
    """Initialise Sentry for the backend when SENTRY_DSN is configured (T4.1).

    Frontend errors have had Sentry wiring since v0.9.0; the backend had
    none, so production exceptions were only visible in logs. The import is
    conditional so environments without the package (or without a DSN)
    start unchanged.
    """
    dsn = os.getenv("SENTRY_DSN", "").strip()
    if not dsn:
        return
    try:
        import sentry_sdk
    except ImportError:
        logger.warning("SENTRY_DSN set but sentry-sdk is not installed; skipping")
        return

    sentry_sdk.init(
        dsn=dsn,
        environment=settings.environment,
        release=settings.app_version,
        traces_sample_rate=float(os.getenv("SENTRY_TRACES_SAMPLE_RATE", "0.05")),
        send_default_pii=False,
    )
    logger.info(f"Sentry initialised (release={settings.app_version})")


@asynccontextmanager
async def lifespan(app_instance: FastAPI):
    """Application lifespan manager using lifecycle services.

    This refactored version uses the LifecycleManager for cleaner
    startup and shutdown of all services.
    """
    # Startup
    logger.info(f"Initializing SOC Copilot API v{settings.app_version}")
    logger.info(f"Environment: {settings.environment}")
    _init_sentry(app_instance)
    logger.info("Playbook Engine: ENABLED (DAG-based with Node Plugin System)")
    logger.info("Trigger System: ENABLED (webhook + cron)")
    logger.info(f"Run Queue: ENABLED (max_concurrent={settings.run_queue_max})")
    logger.info("Secrets Management: ENABLED (Fernet encryption)")
    logger.info(
        f"External TI: {'ENABLED' if settings.allow_external_ti else 'DISABLED'}"
    )
    logger.info("Authentication: ENABLED")
    logger.info("RBAC: ENABLED (admin, analyst, auditor)")
    logger.info("Audit Logging: ENABLED")

    # Production security checks
    from core.security_validators import run_production_security_checks

    security_errors = run_production_security_checks()
    if security_errors:
        msg = "Production security validation failed: " + "; ".join(security_errors)
        if settings.enforce_strict_checks:
            logger.critical(msg)
            raise RuntimeError(msg)
        logger.critical(
            msg
            + " (startup allowed; set STRICT_PRODUCTION_CHECKS=true or ENVIRONMENT=production to fail)"
        )

    # Run migrations
    await run_migrations()

    # Pre-flight schema compatibility check on startup
    try:
        from services.security.security_alert_schema import (
            ensure_security_alerts_schema,
        )

        async with AsyncSessionLocal() as startup_session:
            await ensure_security_alerts_schema(startup_session)
    except Exception as e:
        logger.warning(f"Startup schema verification notice: {e}")

    # Validate security environment variables
    from middleware.env_validator import validate_cors_origins, validate_security_env

    validate_security_env()
    validate_cors_origins()

    # Register and start all lifecycle services
    manager = register_lifecycle_services()
    started_services = await manager.start_all()
    logger.info(f"Started {len(started_services)} lifecycle services")

    # Create bootstrap admin
    await create_bootstrap_admin()

    # Ensure default AI models exist
    try:
        from init_ai_models import seed_ai_models

        async with AsyncSessionLocal() as session:
            await seed_ai_models(session)
        logger.info("AI models initialized/verified")
    except Exception as e:
        logger.warning(f"Failed to auto-seed AI models on startup: {e}")

    # Ensure RBAC system roles and permissions exist (T3.6)
    try:
        from services.rbac_service import seed_rbac

        async with AsyncSessionLocal() as session:
            await seed_rbac(session)
        logger.info("RBAC system roles and permissions initialized/verified")
    except Exception as e:
        logger.warning(f"Failed to auto-seed RBAC on startup: {e}")

    # Load node plugins
    from pathlib import Path

    from playbook_engine.v7_dag.registry import get_node_registry

    # Load into the GLOBAL registry (audit-run1 fix): the previous code built
    # a throwaway local NodeRegistry, so the singleton stayed empty and every
    # v7 node execution failed with "Plugin not registered".
    node_registry = get_node_registry()
    plugin_dir = Path(__file__).parent / "playbook_engine" / "v7_dag" / "plugins"
    plugin_count = node_registry.auto_load_plugins(plugin_dir)
    logger.info(f"Loaded {plugin_count} node plugins")

    # Start background cleanup task for WebSocket known_users
    import asyncio

    from services.websocket_manager import get_manager

    cleanup_task = None

    async def websocket_cleanup_task():
        """Periodically clean up stale WebSocket users."""
        while True:
            try:
                await asyncio.sleep(3600)  # Run every hour
                manager = get_manager()
                cleaned = await manager.cleanup_stale_users()
                if cleaned > 0:
                    logger.info(f"Cleaned up {cleaned} stale WebSocket users")
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"WebSocket cleanup task error: {e}")

    cleanup_task = asyncio.create_task(websocket_cleanup_task())
    logger.info("Started WebSocket user cleanup background task")

    # Start WebSocket multi-instance Redis Pub/Sub broadcast bridge
    ws_manager = get_manager()
    await ws_manager.start_pubsub()

    # Start DynamicConfig multi-instance Redis Pub/Sub reload bridge
    from core.dynamic_config import get_dynamic_config

    dynamic_config = get_dynamic_config()
    await dynamic_config.start_pubsub()

    yield

    # Shutdown
    logger.info("Shutting down SOC Copilot API")
    await dynamic_config.stop_pubsub()
    await ws_manager.stop_pubsub()
    if cleanup_task:
        cleanup_task.cancel()
        try:
            await cleanup_task
        except asyncio.CancelledError:
            pass
    await manager.stop_all()
    logger.info("Shutdown complete")


_docs_enabled = settings.api_docs_enabled
app = FastAPI(
    title="SOC Copilot API",
    description=OPENAPI_DESCRIPTION,
    version=settings.app_version,
    lifespan=lifespan,
    openapi_tags=OPENAPI_TAGS_METADATA,
    # Interactive API docs enumerate every route for anonymous users — disabled
    # by default in production (audit-run1 hardening). Set ENABLE_API_DOCS=true
    # in local-sim or controlled environments to expose branded /docs & /redoc.
    docs_url=None,
    redoc_url=None,
    openapi_url="/openapi.json" if _docs_enabled else None,
)

# Setup Prometheus metrics
from core.metrics import setup_metrics

setup_metrics(app)
setup_tracing(app, service_name="soc-backend")

# Middleware to set user_id in request.state for audit middleware
# Must be added BEFORE AuditMiddleware
class SetUserStateMiddleware:
    """Pure ASGI middleware setting user_id and user_role in scope['state']."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Try to get user from Authorization header or Cookie
        # API key lookup is done in the auth dependency to avoid DB calls in middleware
        headers = Headers(scope=scope)
        auth_header = headers.get("authorization")
        user_id = None
        user_role = None

        if auth_header and auth_header.startswith("Bearer "):
            from core.security import decode_token

            token = auth_header.split(" ", 1)[1]
            if token not in ("undefined", "null", ""):
                payload = decode_token(token)
                if payload:
                    user_id = payload.get("sub")
                    user_role = payload.get("role")

        if not user_id:
            cookie_header = headers.get("cookie")
            if cookie_header:
                from core.cookie_auth import (
                    COOKIE_ACCESS_TOKEN_NAME,
                    get_token_from_cookie,
                )
                from core.security import decode_token

                cookie_token = get_token_from_cookie(
                    cookie_header, COOKIE_ACCESS_TOKEN_NAME
                )
                if cookie_token:
                    payload = decode_token(cookie_token)
                    if payload:
                        user_id = payload.get("sub")
                        user_role = payload.get("role")

        state = scope.setdefault("state", {})
        state["user_id"] = user_id
        state["user_role"] = user_role
        await self.app(scope, receive, send)


# CORS: 生产环境通过 CORS_ORIGINS 配置允许来源，未配置时开发环境允许 ["*"]
# 安全增强: 生产环境不允许通配符 "*"
if settings.environment == "production":
    if not settings.cors_origins:
        raise RuntimeError(
            "CORS_ORIGINS must be configured in production. "
            "Example: CORS_ORIGINS=https://yourdomain.com,https://admin.yourdomain.com"
        )
    _cors_origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
    # v0.8.1: Production CORS security - reject wildcard origins
    if "*" in _cors_origins:
        raise RuntimeError(
            "CORS_ORIGINS cannot contain wildcard '*' in production. "
            "Specify explicit origins like https://yourdomain.com"
        )
else:
    # 开发环境允许所有来源用于本地测试
    _cors_origins = (
        [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
        if settings.cors_origins
        else ["*"]
    )

# v1.0: Runtime assertion - reject allow_credentials=True with wildcard origins
if "*" in _cors_origins:
    # In development, warn but allow. In production, this is already blocked above.
    if settings.environment != "production":
        logger.warning(
            "CORS: allow_credentials=True with wildcard origins in development. "
            "This is insecure - do not use in production. "
            "Set explicit CORS_ORIGINS instead."
        )
    else:
        raise RuntimeError(
            "CORS: allow_credentials=True requires explicit origins, not wildcard. "
            "Set CORS_ORIGINS to comma-separated explicit URLs."
        )


# ============================================================================
# v1.1: legacy /api/* alias → /api/v1/* (rewritten in-place, no redirect)
# ============================================================================


class APIVersionAliasMiddleware:
    """Pure ASGI middleware aliasing legacy /api/* paths onto /api/v1/* in place.

    Rewriting scope["path"] routes legacy client calls to the v1 endpoint with
    zero redirects and zero BaseHTTPMiddleware buffering overhead.
    """

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            path = scope.get("path", "")
            if path.startswith("/api/") and not path.startswith("/api/v1/"):
                new_path = path.replace("/api/", "/api/v1/", 1)
                scope["path"] = new_path
                scope["raw_path"] = new_path.encode()
        await self.app(scope, receive, send)


# ============================================================================
# Middleware Registration (Starlette LIFO: first added = INNERMOST, last added = OUTERMOST)
#
# Incoming request execution order (outermost -> innermost -> router):
#   1. CORSMiddleware            (preflight + CORS headers on all responses incl. 401/403)
#   2. AddCredentialsMiddleware  (Access-Control-Allow-Credentials for trusted local origins)
#   3. SecurityHeadersMiddleware (CSP, X-Frame-Options, etc. on all responses incl. 401/403)
#   4. TraceIDMiddleware         (populates scope["state"]["trace_id"] & X-Trace-ID header)
#   5. SetUserStateMiddleware    (populates scope["state"]["user_id"] & user_role)
#   6. PerformanceMiddleware     (optional latency tracking)
#   7. TenantMiddleware
#   8. RequestContextMiddleware
#   9. ObservabilityMiddleware
#  10. ExceptionCaptureMiddleware
#  11. AuditMiddleware           (reads user_id/trace_id; logs inner 403/401 & route responses)
#  12. CSRFMiddleware            (checks pre-rewrite paths; 403 gets security/CORS/trace headers)
#  13. MetricsAuthMiddleware     (guards /metrics*; 401/404 gets security/CORS/trace headers)
#  14. APIVersionAliasMiddleware (rewrites /api/* -> /api/v1/* right before FastAPI routing)
# ============================================================================

# 14. Innermost: legacy /api/* -> /api/v1/* rewrite right before routing
app.add_middleware(APIVersionAliasMiddleware)

# 13. Metrics scrape guard (401/404 still receives security/CORS/trace headers)
app.add_middleware(MetricsAuthMiddleware)

# 12. CSRF protection (exact-matched against pre-rewrite path; 403 still audited & secured)
# The legacy '/api/triggers/webhook' and '/api/playbook-definitions/runs' strings were
# removed — they aliased live /api/v1 mutating endpoints (trigger creation,
# run cancel) which must stay CSRF-enforced (audit run sec-run-1).
setup_csrf_middleware(app, exempt_paths=set())

# 11. Audit middleware (inside SetUserStateMiddleware & TraceIDMiddleware)
app.add_middleware(AuditMiddleware)

# 10-7. Context, observability, and exception capture
app.add_middleware(ExceptionCaptureMiddleware)
app.add_middleware(ObservabilityMiddleware)
app.add_middleware(RequestContextMiddleware)
app.add_middleware(TenantMiddleware)

# 6. Performance monitoring middleware (optional)
if settings.performance_monitoring_enabled:
    app.add_middleware(
        PerformanceMiddleware,
        slow_request_threshold=settings.slow_request_threshold,
    )

# 5. User state middleware (runs BEFORE AuditMiddleware on incoming requests)
app.add_middleware(SetUserStateMiddleware)

# 4. Trace ID middleware (runs BEFORE AuditMiddleware & injects X-Trace-ID on all responses)
app.add_middleware(TraceIDMiddleware)

# 3. Security headers middleware (wraps CSRF/MetricsAuth so 401/403 include security headers)
app.add_middleware(
    SecurityHeadersMiddleware,
    enable_hsts=settings.environment == "production",
)

# 2. Add credentials header for localhost origins
app.add_middleware(AddCredentialsMiddleware)

# 1. Outermost: CORS middleware (handles preflight and adds CORS headers even on 401/403)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Length", "Content-Range"],
)

# P1: Gzip compression middleware - REMOVED due to compatibility issues
# Use uvicorn's built-in gzip or nginx gzip compression instead

# Setup global exception handlers
setup_exception_handlers(app)

# Setup trace logging
setup_trace_logging()


# Include routers - health first (no auth required), then auth, then others
app.include_router(health.router)  # v0.8.2: Enhanced health check and metrics
app.include_router(correlation.router)  # v0.8.0: Event correlation engine
app.include_router(blocked_ips.router)  # IP/Domain blocking for threat response
app.include_router(auth.router)
app.include_router(two_factor.router)
app.include_router(users.router)
app.include_router(api_keys.router)
app.include_router(audit.router)
app.include_router(alert.router)
app.include_router(report.router)
app.include_router(root_cause.router)  # T2.4: AI root cause analysis
app.include_router(ai_models.router)  # AI model management
app.include_router(timeline.router)
app.include_router(history.router)
app.include_router(assets.router)
app.include_router(ioc_hits.router)
app.include_router(threat_intel.router)
app.include_router(playbook.router)
app.include_router(playbook_definitions.router)
app.include_router(playbook_internal.router)
app.include_router(webhooks.router)
app.include_router(triggers.router)
app.include_router(secrets.router)  # v0.7.4: Secrets management
app.include_router(admin_settings.router)  # System settings
app.include_router(ai.router)  # Phase 2: AI Copilot service
app.include_router(prompt_registry.router)  # P1-23: Prompt Registry
app.include_router(ai_tasks.router)  # v0.7.7: AI background task queue
app.include_router(ueba.router)  # Phase 3: UEBA analytics
app.include_router(threat_hunting.router)  # Phase 3: Threat hunting
app.include_router(marketplace.router)  # Phase 4: Playbook marketplace
app.include_router(cloud_native.router)  # Phase 4: Cloud native security
app.include_router(monitor.router)  # Real-time monitoring dashboard
app.include_router(security_alerts.router)  # v0.9.0: External security alert ingestion
app.include_router(alert_enrichment.router)  # v0.9.0: Threat intelligence enrichment
app.include_router(
    notifications.router
)  # v0.9.x: Notification channels and queue status
from routers import (
    alert_import,  # v0.9.2: CEF/Syslog/JSON/CSV alert import
    alerts_lifecycle,  # v0.9.0: Alert lifecycle management
)

app.include_router(alerts_lifecycle.router)  # v0.9.0: Alert lifecycle management
app.include_router(
    alert_import.router
)  # v0.9.2: Alert import (frontend ImportAlertModal)
app.include_router(
    ws_router.router
)  # v0.8.5: WebSocket endpoint /ws/alerts (bare, nginx `location /ws`)
app.include_router(
    ws_router.ops_router, prefix="/api/v1"
)  # v0.8.5: WebSocket ops endpoints under /api/v1/ws/*
app.include_router(websocket_filters.router)  # v0.9.0: WebSocket filter management
app.include_router(monitoring_alerts.router)  # v0.9.1: Monitoring alert rules
app.include_router(export.router)  # v0.8.5: Data export functionality
app.include_router(system_dashboard.router)  # v0.8.5: System health dashboard
app.include_router(
    security_vulnerabilities.router
)  # v0.9.2: Security vulnerability management
app.include_router(alert_stream.router)  # v0.9.0: Wazuh alert stream management
app.include_router(alerts_to_loki.router)  # v0.9.0: Send alerts to Loki
app.include_router(cases.router)  # v0.10.0: Case management
app.include_router(dashboard.router)  # v0.10.0: Operational dashboard
app.include_router(siem.router)  # v1.1: SIEM log storage and search


# CORS preflight is answered by CORSMiddleware above. A manual
# `@app.options("/{path:path}")` catch-all used to live here; because Starlette
# treats a path match with the wrong method as 405, it turned every unmatched
# GET into "405 allow: OPTIONS" instead of a 404.


if _docs_enabled:

    @app.get("/docs", include_in_schema=False)
    async def custom_swagger_ui_html() -> HTMLResponse:
        """Styled Chinese-friendly Swagger UI documentation page."""
        return HTMLResponse(
            content=render_swagger_ui_html(
                openapi_url="/openapi.json",
                title=f"SOC Copilot API · Swagger 文档 (v{settings.app_version})",
                version=settings.app_version,
                frontend_url=settings.frontend_url,
            )
        )

    @app.get("/redoc", include_in_schema=False)
    async def custom_redoc_html() -> HTMLResponse:
        """Styled Chinese-friendly ReDoc API reference page."""
        return HTMLResponse(
            content=render_redoc_html(
                openapi_url="/openapi.json",
                title=f"SOC Copilot API · ReDoc 规范 (v{settings.app_version})",
                version=settings.app_version,
                frontend_url=settings.frontend_url,
            )
        )


@app.get("/", include_in_schema=False)
async def root(request: Request):
    """Root endpoint with content negotiation (Chinese API Portal HTML vs JSON)."""
    fmt = (request.query_params.get("format") or "").lower()
    accept = (request.headers.get("accept") or "").lower()
    wants_html = fmt != "json" and "text/html" in accept

    if wants_html:
        return HTMLResponse(
            content=render_api_portal_html(
                request=request,
                app=app,
                version=settings.app_version,
                environment=settings.environment,
                docs_enabled=_docs_enabled,
                frontend_url=settings.frontend_url,
            ),
            headers={"Vary": "Accept"},
        )

    return JSONResponse(
        content={
            "message": f"SOC Copilot API v{settings.app_version}",
            "auth": "enabled",
            "status": "ok",
            "version": settings.app_version,
            "environment": settings.environment,
            "docs": "/docs" if _docs_enabled else None,
            "redoc": "/redoc" if _docs_enabled else None,
            "openapi": "/openapi.json" if _docs_enabled else None,
            "health": "/api/v1/health",
            "frontend_url": settings.frontend_url,
        },
        headers={"Vary": "Accept"},
    )


if __name__ == "__main__":
    import uvicorn

    # Increase timeout for long AI analysis requests (120 seconds)
    uvicorn.run(
        "main:app",
        host="0.0.0.0",  # nosec B104 - container entrypoint, port published by compose
        port=int(os.getenv("PORT", "8088")),
        reload=True,
        timeout_keep_alive=120,
        timeout_graceful_shutdown=30,
    )
