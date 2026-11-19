import pytest

from backend.services.anomaly_detection import (
    evaluate_metric,
    evaluate_telemetry_record,
    ANOMALY,
    NORMAL,
    INSUFFICIENT_DATA,
)


def test_high_latency_is_anomaly():
    result = evaluate_metric(
        metric="latency_ms",
        current_value=45.0,
        baseline_mean=30.0,
        baseline_std=5.0,
        sample_count=10,
    )

    assert result["status"] == ANOMALY
    assert result["threshold"] == 40.0


def test_normal_latency_is_normal():
    result = evaluate_metric(
        metric="latency_ms",
        current_value=35.0,
        baseline_mean=30.0,
        baseline_std=5.0,
        sample_count=10,
    )

    assert result["status"] == NORMAL


def test_high_packet_loss_is_anomaly():
    result = evaluate_metric(
        metric="packet_loss_pct",
        current_value=12.0,
        baseline_mean=1.0,
        baseline_std=0.5,
        sample_count=10,
    )

    assert result["status"] == ANOMALY


def test_low_throughput_is_anomaly():
    result = evaluate_metric(
        metric="throughput_mbps",
        current_value=60.0,
        baseline_mean=90.0,
        baseline_std=10.0,
        sample_count=10,
    )

    assert result["status"] == ANOMALY
    assert result["threshold"] == 70.0


def test_node_down_is_anomaly():
    result = evaluate_metric(
        metric="uptime",
        current_value=None,
        baseline_mean=None,
        baseline_std=None,
        sample_count=0,
        is_up=False,
    )

    assert result["status"] == ANOMALY


def test_insufficient_baseline_samples():
    result = evaluate_metric(
        metric="latency_ms",
        current_value=45.0,
        baseline_mean=30.0,
        baseline_std=5.0,
        sample_count=3,
    )

    assert result["status"] == INSUFFICIENT_DATA


def test_missing_measurement_is_insufficient_data():
    result = evaluate_metric(
        metric="latency_ms",
        current_value=None,
        baseline_mean=30.0,
        baseline_std=5.0,
        sample_count=10,
    )

    assert result["status"] == INSUFFICIENT_DATA


def test_unsupported_metric_raises_error():
    with pytest.raises(ValueError):
        evaluate_metric(
            metric="temperature",
            current_value=30.0,
            baseline_mean=25.0,
            baseline_std=2.0,
            sample_count=10,
        )


def test_evaluate_telemetry_record_rejects_historical_record(db_session):
    """Historical seed records must not be evaluated as live incidents."""

    from datetime import datetime, timezone

    from backend.models.network_node import NetworkNode
    from backend.models.telemetry_record import TelemetryRecord

    node = NetworkNode(
        name="Test Node",
        zone="Zone A",
        is_active=True,
    )
    db_session.add(node)
    db_session.flush()

    historical_record = TelemetryRecord(
        node_id=node.id,
        recorded_at=datetime.now(timezone.utc).isoformat(),
        latency_ms=30.0,
        packet_loss_pct=1.0,
        throughput_mbps=90.0,
        is_up=True,
        scenario="historical_seed",
    )

    with pytest.raises(ValueError, match="Only live telemetry"):
        evaluate_telemetry_record(db_session, historical_record)


from datetime import datetime, timedelta, timezone

from backend.models.network_node import NetworkNode
from backend.models.telemetry_record import TelemetryRecord


def test_evaluate_live_record_detects_high_latency(db_session):
    """A live record with unusually high latency should be flagged."""

    node = NetworkNode(
        name="Test Node",
        zone="Zone A",
        is_active=True,
    )
    db_session.add(node)
    db_session.flush()

    incident_time = datetime(2026, 11, 19, 9, 0, tzinfo=timezone.utc)

    # Add five historical readings within the same local-time band.
    for days_ago, latency in [
        (6, 29.0),
        (5, 30.0),
        (4, 31.0),
        (3, 30.0),
        (2, 29.0),
    ]:
        historical_time = incident_time - timedelta(days=days_ago)
        db_session.add(
            TelemetryRecord(
                node_id=node.id,
                recorded_at=historical_time.isoformat(),
                latency_ms=latency,
                packet_loss_pct=1.0,
                throughput_mbps=90.0,
                is_up=True,
                scenario="historical_seed",
            )
        )

    db_session.flush()

    live_record = TelemetryRecord(
        node_id=node.id,
        recorded_at=incident_time.isoformat(),
        latency_ms=100.0,
        packet_loss_pct=1.0,
        throughput_mbps=90.0,
        is_up=True,
        scenario="live_high_latency_packet_loss",
    )

    result = evaluate_telemetry_record(db_session, live_record)

    assert result["node_id"] == node.id
    assert result["metrics"]["latency_ms"]["status"] == ANOMALY
    assert result["metrics"]["packet_loss_pct"]["status"] == NORMAL
    assert result["metrics"]["throughput_mbps"]["status"] == NORMAL
    assert result["metrics"]["uptime"]["status"] == NORMAL


def test_evaluate_live_record_detects_node_downtime(db_session):
    """A live record showing a down node should flag uptime as anomalous."""

    node = NetworkNode(
        name="Test Downtime Node",
        zone="Zone B",
        is_active=True,
    )
    db_session.add(node)
    db_session.flush()

    live_record = TelemetryRecord(
        node_id=node.id,
        recorded_at=datetime(2026, 11, 19, 9, 0, tzinfo=timezone.utc).isoformat(),
        latency_ms=None,
        packet_loss_pct=None,
        throughput_mbps=None,
        is_up=False,
        scenario="live_node_downtime",
    )

    result = evaluate_telemetry_record(db_session, live_record)

    assert result["metrics"]["uptime"]["status"] == ANOMALY
    assert result["metrics"]["latency_ms"]["status"] == INSUFFICIENT_DATA
    assert result["metrics"]["packet_loss_pct"]["status"] == INSUFFICIENT_DATA
    assert result["metrics"]["throughput_mbps"]["status"] == INSUFFICIENT_DATA
