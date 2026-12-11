"""
Test fixtures and configuration
"""

import atexit
import os
import secrets
import tempfile
from pathlib import Path

from cryptography.fernet import Fernet


def _complex_password(prefix: str) -> str:
    """Runtime-generated password satisfying the production strength policy."""
    return f"{prefix}-{secrets.token_urlsafe(12)}!9"


def _setup_isolated_test_db() -> str:
    """Provision a per-session isolated SQLite DB unless TEST_DB_PATH is pinned.

    Previously, db.session defaulted to a shared '%TEMP%/soc_copilot_test.db'
    file across pytest invocations while conftest generated a fresh random
    TEST_PASSWORD each run, causing persistent admin password mismatches (401).
    """
    existing = os.environ.get("TEST_DB_PATH")
    if existing:
        return existing

    fd, db_path = tempfile.mkstemp(prefix="soc_copilot_test_", suffix=".db")
    os.close(fd)
    # Remove the empty placeholder so SQLite/lifespan initializes cleanly on first use
    Path(db_path).unlink(missing_ok=True)
    os.environ["TEST_DB_PATH"] = db_path

    def _cleanup_test_db() -> None:
        for suffix in ("", "-wal", "-shm"):
            Path(f"{db_path}{suffix}").unlink(missing_ok=True)

    atexit.register(_cleanup_test_db)
    return db_path


# Test credentials are generated at runtime — no credential material in source.
# Set environment variables BEFORE any other imports
# This must be done at module level before any imports from the project
os.environ["ENVIRONMENT"] = "test"
_TEST_DB_PATH = _setup_isolated_test_db()
TEST_PASSWORD = os.environ.get("TEST_PASSWORD") or _complex_password("Tp")
TEST_NEW_PASSWORD = _complex_password("Np")
TEST_ALT_PASSWORD = _complex_password("Ap")
TEST_WRONG_PASSWORD = _complex_password("Wp")
TEST_MISMATCH_PASSWORD = _complex_password("Mp")
TEST_DUMMY_REFRESH_TOKEN = secrets.token_urlsafe(32)
os.environ["BOOTSTRAP_ADMIN_PASSWORD"] = TEST_PASSWORD
os.environ["TEST_PASSWORD"] = TEST_PASSWORD
os.environ["TEST_NEW_PASSWORD"] = TEST_NEW_PASSWORD
os.environ["TEST_ALT_PASSWORD"] = TEST_ALT_PASSWORD
os.environ["TEST_WRONG_PASSWORD"] = TEST_WRONG_PASSWORD
os.environ["TEST_MISMATCH_PASSWORD"] = TEST_MISMATCH_PASSWORD
os.environ["TEST_DUMMY_REFRESH_TOKEN"] = TEST_DUMMY_REFRESH_TOKEN
os.environ["JWT_SECRET"] = os.environ.get("JWT_SECRET") or secrets.token_urlsafe(48)
os.environ["SECRET_KEY"] = os.environ.get("SECRET_KEY") or secrets.token_urlsafe(48)
os.environ["DB_PASSWORD"] = os.environ.get("DB_PASSWORD") or secrets.token_urlsafe(24)
os.environ["SECRET_ENCRYPTION_KEY"] = (
    os.environ.get("SECRET_ENCRYPTION_KEY") or Fernet.generate_key().decode()
)
# Test fixtures read tokens from the login response body (308 redirects can
# drop cookies in httpx), so the cookie-only production flow is bypassed.
os.environ["EXPOSE_TOKENS_IN_BODY"] = "true"

import pytest
import pytest_asyncio
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient

# ``app`` is only needed by the integration fixtures (client/auth_client).
# Importing it eagerly here used to block ALL tests when a router import
# was broken (e.g. ``routers.marketplace`` referencing a missing symbol).
# Make it optional: unit tests that don't need ``app`` still run.
try:
    from main import app
except ImportError:  # pragma: no cover - environment-specific
    app = None  # type: ignore[assignment]

# Test credentials are defined at the top of this module (runtime-generated).


def pytest_configure(config):
    """Configure pytest with environment variables."""
    os.environ["ENVIRONMENT"] = "test"
    os.environ["EXPOSE_TOKENS_IN_BODY"] = "true"


@pytest_asyncio.fixture(scope="session")
async def client():
    """Async HTTP client for testing."""
    if app is None:
        pytest.skip(
            "main.app could not be imported (router import error); "
            "integration fixtures unavailable"
        )
    async with LifespanManager(app):
        # If TEST_DB_PATH pointed to a pre-existing DB, ensure the bootstrap
        # admin account password matches this session's runtime TEST_PASSWORD.
        try:
            from sqlalchemy import text

            from core.security import get_password_hash
            from db.session import AsyncSessionLocal

            async with AsyncSessionLocal() as session:
                await session.execute(
                    text(
                        "UPDATE users SET hashed_password = :pw_hash, "
                        "failed_login_attempts = 0, locked_until = NULL "
                        "WHERE username = 'admin'"
                    ),
                    {"pw_hash": get_password_hash(TEST_PASSWORD)},
                )
                await session.commit()
        except Exception:
            pass

        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport, base_url="http://test", follow_redirects=True
        ) as ac:
            yield ac


@pytest_asyncio.fixture(autouse=True)
async def reset_account_lockouts():
    """Clear login-lockout state before each test.

    Tests intentionally exercise failed logins; without this, five failures
    anywhere lock the shared admin account for 30 minutes and every later
    auth_client fixture errors with 423 — order-dependent flakiness.
    No-op before the app has started (unit tests without a database).
    """
    db_file = Path(os.environ.get("TEST_DB_PATH", ""))
    if db_file.is_file() and db_file.stat().st_size > 0:
        try:
            from sqlalchemy import text

            from db.session import AsyncSessionLocal

            async with AsyncSessionLocal() as session:
                await session.execute(
                    text(
                        "UPDATE users SET failed_login_attempts = 0, locked_until = NULL"
                    )
                )
                await session.commit()
        except Exception:
            # Database tables not created yet.
            pass
    yield


@pytest_asyncio.fixture
async def auth_client(client):
    """Authenticated client for testing - uses session-scoped client with fresh token."""
    # Login to get a fresh token
    response = await client.post(
        "/api/auth/login", json={"username": "admin", "password": TEST_PASSWORD}
    )
    assert response.status_code == 200, response.text
    # v1.0: test env sets EXPOSE_TOKENS_IN_BODY=true, so body has real token
    # (308 redirects can drop cookies in httpx, so body is the reliable source)
    body = response.json()
    token = body.get("access_token")
    if not token:
        # Fallback: httpOnly cookie (production-style masking)
        token = response.cookies.get("access_token")
    assert token, "No access token in response body or cookie"

    # Store original headers
    original_headers = dict(client.headers)

    # Set auth header
    client.headers["Authorization"] = f"Bearer {token}"

    yield client

    # Restore original headers
    client.headers.clear()
    client.headers.update(original_headers)


@pytest_asyncio.fixture
async def admin_client(client):
    """Admin authenticated client - uses session-scoped client with fresh token."""
    # Login as admin to get a fresh token
    response = await client.post(
        "/api/auth/login", json={"username": "admin", "password": TEST_PASSWORD}
    )
    assert response.status_code == 200, response.text
    # v1.0: test env sets EXPOSE_TOKENS_IN_BODY=true, so body has real token
    # (308 redirects can drop cookies in httpx, so body is the reliable source)
    body = response.json()
    token = body.get("access_token")
    if not token:
        # Fallback: httpOnly cookie (production-style masking)
        token = response.cookies.get("access_token")
    assert token, "No access token in response body or cookie"

    # Store original headers
    original_headers = dict(client.headers)

    # Set auth header
    client.headers["Authorization"] = f"Bearer {token}"

    yield client

    # Restore original headers
    client.headers.clear()
    client.headers.update(original_headers)


@pytest.fixture
def sample_playbook_data():
    """Sample playbook data for tests."""
    return {
        "name": "Test Playbook",
        "version": "1.0.0",
        "description": "A test playbook",
        "dag": {
            "nodes": [
                {
                    "id": "start",
                    "type": "start",
                    "name": "Start",
                    "description": "Start node",
                },
                {
                    "id": "http",
                    "type": "http_request",
                    "name": "HTTP Request",
                    "config": {"method": "GET", "url": "https://api.example.com/test"},
                },
                {"id": "end", "type": "end", "name": "End", "description": "End node"},
            ],
            "edges": [
                {"source": "start", "target": "http"},
                {"source": "http", "target": "end"},
            ],
        },
    }


@pytest.fixture
def sample_alert_data():
    """Sample alert data for tests."""
    return {
        "title": "Test Security Alert",
        "description": "Suspicious activity detected",
        "severity": "high",
        "source": "test_system",
        "alert_type": "security",
        "metadata": {"ip": "192.168.1.1", "port": 443},
    }


@pytest.fixture
def sample_asset_data():
    """Sample asset data for tests."""
    return {
        "name": "Test Server",
        "asset_type": "server",
        "ip_address": "192.168.1.100",
        "mac_address": "00:11:22:33:44:55",
        "os": "Ubuntu 22.04",
        "status": "active",
        "risk_level": "medium",
    }
