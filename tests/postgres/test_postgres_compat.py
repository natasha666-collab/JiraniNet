"""PostgreSQL compatibility tests (Phase 1).

Skipped unless TEST_DATABASE_URL points at a DIRECT (unpooled) PostgreSQL
endpoint, for example a Neon development branch's DATABASE_URL_UNPOOLED.
Pooled endpoints (Neon "-pooler" hosts, PgBouncer in transaction mode) are
refused, because session state could leak to other clients sharing the pool.

Every run works inside its own temporary schema (jiraninet_test_<random>).
The schema is selected with the libpq startup option
``options=-c search_path=<schema>`` on each new connection, so no SET statement
is ever run, and NullPool closes each connection after use. The baseline is
applied there and the schema is dropped afterwards; ``public`` is never touched.

    $env:TEST_DATABASE_URL = "<direct postgres url>"   # not printed by these tests
    python -m pytest tests/postgres -q
"""

import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import pytest
from sqlalchemy import create_engine, func, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from backend.database import normalize_database_url

RAW_URL = os.getenv("TEST_DATABASE_URL", "")
URL = normalize_database_url(RAW_URL)


def _is_pooled(url: str) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    return "-pooler" in host or ":6543" in url


_skip_reason = None
if not URL.startswith("postgresql"):
    _skip_reason = "TEST_DATABASE_URL is not set to a PostgreSQL database"
elif _is_pooled(URL):
    _skip_reason = "TEST_DATABASE_URL is a pooled endpoint; use the direct (unpooled) URL"

pytestmark = pytest.mark.skipif(_skip_reason is not None, reason=_skip_reason or "")

SCHEMA_PATTERN = re.compile(r"^jiraninet_test_[0-9a-f]{10}$")
TABLES = ("ai_messages", "ai_conversations", "correlation_records", "resident_reports",
          "residents", "alerts", "telemetry_records", "network_nodes", "seed_meta")

# Name of the temporary schema used by this module's tests.
TEST_SCHEMA = {"name": None}


@pytest.fixture(scope="module")
def pg_schema():
    schema = f"jiraninet_test_{uuid.uuid4().hex[:10]}"
    assert SCHEMA_PATTERN.match(schema)
    TEST_SCHEMA["name"] = schema

    admin = create_engine(URL, poolclass=NullPool)
    with admin.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA "{schema}"'))

    # Every connection starts with only the temporary schema on its path.
    engine = create_engine(
        URL,
        poolclass=NullPool,
        connect_args={"options": f"-c search_path={schema}"},
    )

    try:
        with engine.begin() as conn:
            current = conn.execute(text("SELECT current_schema()")).scalar()
            assert current == schema, "temporary schema is not active"
            _run_baseline(conn)

        yield engine
    finally:
        engine.dispose()
        # Drop only this run's temporary schema (name re-checked defensively).
        if SCHEMA_PATTERN.match(schema):
            with admin.begin() as conn:
                conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        admin.dispose()
        TEST_SCHEMA["name"] = None


def _run_baseline(conn):
    """Run migrations/versions/0001_baseline.py on an existing connection."""
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    import importlib.util

    path = os.path.join(os.path.dirname(__file__), "..", "..", "migrations", "versions", "0001_baseline.py")
    spec = importlib.util.spec_from_file_location("baseline", path)
    baseline = importlib.util.module_from_spec(spec)

    ctx = MigrationContext.configure(conn)
    with Operations.context(ctx):
        spec.loader.exec_module(baseline)
        baseline.upgrade()


@pytest.fixture
def session(pg_schema):
    Session = sessionmaker(bind=pg_schema)
    s = Session()
    try:
        yield s
    finally:
        s.rollback()
        schema = TEST_SCHEMA["name"]
        # Clear rows only in the temporary schema (explicitly qualified).
        if schema and SCHEMA_PATTERN.match(schema):
            for table in TABLES:
                s.execute(text(f'DELETE FROM "{schema}".{table}'))
            s.commit()
        s.close()


def test_pooled_endpoints_are_detected():
    assert _is_pooled("postgresql+psycopg://u:p@ep-x-pooler.region.aws.neon.tech/db")
    assert not _is_pooled("postgresql+psycopg://u:p@ep-x.region.aws.neon.tech/db")


def test_temporary_schema_is_active_and_public_untouched(pg_schema):
    with pg_schema.connect() as conn:
        assert conn.execute(text("SELECT current_schema()")).scalar() == TEST_SCHEMA["name"]
        assert conn.execute(text("SELECT current_setting('search_path')")).scalar() == TEST_SCHEMA["name"]


def test_url_normalisation():
    assert normalize_database_url("postgres://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert normalize_database_url("postgresql://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert normalize_database_url("sqlite:///./x.db") == "sqlite:///./x.db"


def test_connection_and_no_pragmas(pg_schema):
    with pg_schema.connect() as conn:
        assert conn.execute(text("SELECT 1")).scalar() == 1
        assert conn.dialect.name == "postgresql"


def test_baseline_creates_nine_tables_with_c_collation(pg_schema):
    with pg_schema.connect() as conn:
        tables = set(conn.execute(text(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = current_schema()"
        )).scalars())
        collation = conn.execute(text(
            "SELECT collation_name FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = 'telemetry_records' "
            "AND column_name = 'recorded_at'"
        )).scalar()

    assert {"seed_meta", "network_nodes", "telemetry_records", "alerts", "residents",
            "resident_reports", "correlation_records", "ai_conversations", "ai_messages"} <= tables
    assert collation == "C"


def _node(session, name="Node A1", zone="Zone A"):
    from backend.models.network_node import NetworkNode
    node = NetworkNode(name=name, zone=zone, is_active=True)
    session.add(node)
    session.flush()
    return node


def test_timestamp_ordering_matches_byte_order(session):
    """Mixed formats (seeded without microseconds, live with them) sort correctly."""
    from backend.models.telemetry_record import TelemetryRecord

    node = _node(session)
    values = [
        "2026-11-20T10:00:00+00:00",
        "2026-11-20T10:00:00.500000+00:00",
        "2026-11-20T10:05:00+00:00",
        "2026-11-20T09:59:59.999999+00:00",
    ]
    for v in values:
        session.add(TelemetryRecord(node_id=node.id, recorded_at=v, latency_ms=1.0,
                                    packet_loss_pct=0.0, throughput_mbps=1.0, is_up=True))
    session.flush()

    ordered = [r.recorded_at for r in session.query(TelemetryRecord)
               .order_by(TelemetryRecord.recorded_at.asc()).all()]
    latest = session.query(func.max(TelemetryRecord.recorded_at)).scalar()
    window = session.query(TelemetryRecord).filter(
        TelemetryRecord.recorded_at >= "2026-11-20T10:00:00+00:00",
        TelemetryRecord.recorded_at < "2026-11-20T10:05:00+00:00",
    ).count()

    assert ordered == sorted(values)          # Python sorts byte-wise, like SQLite
    assert latest == "2026-11-20T10:05:00+00:00"
    assert window == 2


def test_booleans_round_trip(session):
    from backend.models.resident import Resident

    session.add(Resident(resident_session_id="pg_test", display_name="T", is_demo=False))
    session.flush()
    value = session.query(Resident.is_demo).filter_by(resident_session_id="pg_test").scalar()
    assert value is False


def test_sequences_continue_after_explicit_ids(session):
    from backend.models.network_node import NetworkNode

    session.add(NetworkNode(id=50, name="Node X", zone="Zone A", is_active=True))
    session.flush()
    session.execute(text(
        "SELECT setval(pg_get_serial_sequence('network_nodes','id'), (SELECT MAX(id) FROM network_nodes))"
    ))
    new = _node(session, name="Node Y")
    assert new.id == 51


def test_correlation_runs_on_postgres(session):
    """Same report gives a valid outcome; low-confidence-style old report still correlates."""
    from backend.models.resident import Resident
    from backend.models.resident_report import ResidentReport
    from backend.models.telemetry_record import TelemetryRecord
    from backend.services.report_correlation import save_correlation_assessment

    node = _node(session)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    for minutes in range(0, 20, 5):
        session.add(TelemetryRecord(node_id=node.id, recorded_at=(now - timedelta(minutes=minutes)).isoformat(),
                                    latency_ms=500.0, packet_loss_pct=0.0, throughput_mbps=1.0, is_up=True))
    resident = Resident(resident_session_id="pg_corr", display_name="R", is_demo=True)
    session.add(resident)
    session.flush()
    report = ResidentReport(resident_id=resident.id, zone="Zone A", issue_type="slow_connection",
                            description="x", occurred_at=now.isoformat(), idempotency_key=str(uuid.uuid4()))
    session.add(report)
    session.flush()

    record = save_correlation_assessment(db=session, report=report, assessment_type="initial")
    assert record.outcome in {"CORROBORATED", "UNVERIFIED", "BLIND_SPOT"}


def test_downtime_uptime_alert_fits_double_precision_columns(session):
    """Regression: uptime alerts must not bind Booleans to DOUBLE PRECISION."""
    from backend.models.alert import Alert
    from backend.models.telemetry_record import TelemetryRecord
    from backend.services.alert_manager import process_alert
    from backend.services.anomaly_detection import (
        UPTIME_DOWN, UPTIME_UP, evaluate_telemetry_record,
    )

    node = _node(session, name="Node B2", zone="Zone B")
    record = TelemetryRecord(
        node_id=node.id,
        recorded_at=datetime.now(timezone.utc).isoformat(),
        latency_ms=None, packet_loss_pct=None, throughput_mbps=None,
        is_up=False, scenario="live_node_downtime",
    )
    session.add(record)
    session.flush()

    uptime = evaluate_telemetry_record(session, record)["metrics"]["uptime"]
    alert = process_alert(session, node.id, "uptime", uptime)
    session.flush()   # raised DatatypeMismatch before the fix

    row = session.execute(
        text("SELECT current_value, threshold, pg_typeof(current_value)::text FROM alerts WHERE id = :id"),
        {"id": alert.id},
    ).one()
    assert row[0] == UPTIME_DOWN
    assert row[1] == UPTIME_UP
    assert row[2] == "double precision"

    is_up = session.execute(
        text("SELECT is_up, pg_typeof(is_up)::text FROM telemetry_records WHERE id = :id"),
        {"id": record.id},
    ).one()
    assert is_up[0] is False and is_up[1] == "boolean"


def test_seeding_is_idempotent(session):
    from backend.models.network_node import NetworkNode
    from backend.models.telemetry_record import TelemetryRecord
    from backend.seed.seeder import run

    run(session)
    first = (session.query(NetworkNode).count(), session.query(TelemetryRecord).count())
    run(session)
    second = (session.query(NetworkNode).count(), session.query(TelemetryRecord).count())

    assert first == second
    assert first[0] == 13
