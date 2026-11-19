"""Tests for database-backed historical baseline calculation."""

from datetime import datetime, timezone

from backend.models.network_node import NetworkNode
from backend.models.telemetry_record import TelemetryRecord
from backend.services.anomaly_detection import (
    calculate_baseline,
    NORMAL,
    INSUFFICIENT_DATA,
)


def create_test_node(db_session):
    """Create a network node for baseline testing."""
    node = NetworkNode(
        name="Test Node",
        zone="Zone A",
        is_active=True,
    )
    db_session.add(node)
    db_session.flush()
    return node


def test_calculate_baseline_with_enough_historical_data(db_session):
    """Calculate the mean and standard deviation from valid records."""

    node = create_test_node(db_session)

    # Five readings at 11:50 AM Nairobi time on previous days.
    values = [10.0, 12.0, 14.0, 16.0, 18.0]

    for day, value in zip(range(13, 18), values):
        recorded_at = datetime(
            2026, 11, day, 8, 50, tzinfo=timezone.utc
        )

        db_session.add(
            TelemetryRecord(
                node_id=node.id,
                recorded_at=recorded_at.isoformat(),
                latency_ms=value,
                packet_loss_pct=1.0,
                throughput_mbps=90.0,
                is_up=True,
                scenario="test",
            )
        )

    db_session.flush()

    incident_at = datetime(
        2026, 11, 19, 9, 0, tzinfo=timezone.utc
    )

    result = calculate_baseline(
        db=db_session,
        node_id=node.id,
        metric="latency_ms",
        incident_at=incident_at,
    )

    assert result["status"] == NORMAL
    assert result["sample_count"] == 5
    assert result["mean"] == 14.0
    assert round(result["std"], 4) == 3.1623


def test_calculate_baseline_with_insufficient_data(db_session):
    """Return insufficient data when fewer than five samples exist."""

    node = create_test_node(db_session)

    for day in range(15, 19):
        recorded_at = datetime(
            2026, 11, day, 8, 50, tzinfo=timezone.utc
        )

        db_session.add(
            TelemetryRecord(
                node_id=node.id,
                recorded_at=recorded_at.isoformat(),
                latency_ms=30.0,
                packet_loss_pct=1.0,
                throughput_mbps=90.0,
                is_up=True,
                scenario="test",
            )
        )

    db_session.flush()

    incident_at = datetime(
        2026, 11, 19, 9, 0, tzinfo=timezone.utc
    )

    result = calculate_baseline(
        db=db_session,
        node_id=node.id,
        metric="latency_ms",
        incident_at=incident_at,
    )

    assert result["status"] == INSUFFICIENT_DATA
    assert result["sample_count"] == 4
    assert result["mean"] is None
    assert result["std"] is None


def test_downtime_readings_are_excluded_from_baseline(db_session):
    """Readings collected while a node is down must be ignored."""

    node = create_test_node(db_session)

    values = [10.0, 12.0, 14.0, 16.0, 18.0]

    for day, value in zip(range(13, 18), values):
        db_session.add(
            TelemetryRecord(
                node_id=node.id,
                recorded_at=datetime(
                    2026, 11, day, 8, 50, tzinfo=timezone.utc
                ).isoformat(),
                latency_ms=value,
                is_up=True,
                scenario="test",
            )
        )

    # Add an extreme reading from when the node was down.
    db_session.add(
        TelemetryRecord(
            node_id=node.id,
            recorded_at=datetime(
                2026, 11, 18, 8, 50, tzinfo=timezone.utc
            ).isoformat(),
            latency_ms=1000.0,
            is_up=False,
            scenario="test",
        )
    )

    db_session.flush()

    result = calculate_baseline(
        db=db_session,
        node_id=node.id,
        metric="latency_ms",
        incident_at=datetime(
            2026, 11, 19, 9, 0, tzinfo=timezone.utc
        ),
    )

    assert result["sample_count"] == 5
    assert result["mean"] == 14.0


def test_missing_metric_values_are_excluded_from_baseline(db_session):
    """Null metric measurements must not affect baseline statistics."""

    node = create_test_node(db_session)

    values = [10.0, 12.0, 14.0, 16.0, 18.0]

    for day, value in zip(range(13, 18), values):
        db_session.add(
            TelemetryRecord(
                node_id=node.id,
                recorded_at=datetime(
                    2026, 11, day, 8, 50, tzinfo=timezone.utc
                ).isoformat(),
                latency_ms=value,
                is_up=True,
                scenario="test",
            )
        )

    # Add a record with no latency measurement.
    db_session.add(
        TelemetryRecord(
            node_id=node.id,
            recorded_at=datetime(
                2026, 11, 18, 8, 50, tzinfo=timezone.utc
            ).isoformat(),
            latency_ms=None,
            is_up=True,
            scenario="test",
        )
    )

    db_session.flush()

    result = calculate_baseline(
        db=db_session,
        node_id=node.id,
        metric="latency_ms",
        incident_at=datetime(
            2026, 11, 19, 9, 0, tzinfo=timezone.utc
        ),
    )

    assert result["sample_count"] == 5
    assert result["mean"] == 14.0


def test_readings_outside_same_hour_band_are_excluded(db_session):
    """Readings outside the configured local-time band are ignored."""

    node = create_test_node(db_session)

    values = [10.0, 12.0, 14.0, 16.0, 18.0]

    for day, value in zip(range(13, 18), values):
        db_session.add(
            TelemetryRecord(
                node_id=node.id,
                recorded_at=datetime(
                    2026, 11, day, 8, 50, tzinfo=timezone.utc
                ).isoformat(),
                latency_ms=value,
                is_up=True,
                scenario="test",
            )
        )

    # 06:00 UTC is 09:00 in Nairobi, outside the 11:30–12:30 band.
    db_session.add(
        TelemetryRecord(
            node_id=node.id,
            recorded_at=datetime(
                2026, 11, 18, 6, 0, tzinfo=timezone.utc
            ).isoformat(),
            latency_ms=1000.0,
            is_up=True,
            scenario="test",
        )
    )

    db_session.flush()

    result = calculate_baseline(
        db=db_session,
        node_id=node.id,
        metric="latency_ms",
        incident_at=datetime(
            2026, 11, 19, 9, 0, tzinfo=timezone.utc
        ),
    )

    assert result["sample_count"] == 5
    assert result["mean"] == 14.0
