"""Tests for simulated resident seeding."""

from backend.models.resident import Resident
from backend.seed.resident_seeder import seed_residents


def test_seed_residents_creates_six_demo_residents(db_session):
    residents = seed_residents(db_session)

    assert len(residents) == 6
    assert all(resident.is_demo for resident in residents)

    count = db_session.query(Resident).count()
    assert count == 6


def test_seed_residents_is_idempotent(db_session):
    first_run = seed_residents(db_session)
    second_run = seed_residents(db_session)

    assert len(first_run) == 6
    assert len(second_run) == 6

    count = db_session.query(Resident).count()
    assert count == 6


def test_seeded_residents_have_distinct_identities(db_session):
    residents = seed_residents(db_session)

    session_ids = [
        resident.resident_session_id
        for resident in residents
    ]

    assert len(session_ids) == len(set(session_ids))
