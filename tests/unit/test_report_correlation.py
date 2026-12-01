"""Tests for resident report correlation rules."""

import pytest
import json

from backend.services.report_correlation import (
    ISSUE_METRIC_MAP,
    get_relevant_metrics,
)


def test_slow_connection_metrics():
    assert get_relevant_metrics("slow_connection") == (
        "latency_ms",
        "throughput_mbps",
    )


def test_intermittent_connection_metrics():
    assert get_relevant_metrics("intermittent_connection") == (
        "packet_loss_pct",
        "uptime",
    )


def test_no_signal_uses_uptime():
    assert get_relevant_metrics("no_signal") == ("uptime",)


def test_other_uses_all_metrics():
    assert get_relevant_metrics("other") == (
        "latency_ms",
        "packet_loss_pct",
        "throughput_mbps",
        "uptime",
    )


def test_all_configured_issue_types_have_mappings():
    from backend.config import VALID_ISSUE_TYPES

    assert set(ISSUE_METRIC_MAP) == set(VALID_ISSUE_TYPES)


def test_unsupported_issue_type_is_rejected():
    with pytest.raises(ValueError, match="Unsupported issue type"):
        get_relevant_metrics("unsupported_issue")


from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from backend.models.network_node import NetworkNode
from backend.models.telemetry_record import TelemetryRecord
from backend.services.report_correlation import assess_report


def create_correlation_node(db_session):
    node = NetworkNode(
        name="Correlation Test Node",
        zone="A",
        is_active=True,
    )
    db_session.add(node)
    db_session.flush()
    return node


def create_correlation_baseline(db_session, node, incident_at):
    """Create five constant historical readings for baseline testing."""

    for days_ago in range(2, 7):
        recorded_at = incident_at - timedelta(days=days_ago)

        db_session.add(
            TelemetryRecord(
                node_id=node.id,
                recorded_at=recorded_at.isoformat(),
                latency_ms=10.0,
                packet_loss_pct=1.0,
                throughput_mbps=100.0,
                is_up=True,
                scenario="test",
            )
        )

    db_session.flush()


def create_incident_record(
    db_session,
    node,
    incident_at,
    latency=10.0,
    throughput=100.0,
    is_up=True,
):
    recorded_at = incident_at - timedelta(minutes=1)

    record = TelemetryRecord(
        node_id=node.id,
        recorded_at=recorded_at.isoformat(),
        latency_ms=latency,
        packet_loss_pct=1.0,
        throughput_mbps=throughput,
        is_up=is_up,
        scenario="test",
    )

    db_session.add(record)
    db_session.flush()


def make_report(issue_type, occurred_at, zone="A"):
    return SimpleNamespace(
        issue_type=issue_type,
        occurred_at=occurred_at.isoformat(),
        zone=zone,
    )


def test_report_without_telemetry_is_blind_spot(db_session):
    incident_at = datetime(2026, 11, 23, 9, 0, tzinfo=timezone.utc)

    report = make_report("slow_connection", incident_at)

    result = assess_report(db_session, report)

    assert result["outcome"] == "BLIND_SPOT"


def test_no_signal_is_corroborated_when_node_is_down(db_session):
    incident_at = datetime(2026, 11, 23, 9, 0, tzinfo=timezone.utc)

    node = create_correlation_node(db_session)

    create_incident_record(
        db_session,
        node,
        incident_at,
        latency=None,
        throughput=None,
        is_up=False,
    )

    report = make_report("no_signal", incident_at)

    result = assess_report(db_session, report)

    assert result["outcome"] == "CORROBORATED"


def test_other_requires_two_distinct_anomalous_metrics(db_session):
    incident_at = datetime(2026, 11, 23, 9, 0, tzinfo=timezone.utc)

    node = create_correlation_node(db_session)

    create_correlation_baseline(db_session, node, incident_at)

    create_incident_record(
        db_session,
        node,
        incident_at,
        latency=20.0,
        throughput=100.0,
    )

    report = make_report("other", incident_at)

    result = assess_report(db_session, report)

    assert result["outcome"] == "UNVERIFIED"


def test_other_is_corroborated_by_two_distinct_anomalous_metrics(db_session):
    incident_at = datetime(2026, 11, 23, 9, 0, tzinfo=timezone.utc)

    node = create_correlation_node(db_session)

    create_correlation_baseline(db_session, node, incident_at)

    create_incident_record(
        db_session,
        node,
        incident_at,
        latency=20.0,
        throughput=50.0,
    )

    report = make_report("other", incident_at)

    result = assess_report(db_session, report)

    assert result["outcome"] == "CORROBORATED"

def test_down_node_numeric_metrics_do_not_corroborate_report(db_session):
    incident_at = datetime(
        2026, 11, 23, 9, 0, tzinfo=timezone.utc
    )

    node = create_correlation_node(db_session)

    create_correlation_baseline(db_session, node, incident_at)

    create_incident_record(
        db_session,
        node,
        incident_at,
        latency=100.0,
        throughput=10.0,
        is_up=False,
    )

    report = make_report("slow_connection", incident_at)

    result = assess_report(db_session, report)

    assert result["outcome"] == "BLIND_SPOT"

def test_save_correlation_assessment_persists_record(db_session):
    from backend.models.resident import Resident
    from backend.models.resident_report import ResidentReport
    from backend.models.correlation_record import CorrelationRecord
    from backend.services.report_correlation import (
        save_correlation_assessment,
    )

    incident_at = datetime(
        2026, 11, 23, 9, 0, tzinfo=timezone.utc
    )

    resident = Resident(
        resident_session_id="correlation_persistence_test",
        display_name="Persistence Test Resident",
        is_demo=True,
    )
    db_session.add(resident)
    db_session.flush()

    report = ResidentReport(
        resident_id=resident.id,
        zone="A",
        issue_type="slow_connection",
        description="Testing assessment persistence",
        occurred_at=incident_at.isoformat(),
        idempotency_key="correlation-persistence-test-key",
    )
    db_session.add(report)
    db_session.flush()

    saved_record = save_correlation_assessment(
        db_session,
        report,
    )

    stored_record = (
        db_session.query(CorrelationRecord)
        .filter(CorrelationRecord.id == saved_record.id)
        .first()
    )

    assert stored_record is not None
    assert stored_record.report_id == report.id
    assert stored_record.outcome == "BLIND_SPOT"
    assert stored_record.assessment_type == "initial"
    assert stored_record.rationale

def test_reassessment_creates_new_history_record(db_session):
    from backend.models.resident import Resident
    from backend.models.resident_report import ResidentReport
    from backend.models.correlation_record import CorrelationRecord
    from backend.services.report_correlation import (
        save_correlation_assessment,
    )

    incident_at = datetime(
        2026, 11, 23, 9, 0, tzinfo=timezone.utc
    )

    resident = Resident(
        resident_session_id="reassessment_test_resident",
        display_name="Reassessment Test Resident",
        is_demo=True,
    )
    db_session.add(resident)
    db_session.flush()

    report = ResidentReport(
        resident_id=resident.id,
        zone="A",
        issue_type="slow_connection",
        description="Testing reassessment history",
        occurred_at=incident_at.isoformat(),
        idempotency_key="reassessment-test-key",
    )
    db_session.add(report)
    db_session.flush()

    initial = save_correlation_assessment(db_session, report)

    reassessment = save_correlation_assessment(
        db_session,
        report,
        assessment_type="reassessment",
    )

    records = (
        db_session.query(CorrelationRecord)
        .filter(CorrelationRecord.report_id == report.id)
        .order_by(CorrelationRecord.id)
        .all()
    )

    assert len(records) == 2
    assert records[0].id == initial.id
    assert records[0].assessment_type == "initial"
    assert records[1].id == reassessment.id
    assert records[1].assessment_type == "reassessment"

def test_invalid_assessment_type_is_rejected(db_session):
    from backend.services.report_correlation import (
        save_correlation_assessment,
    )

    report = SimpleNamespace(
        id=1,
        issue_type="slow_connection",
        occurred_at=datetime(
            2026, 11, 23, 9, 0, tzinfo=timezone.utc
        ).isoformat(),
        zone="A",
    )

    try:
        save_correlation_assessment(
            db_session,
            report,
            assessment_type="invalid",
        )
        assert False, "Expected ValueError was not raised."
    except ValueError as exc:
        assert "assessment_type" in str(exc)


def test_earlier_anomaly_is_detected_when_latest_reading_is_normal(db_session):
    incident_at = datetime(
        2026, 11, 23, 9, 0, tzinfo=timezone.utc
    )

    node = create_correlation_node(db_session)
    create_correlation_baseline(db_session, node, incident_at)

    # An anomalous reading occurs earlier in the incident window.
    create_incident_record(
        db_session,
        node,
        incident_at - timedelta(minutes=10),
        latency=100.0,
    )

    # A later reading returns to normal.
    create_incident_record(
        db_session,
        node,
        incident_at - timedelta(minutes=1),
        latency=10.0,
    )

    report = make_report("slow_connection", incident_at, zone="A")

    result = assess_report(db_session, report)

    assert result["outcome"] == "CORROBORATED"

    rationale = json.loads(result["rationale"])
    assert "latency_ms" in rationale["anomalous_metrics"]
