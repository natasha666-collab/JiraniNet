"""
tests/unit/test_seed_idempotency.py
─────────────────────────────────────
Unit tests for the seed_meta version-marker mechanism.

Covers (from design spec §12.2 and TD-05):
- Second startup does not add duplicate nodes or telemetry.
- seed_meta version guard fires correctly.
- Node count = 13 after any number of startups (Milestone 2 — stubbed here).
- needs_seeding() returns True on fresh DB.
- needs_seeding() returns False after seeding.
- needs_seeding() returns True when seed version changes.
- run() writes seed_meta row.
- run() is idempotent (multiple calls do not error or duplicate rows).
"""

"""Tests for database seeding and historical telemetry generation."""

import json

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.database import Base
from backend.models.seed_meta import SeedMeta
from backend.models.network_node import NetworkNode
from backend.models.telemetry_record import TelemetryRecord
from backend.seed import seeder
from backend.seed.seeder import (
    needs_seeding,
    run,
    _write_seed_meta,
    _get_seed_meta,
)


@pytest.fixture
def db_session():
    """Create a fresh in-memory database for each test."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )

    Base.metadata.create_all(bind=engine)

    TestSession = sessionmaker(bind=engine)
    session = TestSession()

    yield session

    session.close()
    engine.dispose()


class TestNeedsSeeding:
    """Tests for determining whether database seeding is required."""

    def test_returns_true_on_fresh_db(self, db_session):
        assert needs_seeding(db_session) is True

    def test_returns_false_after_current_version_is_written(
        self, db_session
    ):
        _write_seed_meta(db_session, {"network_nodes": 13})

        assert needs_seeding(db_session) is False

    def test_returns_true_when_version_is_outdated(
        self, db_session, monkeypatch
    ):
        monkeypatch.setattr(seeder, "SEED_VERSION", "1.0")

        old_record = SeedMeta(
            id=1,
            seed_version="0.9",
            seeded_at="2026-01-01T00:00:00+00:00",
            record_counts=json.dumps({}),
        )
        db_session.add(old_record)
        db_session.flush()

        assert needs_seeding(db_session) is True

    def test_returns_false_when_version_matches(
        self, db_session
    ):
        _write_seed_meta(db_session, {"network_nodes": 13})

        assert needs_seeding(db_session) is False


class TestRunSeeder:
    """Tests for the main database seeding process."""

    def test_run_writes_seed_metadata(self, db_session):
        run(db_session)

        metadata = _get_seed_meta(db_session)

        assert metadata is not None
        assert metadata.seed_version == seeder.SEED_VERSION

    def test_run_uses_configured_version(
        self, db_session, monkeypatch
    ):
        monkeypatch.setattr(seeder, "SEED_VERSION", "1.0")

        run(db_session)

        metadata = _get_seed_meta(db_session)

        assert metadata.seed_version == "1.0"

    def test_repeated_run_does_not_duplicate_metadata(
        self, db_session
    ):
        run(db_session)
        run(db_session)

        assert db_session.query(SeedMeta).count() == 1

    def test_seed_metadata_contains_valid_json(self, db_session):
        run(db_session)

        metadata = _get_seed_meta(db_session)
        counts = json.loads(metadata.record_counts)

        assert isinstance(counts, dict)
        assert "network_nodes" in counts
        assert "telemetry_records" in counts

    def test_run_skips_when_database_is_current(
        self, db_session
    ):
        run(db_session)

        original_count = db_session.query(
            TelemetryRecord
        ).count()

        run(db_session)

        new_count = db_session.query(
            TelemetryRecord
        ).count()

        assert new_count == original_count

    def test_version_mismatch_reseeds_without_duplicates(
        self, db_session, monkeypatch
    ):
        monkeypatch.setattr(seeder, "SEED_VERSION", "0.9")
        run(db_session)

        first_count = (
            db_session.query(TelemetryRecord)
            .filter_by(scenario="historical_seed")
            .count()
        )

        assert first_count == 26208

        monkeypatch.setattr(seeder, "SEED_VERSION", "1.0")
        run(db_session)

        second_count = (
            db_session.query(TelemetryRecord)
            .filter_by(scenario="historical_seed")
            .count()
        )

        assert second_count == 26208
        assert db_session.query(SeedMeta).count() == 1

    def test_run_creates_expected_historical_telemetry(
        self, db_session
    ):
        run(db_session)

        # Verify that all 13 network nodes exist.
        assert db_session.query(NetworkNode).count() == 13

        # Verify the total historical telemetry records.
        historical_count = (
            db_session.query(TelemetryRecord)
            .filter_by(scenario="historical_seed")
            .count()
        )

        assert historical_count == 26208

        # Verify that every node has exactly 2,016 records.
        nodes = db_session.query(NetworkNode).all()

        for node in nodes:
            node_count = (
                db_session.query(TelemetryRecord)
                .filter_by(
                    node_id=node.id,
                    scenario="historical_seed",
                )
                .count()
            )

            assert node_count == 2016, (
                f"{node.name} has {node_count} records "
                "instead of 2016"
            )
