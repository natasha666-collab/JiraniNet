"""Tests for server-side resident identity management."""

from backend.models.resident import Resident
from backend.services.resident_identity import (
    get_resident_session_id,
    get_or_create_live_resident,
)


def test_resident_session_id_is_stable():
    first_id = get_resident_session_id()
    second_id = get_resident_session_id()

    assert first_id == second_id
    assert first_id.startswith("resident_")


def test_live_resident_is_created(db_session):
    resident = get_or_create_live_resident(db_session)

    assert resident.id is not None
    assert resident.display_name == "Live Demo Resident"
    assert resident.is_demo is True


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
