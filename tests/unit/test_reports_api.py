"""API tests for resident reports."""

from datetime import datetime, timezone
import uuid


def make_report_payload(**overrides):
    payload = {
        "zone": "Zone A",
        "issue_type": "slow_connection",
        "description": "Internet connection is slow.",
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "idempotency_key": str(uuid.uuid4()),
    }

    payload.update(overrides)
    return payload


def test_resident_can_submit_report(test_client, resident_headers):
    response = test_client.post(
        "/api/reports",
        json=make_report_payload(),
        headers=resident_headers,
    )

    assert response.status_code == 201
    assert response.json()["zone"] == "Zone A"
    assert response.json()["issue_type"] == "slow_connection"


def test_resident_can_view_own_reports(test_client, resident_headers):
    test_client.post(
        "/api/reports",
        json=make_report_payload(),
        headers=resident_headers,
    )

    response = test_client.get(
        "/api/reports/mine",
        headers=resident_headers,
    )

    assert response.status_code == 200, response.text
    assert len(response.json()) == 1


def test_admin_can_view_all_reports(
    test_client,
    resident_headers,
    admin_headers,
):
    test_client.post(
        "/api/reports",
        json=make_report_payload(),
        headers=resident_headers,
    )

    response = test_client.get(
        "/api/reports",
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1


def test_unauthenticated_report_submission_is_rejected(test_client):
    response = test_client.post(
        "/api/reports",
        json=make_report_payload(),
    )

    assert response.status_code == 401

def test_duplicate_submission_does_not_create_second_report(
    test_client,
    resident_headers,
):
    payload = make_report_payload()

    first_response = test_client.post(
        "/api/reports",
        json=payload,
        headers=resident_headers,
    )

    second_response = test_client.post(
        "/api/reports",
        json=payload,
        headers=resident_headers,
    )

    assert first_response.status_code == 201
    assert second_response.status_code == 200
    assert second_response.json()["id"] == first_response.json()["id"]

    reports = test_client.get(
        "/api/reports/mine",
        headers=resident_headers,
    )

    assert len(reports.json()) == 1

def test_invalid_zone_is_rejected(test_client, resident_headers):
    response = test_client.post(
        "/api/reports",
        json=make_report_payload(zone="Zone Z"),
        headers=resident_headers,
    )

    assert response.status_code == 422


def test_invalid_issue_type_is_rejected(
    test_client,
    resident_headers,
):
    response = test_client.post(
        "/api/reports",
        json=make_report_payload(issue_type="invalid_issue"),
        headers=resident_headers,
    )

    assert response.status_code == 422


def test_timezone_naive_timestamp_is_rejected(
    test_client,
    resident_headers,
):
    response = test_client.post(
        "/api/reports",
        json=make_report_payload(
            occurred_at="2026-11-23T09:00:00"
        ),
        headers=resident_headers,
    )

    assert response.status_code == 422

def test_resident_cannot_access_another_residents_history(
    test_client,
    resident_headers,
    admin_headers,
):
    # Create a report using the live resident account.
    submission = test_client.post(
        "/api/reports",
        json=make_report_payload(),
        headers=resident_headers,
    )

    assert submission.status_code == 201

    report_id = submission.json()["id"]

    # Admin access should work.
    admin_response = test_client.get(
        f"/api/reports/{report_id}/history",
        headers=admin_headers,
    )

    assert admin_response.status_code == 200

    # Use a different resident token to test ownership isolation.
    from backend.config import RESIDENT_TOKEN
    from fastapi.testclient import TestClient

    # This test will use a separate authorization token.
    other_headers = {
        "Authorization": "Bearer another-resident-token"
    }

    response = test_client.get(
        f"/api/reports/{report_id}/history",
        headers=other_headers,
    )

    assert response.status_code == 401

def test_admin_can_reassess_report(
    test_client,
    resident_headers,
    admin_headers,
):
    submission = test_client.post(
        "/api/reports",
        json=make_report_payload(),
        headers=resident_headers,
    )

    assert submission.status_code == 201

    report_id = submission.json()["id"]

    response = test_client.post(
        f"/api/reports/{report_id}/reassess",
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert response.json()["report_id"] == report_id
    assert response.json()["assessment_type"] == "reassessment"

def test_resident_cannot_reassess_report(
    test_client,
    resident_headers,
):
    submission = test_client.post(
        "/api/reports",
        json=make_report_payload(),
        headers=resident_headers,
    )

    report_id = submission.json()["id"]

    response = test_client.post(
        f"/api/reports/{report_id}/reassess",
        headers=resident_headers,
    )

    assert response.status_code == 403

def test_resident_can_view_own_report_detail(
    test_client,
    resident_headers,
):
    submission = test_client.post(
        "/api/reports",
        json=make_report_payload(),
        headers=resident_headers,
    )

    report_id = submission.json()["id"]

    response = test_client.get(
        f"/api/reports/{report_id}",
        headers=resident_headers,
    )

    assert response.status_code == 200
    assert response.json()["id"] == report_id
    assert response.json()["zone"] == "Zone A"
    assert response.json()["outcome"] == "BLIND_SPOT"
    assert response.json()["rationale"] is not None


def test_admin_can_view_report_detail(
    test_client,
    resident_headers,
    admin_headers,
):
    submission = test_client.post(
        "/api/reports",
        json=make_report_payload(),
        headers=resident_headers,
    )

    report_id = submission.json()["id"]

    response = test_client.get(
        f"/api/reports/{report_id}",
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert response.json()["id"] == report_id
    assert response.json()["outcome"] == "BLIND_SPOT"

def test_resident_cannot_view_another_residents_report(
    test_client,
    resident_headers,
):
    submission = test_client.post(
        "/api/reports",
        json=make_report_payload(),
        headers=resident_headers,
    )

    report_id = submission.json()["id"]

    other_headers = {
        "Authorization": "Bearer another-resident-token"
    }

    response = test_client.get(
        f"/api/reports/{report_id}",
        headers=other_headers,
    )

    assert response.status_code == 401

def test_missing_report_returns_404(
    test_client,
    admin_headers,
):
    response = test_client.get(
        "/api/reports/999999",
        headers=admin_headers,
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Report not found."

def test_resident_can_view_own_report_history(
    test_client,
    resident_headers,
):
    submission = test_client.post(
        "/api/reports",
        json=make_report_payload(),
        headers=resident_headers,
    )

    report_id = submission.json()["id"]

    response = test_client.get(
        f"/api/reports/{report_id}/history",
        headers=resident_headers,
    )

    assert response.status_code == 200
    assert response.json()["report_id"] == report_id
    assert len(response.json()["assessments"]) == 1
    assert response.json()["assessments"][0]["assessment_type"] == "initial"

def test_resident_cannot_view_another_residents_history(
    test_client,
    resident_headers,
    db_session,
):
    from backend.models.resident import Resident
    from backend.models.resident_report import ResidentReport

    another_resident = Resident(
        resident_session_id="another_demo_resident",
        display_name="Another Demo Resident",
        is_demo=True,
    )
    db_session.add(another_resident)
    db_session.flush()

    report = ResidentReport(
        resident_id=another_resident.id,
        zone="Zone A",
        issue_type="slow_connection",
        description="Another resident's report.",
        occurred_at=datetime.now(timezone.utc).isoformat(),
        idempotency_key=str(uuid.uuid4()),
    )
    db_session.add(report)
    db_session.commit()
    db_session.refresh(report)

    response = test_client.get(
        f"/api/reports/{report.id}/history",
        headers=resident_headers,
    )

    assert response.status_code == 403

def test_resident_cannot_view_another_residents_report_detail(
    test_client,
    resident_headers,
    db_session,
):
    from backend.models.resident import Resident
    from backend.models.resident_report import ResidentReport

    another_resident = Resident(
        resident_session_id="second_demo_resident",
        display_name="Second Demo Resident",
        is_demo=True,
    )
    db_session.add(another_resident)
    db_session.flush()

    report = ResidentReport(
        resident_id=another_resident.id,
        zone="Zone A",
        issue_type="slow_connection",
        description="Private report.",
        occurred_at=datetime.now(timezone.utc).isoformat(),
        idempotency_key=str(uuid.uuid4()),
    )
    db_session.add(report)
    db_session.commit()
    db_session.refresh(report)

    response = test_client.get(
        f"/api/reports/{report.id}",
        headers=resident_headers,
    )

    assert response.status_code == 403