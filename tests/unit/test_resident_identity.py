"""Tests for server-side resident identity management."""

from backend import config
from backend.models.resident import Resident
from backend.services.resident_identity import (
    LIVE_RESIDENT_SESSION_ID,
    find_live_resident,
    get_resident_session_id,
    get_or_create_live_resident,
)


def test_resident_session_id_is_stable():
    first_id = get_resident_session_id()
    second_id = get_resident_session_id()

    assert first_id == second_id
    assert first_id == "live_demo_resident"
    assert first_id == LIVE_RESIDENT_SESSION_ID


def test_resident_session_id_does_not_depend_on_the_resident_token(monkeypatch):
    before = get_resident_session_id()
    monkeypatch.setattr(config, "RESIDENT_TOKEN", "a-completely-different-resident-token")
    assert get_resident_session_id() == before == "live_demo_resident"


def test_resident_session_id_never_contains_the_token():
    assert config.RESIDENT_TOKEN not in get_resident_session_id()


def test_live_resident_is_created(db_session):
    resident = get_or_create_live_resident(db_session)

    assert resident.id is not None
    assert resident.display_name == "Live Demo Resident"
    assert resident.is_demo is True
    assert resident.resident_session_id == "live_demo_resident"


def test_live_resident_is_reused(db_session):
    first = get_or_create_live_resident(db_session)
    second = get_or_create_live_resident(db_session)

    assert first.id == second.id

    count = (
        db_session.query(Resident)
        .filter(Resident.display_name == "Live Demo Resident")
        .count()
    )

    assert count == 1


def test_find_live_resident_is_read_only(db_session):
    assert find_live_resident(db_session) is None
    assert db_session.query(Resident).count() == 0
    assert not db_session.new                      # nothing pending either


def test_find_live_resident_returns_existing_row(db_session):
    created = get_or_create_live_resident(db_session)
    assert find_live_resident(db_session).id == created.id


def test_find_live_resident_ignores_other_residents(db_session):
    db_session.add(Resident(resident_session_id="demo_resident_001",
                            display_name="Demo Resident 1", is_demo=True))
    db_session.add(Resident(resident_session_id="resident_0123abcd",   # old HMAC-style id
                            display_name="Live Demo Resident", is_demo=True))
    db_session.flush()
    assert find_live_resident(db_session) is None
