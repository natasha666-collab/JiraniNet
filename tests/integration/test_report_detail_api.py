"""Endpoints used by the admin report detail, history and reassessment page."""

from datetime import datetime, timedelta, timezone
import json
import uuid


def submit_report(test_client, resident_headers, minutes_ago=5):
    response = test_client.post(
        "/api/reports",
        headers=resident_headers,
        json={
            "zone": "Zone A",
            "issue_type": "slow_connection",
            "description": "Slow internet in the evening.",
            "occurred_at": (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).isoformat(),
            "idempotency_key": str(uuid.uuid4()),
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_report_detail_page_is_served(test_client):
    response = test_client.get("/report-detail.html")

    assert response.status_code == 200
    assert "Assessment History" in response.text


def test_admin_detail_has_fields_used_by_ui(test_client, resident_headers, admin_headers):
    report_id = submit_report(test_client, resident_headers, minutes_ago=30)

    data = test_client.get(f"/api/reports/{report_id}", headers=admin_headers).json()

    for key in (
        "id", "zone", "issue_type", "description", "occurred_at", "submitted_at",
        "timestamp_confidence", "submission_delay_minutes", "outcome", "rationale",
    ):
        assert key in data
    assert data["timestamp_confidence"] == "medium"


def test_history_is_chronological_with_initial_then_reassessment(
    test_client, resident_headers, admin_headers
):
    report_id = submit_report(test_client, resident_headers)

    reassessed = test_client.post(f"/api/reports/{report_id}/reassess", headers=admin_headers)
    history = test_client.get(f"/api/reports/{report_id}/history", headers=admin_headers)

    assert reassessed.status_code == 200
    assert reassessed.json()["assessment_type"] == "reassessment"
    assert history.status_code == 200

    body = history.json()
    assert body["report_id"] == report_id
    types = [item["assessment_type"] for item in body["assessments"]]
    assert types == ["initial", "reassessment"]

    times = [item["assessed_at"] for item in body["assessments"]]
    assert times == sorted(times)

    for item in body["assessments"]:
        assert item["outcome"] in {"CORROBORATED", "UNVERIFIED", "BLIND_SPOT"}
        rationale = json.loads(item["rationale"])
        assert "summary" in rationale
        assert isinstance(rationale.get("evidence"), list)


def test_reassess_requires_admin(test_client, resident_headers):
    report_id = submit_report(test_client, resident_headers)

    as_resident = test_client.post(f"/api/reports/{report_id}/reassess", headers=resident_headers)
    no_token = test_client.post(f"/api/reports/{report_id}/reassess")
    history = test_client.get(f"/api/reports/{report_id}/history", headers=resident_headers).json()

    assert as_resident.status_code == 403
    assert no_token.status_code == 401
    assert len(history["assessments"]) == 1   # nothing was added


def test_detail_endpoints_require_auth_and_handle_missing_reports(test_client, admin_headers):
    assert test_client.get("/api/reports/1").status_code == 401
    assert test_client.get("/api/reports/1/history").status_code == 401
    assert test_client.get("/api/reports/999999", headers=admin_headers).status_code == 404
    assert test_client.get("/api/reports/999999/history", headers=admin_headers).status_code == 404
    assert test_client.post("/api/reports/999999/reassess", headers=admin_headers).status_code == 404
