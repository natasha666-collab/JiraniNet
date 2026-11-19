"""Tests for the network alert lifecycle."""

from backend.models.alert import Alert
from backend.models.network_node import NetworkNode
from backend.services.alert_manager import process_alert


def create_node(db_session):
    node = NetworkNode(name="Node A1", zone="Zone A")
    db_session.add(node)
    db_session.flush()
    return node


def test_creates_alert_for_anomaly(db_session):
    node = create_node(db_session)

    result = process_alert(
        db_session,
        node.id,
        "latency_ms",
        {
            "status": "ANOMALY",
            "current_value": 100.0,
            "threshold": 50.0,
            "reason": "Latency exceeds threshold",
        },
    )

    assert result is not None
    assert result.status == "active"
    assert result.node_id == node.id
    assert result.metric == "latency_ms"
    assert db_session.query(Alert).count() == 1


def test_updates_existing_alert_without_duplicate(db_session):
    node = create_node(db_session)

    first = process_alert(
        db_session,
        node.id,
        "latency_ms",
        {
            "status": "ANOMALY",
            "current_value": 100.0,
            "threshold": 50.0,
            "reason": "High latency",
        },
    )

    updated = process_alert(
        db_session,
        node.id,
        "latency_ms",
        {
            "status": "ANOMALY",
            "current_value": 120.0,
            "threshold": 55.0,
            "reason": "Latency remains high",
        },
    )

    assert updated.id == first.id
    assert updated.current_value == 120.0
    assert updated.threshold == 55.0
    assert db_session.query(Alert).count() == 1


def test_resolves_alert_when_metric_returns_to_normal(db_session):
    node = create_node(db_session)

    alert = process_alert(
        db_session,
        node.id,
        "latency_ms",
        {
            "status": "ANOMALY",
            "current_value": 100.0,
            "threshold": 50.0,
            "reason": "High latency",
        },
    )

    process_alert(
        db_session,
        node.id,
        "latency_ms",
        {
            "status": "NORMAL",
            "current_value": 30.0,
            "threshold": 50.0,
            "reason": "Latency is normal",
        },
    )

    assert alert.status == "resolved"
    assert alert.resolved_at is not None
    assert db_session.query(Alert).count() == 1


def test_insufficient_data_does_not_resolve_alert(db_session):
    node = create_node(db_session)

    alert = process_alert(
        db_session,
        node.id,
        "latency_ms",
        {
            "status": "ANOMALY",
            "current_value": 100.0,
            "threshold": 50.0,
            "reason": "High latency",
        },
    )

    process_alert(
        db_session,
        node.id,
        "latency_ms",
        {
            "status": "INSUFFICIENT_DATA",
            "current_value": None,
            "threshold": None,
            "reason": "Not enough baseline data",
        },
    )

    assert alert.status == "active"
    assert alert.resolved_at is None
    assert db_session.query(Alert).count() == 1
