"""Stage 2: stable resident ownership, independent of the resident token.

Read-only endpoints must never create resident rows; only writes (report
submission, AI conversations) create the live resident, exactly once.
"""

import uuid
from datetime import datetime, timezone

import pytest

from backend import config
from backend.auth import dependencies
from backend.models.resident import Resident
from backend.models.resident_report import ResidentReport
from backend.services.ai_service import AIService
from backend.services.resident_identity import LIVE_RESIDENT_SESSION_ID

ADMIN = "test-admin-token"
RESIDENT = "test-resident-token"
ROTATED = "rotated-resident-token-0123456789"


def _bearer(token):
    return {"Authorization": f"Bearer {token}"}


def _payload(zone="Zone A"):
    return {
        "zone": zone,
        "issue_type": "slow_connection",
        "description": "Slow connection.",
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "idempotency_key": str(uuid.uuid4()),
    }


def _resident_count(db):
    return db.query(Resident).count()


def _add_report(db, resident, zone="Zone B"):
    report = ResidentReport(
        resident_id=resident.id,
        zone=zone,
        issue_type="no_signal",
        description="Seeded for ownership test.",
        occurred_at=datetime.now(timezone.utc).isoformat(),
        idempotency_key=str(uuid.uuid4()),
    )
    db.add(report)
    db.flush()
    return report


@pytest.fixture
def rotate_resident_token(monkeypatch):
    """Simulate changing JIRANINET_RESIDENT_TOKEN (e.g. on Render)."""
    def rotate(new_token=ROTATED):
        monkeypatch.setattr(config, "RESIDENT_TOKEN", new_token)
        monkeypatch.setattr(dependencies, "RESIDENT_TOKEN", new_token)
        return new_token
    return rotate


# ── Ownership survives token changes ──────────────────────────────────────────

def test_reports_survive_resident_token_rotation(test_client, rotate_resident_token):
    created = test_client.post("/api/reports", json=_payload(), headers=_bearer(RESIDENT))
    assert created.status_code == 201
    report_id = created.json()["id"]

    new_token = rotate_resident_token()
    assert test_client.get("/api/reports/mine", headers=_bearer(RESIDENT)).status_code == 401

    mine = test_client.get("/api/reports/mine", headers=_bearer(new_token))
    assert mine.status_code == 200
    assert [r["id"] for r in mine.json()] == [report_id]

    assert test_client.get(f"/api/reports/{report_id}", headers=_bearer(new_token)).status_code == 200
    assert test_client.get(f"/api/reports/{report_id}/history",
                           headers=_bearer(new_token)).status_code == 200


def test_session_token_and_master_token_see_the_same_reports(test_client):
    test_client.post("/api/reports", json=_payload(), headers=_bearer(RESIDENT))
    session = test_client.post(
        "/api/auth/session", json={"token": RESIDENT, "role": "resident"}
    ).json()["session_token"]

    by_master = test_client.get("/api/reports/mine", headers=_bearer(RESIDENT)).json()
    by_session = test_client.get("/api/reports/mine", headers=_bearer(session)).json()
    assert len(by_master) == 1
    assert by_master == by_session


def test_migrated_live_resident_row_is_recognised(test_client, db_session):
    """Production resident 7 after the option (b) update: key live_demo_resident."""
    live = Resident(resident_session_id=LIVE_RESIDENT_SESSION_ID,
                    display_name="Live Demo Resident", is_demo=True)
    other = Resident(resident_session_id="demo_resident_001",
                     display_name="Demo Resident 1", is_demo=True)
    db_session.add_all([live, other])
    db_session.flush()
    mine_ids = {_add_report(db_session, live).id, _add_report(db_session, live).id}
    foreign = _add_report(db_session, other)

    response = test_client.get("/api/reports/mine", headers=_bearer(RESIDENT))
    assert response.status_code == 200
    assert {r["id"] for r in response.json()} == mine_ids

    profile = test_client.get("/api/reports/profile", headers=_bearer(RESIDENT)).json()
    assert profile == {"id": live.id, "display_name": "Live Demo Resident", "is_demo": True}

    # Ownership isolation still applies to other residents' reports.
    assert test_client.get(f"/api/reports/{foreign.id}", headers=_bearer(RESIDENT)).status_code == 403
    assert test_client.get(f"/api/reports/{foreign.id}/history",
                           headers=_bearer(RESIDENT)).status_code == 403

    # New submissions attach to the same existing row; no second live resident.
    created = test_client.post("/api/reports", json=_payload(), headers=_bearer(RESIDENT))
    assert created.status_code == 201
    assert db_session.query(Resident).filter_by(
        resident_session_id=LIVE_RESIDENT_SESSION_ID).count() == 1
    assert db_session.get(ResidentReport, created.json()["id"]).resident_id == live.id


def test_old_token_derived_resident_is_not_the_live_resident(test_client, db_session):
    """A resident keyed by the old HMAC identity is not picked up implicitly."""
    old = Resident(resident_session_id="resident_" + "ab" * 32,
                   display_name="Live Demo Resident", is_demo=True)
    db_session.add(old)
    db_session.flush()
    _add_report(db_session, old)

    assert test_client.get("/api/reports/mine", headers=_bearer(RESIDENT)).json() == []


# ── Read-only endpoints never create residents ───────────────────────────────

def test_read_only_endpoints_create_no_resident_rows(test_client, db_session):
    owner = Resident(resident_session_id="demo_resident_002",
                     display_name="Demo Resident 2", is_demo=True)
    db_session.add(owner)
    db_session.flush()
    report = _add_report(db_session, owner)
    before = _resident_count(db_session)

    mine = test_client.get("/api/reports/mine", headers=_bearer(RESIDENT))
    assert mine.status_code == 200 and mine.json() == []

    profile = test_client.get("/api/reports/profile", headers=_bearer(RESIDENT))
    assert profile.status_code == 200
    assert profile.json() == {"id": None, "display_name": "Live Demo Resident", "is_demo": True}

    assert test_client.get(f"/api/reports/{report.id}", headers=_bearer(RESIDENT)).status_code == 403
    assert test_client.get(f"/api/reports/{report.id}/history",
                           headers=_bearer(RESIDENT)).status_code == 403

    assert _resident_count(db_session) == before
    assert db_session.query(Resident).filter_by(
        resident_session_id=LIVE_RESIDENT_SESSION_ID).count() == 0


def test_missing_report_is_still_404_for_residents(test_client):
    assert test_client.get("/api/reports/99999", headers=_bearer(RESIDENT)).status_code == 404
    assert test_client.get("/api/reports/99999/history", headers=_bearer(RESIDENT)).status_code == 404


# ── Writes create exactly one live resident ───────────────────────────────────

def test_first_submission_creates_exactly_one_live_resident(test_client, db_session):
    assert _resident_count(db_session) == 0
    for _ in range(3):
        assert test_client.post("/api/reports", json=_payload(),
                                headers=_bearer(RESIDENT)).status_code == 201

    live = db_session.query(Resident).filter_by(resident_session_id=LIVE_RESIDENT_SESSION_ID).all()
    assert len(live) == 1 and _resident_count(db_session) == 1
    assert live[0].display_name == "Live Demo Resident" and live[0].is_demo is True

    mine = test_client.get("/api/reports/mine", headers=_bearer(RESIDENT)).json()
    assert len(mine) == 3

    profile = test_client.get("/api/reports/profile", headers=_bearer(RESIDENT)).json()
    assert profile["id"] == live[0].id


def test_ai_conversation_owner_is_the_live_resident_and_stable(db_session, monkeypatch):
    first = AIService._get_owner(db_session, "resident")
    second = AIService._get_owner(db_session, "resident")
    assert first == second
    live = db_session.query(Resident).filter_by(resident_session_id=LIVE_RESIDENT_SESSION_ID).one()
    assert live.id == first

    monkeypatch.setattr(config, "RESIDENT_TOKEN", ROTATED)    # rotation does not change owner
    assert AIService._get_owner(db_session, "resident") == first
    assert AIService._get_owner(db_session, "admin") == 1


# ── Role authorization is unchanged ───────────────────────────────────────────

def test_admin_still_sees_every_report_and_residents_cannot_list_all(test_client, db_session):
    other = Resident(resident_session_id="demo_resident_003",
                     display_name="Demo Resident 3", is_demo=True)
    db_session.add(other)
    db_session.flush()
    foreign = _add_report(db_session, other)
    own = test_client.post("/api/reports", json=_payload(), headers=_bearer(RESIDENT)).json()

    all_reports = test_client.get("/api/reports", headers=_bearer(ADMIN))
    assert all_reports.status_code == 200
    assert {foreign.id, own["id"]} <= {r["id"] for r in all_reports.json()}

    assert test_client.get(f"/api/reports/{foreign.id}", headers=_bearer(ADMIN)).status_code == 200
    assert test_client.get("/api/reports", headers=_bearer(RESIDENT)).status_code == 403
    assert test_client.get("/api/reports/mine", headers=_bearer(ADMIN)).status_code == 403
    assert test_client.get("/api/reports/profile", headers=_bearer(ADMIN)).status_code == 403
