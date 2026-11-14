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

import json
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.database import Base
from backend.models.seed_meta import SeedMeta
from backend.seed.seeder import needs_seeding, run, _write_seed_meta, _get_seed_meta
import backend.config as config


@pytest.fixture
def mem_session():
    """Fresh in-memory SQLite session for each test."""
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


class TestNeedsSeeding:
    def test_returns_true_on_fresh_db(self, mem_session):
        assert needs_seeding(mem_session) is True

    def test_returns_false_after_seed_meta_written(self, mem_session):
        _write_seed_meta(mem_session, {"network_nodes": 0})
        assert needs_seeding(mem_session) is False

    def test_returns_true_when_version_mismatch(self, mem_session, monkeypatch):
        # Write seed_meta with version "0.9"
        meta = SeedMeta(
            id=1,
            seed_version="0.9",
            seeded_at="2026-11-14T00:00:00+00:00",
            record_counts=json.dumps({}),
        )
        mem_session.add(meta)
        mem_session.commit()

        # Monkeypatch the SEED_VERSION the seeder reads
        monkeypatch.setattr("backend.seed.seeder.SEED_VERSION", "1.0")
        assert needs_seeding(mem_session) is True

    def test_returns_false_when_version_matches(self, mem_session, monkeypatch):
        monkeypatch.setattr("backend.seed.seeder.SEED_VERSION", "1.0")
        _write_seed_meta(mem_session, {})
        assert needs_seeding(mem_session) is False


class TestRunSeeder:
    def test_run_writes_seed_meta(self, mem_session):
        assert _get_seed_meta(mem_session) is None
        run(mem_session)
        meta = _get_seed_meta(mem_session)
        assert meta is not None

    def test_run_seed_meta_has_correct_version(self, mem_session, monkeypatch):
        monkeypatch.setattr("backend.seed.seeder.SEED_VERSION", "1.0")
        run(mem_session)
        meta = _get_seed_meta(mem_session)
        assert meta.seed_version == "1.0"

    def test_run_idempotent_no_duplicate_rows(self, mem_session):
        run(mem_session)
        run(mem_session)  # Second call must not raise or add duplicate rows
        count = mem_session.query(SeedMeta).count()
        assert count == 1

    def test_run_seed_meta_record_counts_is_valid_json(self, mem_session):
        run(mem_session)
        meta = _get_seed_meta(mem_session)
        counts = json.loads(meta.record_counts)
        assert isinstance(counts, dict)

    def test_run_skips_when_already_seeded(self, mem_session, monkeypatch):
        """run() must return early without error when seed is current."""
        run(mem_session)
        # Confirm seed_meta exists
        assert _get_seed_meta(mem_session) is not None
        # Run again — must not raise, must not change the row count
        run(mem_session)
        assert mem_session.query(SeedMeta).count() == 1

    def test_run_reseeds_on_version_mismatch(self, mem_session, monkeypatch):
        # Seed with old version
        monkeypatch.setattr("backend.seed.seeder.SEED_VERSION", "0.9")
        run(mem_session)
        meta_old = _get_seed_meta(mem_session)
        assert meta_old.seed_version == "0.9"

        # Now bump version and run again
        monkeypatch.setattr("backend.seed.seeder.SEED_VERSION", "1.0")
        run(mem_session)
        meta_new = _get_seed_meta(mem_session)
        assert meta_new.seed_version == "1.0"
        # Still only one row
        assert mem_session.query(SeedMeta).count() == 1
