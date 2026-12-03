"""
tests/conftest.py
──────────────────
Shared pytest fixtures for all JiraniNet tests.

Fixtures
────────
db_session   — in-memory SQLite session; isolated per test; rolls back on teardown.
test_client  — FastAPI TestClient wired to the in-memory database.
admin_headers   — Authorization header dict for the demo admin token.
resident_headers — Authorization header dict for the demo resident token.
"""

from sqlalchemy.pool import StaticPool
import os
os.environ["JIRANINET_ADMIN_TOKEN"] = "test-admin-token"
os.environ["JIRANINET_RESIDENT_TOKEN"] = "test-resident-token"
# Browser sessions are signed with a dedicated secret, as in production.
# This value is a fixed, non-secret test value.
os.environ["JIRANINET_SESSION_SECRET"] = "test-session-secret-not-for-production-0123456789"
os.environ.pop("JIRANINET_REQUIRE_SESSION_SECRET", None)
os.environ.pop("RENDER", None)

import pytest

# Set test tokens before any application module is imported so config.py
# picks them up correctly.
os.environ.setdefault("JIRANINET_ADMIN_TOKEN", "test-admin-token")
os.environ.setdefault("JIRANINET_RESIDENT_TOKEN", "test-resident-token")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("AI_PROVIDER", "mock")

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from fastapi.testclient import TestClient

from backend.database import Base, get_db
from backend.main import create_app
from backend.models.network_node import NetworkNode
from backend.models.telemetry_record import TelemetryRecord


# ── In-memory database fixtures ───────────────────────────────────────────────
@pytest.fixture(scope="function")
def db_engine():
    """Create a fresh in-memory SQLite engine for each test function."""
    engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
    )
    # Enable foreign keys for the test engine too
    from sqlalchemy import event, text

    @event.listens_for(engine, "connect")
    def set_pragmas(dbapi_conn, _record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys = ON")
        cursor.close()

    # Import all models so their tables are registered before create_all
    from backend.models import seed_meta  # noqa: F401

    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture(scope="function")
def db_session(db_engine) -> Session:
    """
    Yield a database session bound to the in-memory engine.
    Each test gets a clean session; changes are not committed between tests.
    """
    TestingSessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=db_engine
    )
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


# ── FastAPI TestClient fixture ────────────────────────────────────────────────
@pytest.fixture(scope="function")
def test_client(db_session: Session) -> TestClient:
    """
    FastAPI TestClient with the in-memory database injected via dependency override.
    """
    app = create_app()

    def override_get_db():
        try:
            yield db_session
        finally:
            pass  # session lifecycle managed by db_session fixture

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app, raise_server_exceptions=True)


# ── Auth header fixtures ───────────────────────────────────────────────────────
@pytest.fixture
def admin_headers() -> dict[str, str]:
    return {"Authorization": "Bearer test-admin-token"}


@pytest.fixture
def resident_headers() -> dict[str, str]:
    return {"Authorization": "Bearer test-resident-token"}
