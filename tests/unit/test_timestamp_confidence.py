"""Tests for report timestamp confidence (derived from occurred_at / submitted_at)."""

from datetime import datetime, timedelta, timezone
import uuid

import pytest

from backend.models.correlation_record import CorrelationRecord
from backend.services.timestamp_confidence import (
    assess_timestamp_confidence,
    is_too_far_in_future,
)

SUBMITTED = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)


def at(minutes_before: float) -> datetime:
    return SUBMITTED - timedelta(minutes=minutes_before)


# ── Thresholds ────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "minutes, level",
    [
        (0, "high"),
        (15, "high"),
        (15.5, "medium"),
        (16, "medium"),
        (60, "medium"),
        (60.5, "low"),
        (180, "low"),
        (60 * 24 * 3, "low"),
    ],
)
def test_threshold_levels(minutes, level):
    result = assess_timestamp_confidence(at(minutes), SUBMITTED)

    assert result["level"] == level
    assert result["delay_minutes"] == round(minutes, 1)


def test_timezone_offsets_are_normalized():
    # 13:50 in Nairobi (UTC+3) is 10:50 UTC: 70 minutes before 12:00 UTC.
    nairobi = timezone(timedelta(hours=3))
    occurred = datetime(2026, 11, 20, 13, 50, tzinfo=nairobi)

    result = assess_timestamp_confidence(occurred, SUBMITTED)

    assert result == {"level": "low", "delay_minutes": 70.0}


def test_iso_strings_with_offsets_are_supported():
    result = assess_timestamp_confidence(
        "2026-11-20T14:55:00+03:00",   # 11:55 UTC
        "2026-11-20T12:00:00+00:00",
    )

    assert result == {"level": "high", "delay_minutes": 5.0}


@pytest.mark.parametrize(
    "occurred, submitted",
    [
        ("not-a-date", SUBMITTED),
        (None, SUBMITTED),
        (datetime(2026, 11, 20, 11, 0), SUBMITTED),  # naive timestamp
        (at(5), ""),
    ],
)
def test_invalid_timestamps_are_unknown(occurred, submitted):
    assert assess_timestamp_confidence(occurred, submitted) == {
        "level": "unknown",
        "delay_minutes": None,
    }


def test_small_clock_skew_counts_as_high():
    occurred = SUBMITTED + timedelta(minutes=2)

    assert assess_timestamp_confidence(occurred, SUBMITTED) == {
        "level": "high",
        "delay_minutes": 0.0,
    }


def test_occurrence_far_after_submission_is_unknown():
    occurred = SUBMITTED + timedelta(hours=2)

    assert assess_timestamp_confidence(occurred, SUBMITTED)["level"] == "unknown"


def test_future_check_uses_tolerance():
    now = SUBMITTED
    assert is_too_far_in_future(now + timedelta(minutes=4), now) is False
    assert is_too_far_in_future(now + timedelta(minutes=6), now) is True


# ── API ───────────────────────────────────────────────────────────────────────
def payload(occurred_at: str, **overrides):
    data = {
        "zone": "Zone A",
        "issue_type": "slow_connection",
        "description": "Slow internet.",
        "occurred_at": occurred_at,
        "idempotency_key": str(uuid.uuid4()),
    }
    data.update(overrides)
    return data


def iso_minutes_ago(minutes: float, tz=timezone.utc) -> str:
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).astimezone(tz).isoformat()


def test_future_occurrence_is_rejected_and_not_stored(test_client, resident_headers):
    future = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()

    response = test_client.post("/api/reports", json=payload(future), headers=resident_headers)
    mine = test_client.get("/api/reports/mine", headers=resident_headers)

    assert response.status_code == 422
    assert mine.json() == []


def test_invalid_occurrence_is_rejected(test_client, resident_headers):
    response = test_client.post("/api/reports", json=payload("yesterday-ish"), headers=resident_headers)

    assert response.status_code == 422


def test_submission_keeps_original_occurrence_time(test_client, resident_headers):
    occurred = iso_minutes_ago(90, timezone(timedelta(hours=3)))

    response = test_client.post("/api/reports", json=payload(occurred), headers=resident_headers)

    assert response.status_code == 201
    body = response.json()
    assert datetime.fromisoformat(body["occurred_at"]) == datetime.fromisoformat(occurred)
    assert body["timestamp_confidence"] == "low"
    assert 89 <= body["submission_delay_minutes"] <= 92


def test_resident_and_admin_responses_include_confidence(
    test_client, resident_headers, admin_headers
):
    created = test_client.post(
        "/api/reports", json=payload(iso_minutes_ago(30)), headers=resident_headers
    ).json()

    mine = test_client.get("/api/reports/mine", headers=resident_headers).json()
    admin_list = test_client.get("/api/reports", headers=admin_headers).json()
    resident_detail = test_client.get(f"/api/reports/{created['id']}", headers=resident_headers).json()
    admin_detail = test_client.get(f"/api/reports/{created['id']}", headers=admin_headers).json()

    for item in (mine[0], admin_list[0], resident_detail, admin_detail):
        assert item["timestamp_confidence"] == "medium"
        assert 29 <= item["submission_delay_minutes"] <= 32


def test_low_confidence_report_is_still_correlated(test_client, db_session, resident_headers):
    response = test_client.post(
        "/api/reports",
        json=payload(iso_minutes_ago(60 * 6), issue_type="no_signal"),
        headers=resident_headers,
    )

    assert response.status_code == 201
    assert response.json()["timestamp_confidence"] == "low"

    records = (
        db_session.query(CorrelationRecord)
        .filter(CorrelationRecord.report_id == response.json()["id"])
        .all()
    )

    # Correlation ran as usual; its outcome comes from telemetry, not confidence.
    assert len(records) == 1
    assert records[0].outcome in {"CORROBORATED", "UNVERIFIED", "BLIND_SPOT"}


def test_confidence_does_not_change_outcome(test_client, resident_headers):
    """Same zone and issue type, different delays: outcomes are identical."""
    fresh = test_client.post(
        "/api/reports", json=payload(iso_minutes_ago(1)), headers=resident_headers
    ).json()
    late = test_client.post(
        "/api/reports", json=payload(iso_minutes_ago(60 * 6)), headers=resident_headers
    ).json()

    fresh_detail = test_client.get(f"/api/reports/{fresh['id']}", headers=resident_headers).json()
    late_detail = test_client.get(f"/api/reports/{late['id']}", headers=resident_headers).json()

    assert fresh_detail["timestamp_confidence"] == "high"
    assert late_detail["timestamp_confidence"] == "low"
    # No telemetry exists in this test database, so both are Blind Spot:
    # the outcome is decided by telemetry, not by timestamp confidence.
    assert fresh_detail["outcome"] == late_detail["outcome"] == "BLIND_SPOT"
    assert "timestamp_confidence" not in (fresh_detail["rationale"] or "")
