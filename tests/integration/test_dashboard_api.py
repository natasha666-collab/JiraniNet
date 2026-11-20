"""Integration tests for the NetworkWatch Dashboard API."""

from backend.models.alert import Alert
from backend.models.network_node import NetworkNode
from backend.models.telemetry_record import TelemetryRecord


def create_test_node(db_session, name, is_active=True):
    """Create a test network node."""

    node = NetworkNode(
        name=name,
        zone="Zone A",
        is_active=is_active,
    )

    db_session.add(node)
    db_session.flush()

    return node


def create_test_alert(db_session, node_id, status):
    """Create a test alert associated with a network node."""

    alert = Alert(
        node_id=node_id,
        metric="latency_ms",
        current_value=100.0,
        threshold=50.0,
        reason="Latency exceeds threshold",
        status=status,
        first_detected_at="2026-11-20T08:00:00+00:00",
        last_detected_at="2026-11-20T08:05:00+00:00",
    )

    db_session.add(alert)
    db_session.flush()

    return alert


def test_admin_can_retrieve_dashboard_overview(
    test_client,
    db_session,
    admin_headers,
):
    active_node = create_test_node(db_session, "Node A1")
    create_test_node(
        db_session,
        "Node A2",
        is_active=False,
    )

    create_test_alert(db_session, active_node.id, "active")
    create_test_alert(db_session, active_node.id, "resolved")

    response = test_client.get(
        "/api/dashboard/overview",
        headers=admin_headers,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total_nodes"] == 2
    assert data["active_nodes"] == 1
    assert data["inactive_nodes"] == 1
    assert data["active_alerts"] == 1
    assert data["resolved_alerts"] == 1


def test_resident_cannot_retrieve_dashboard_overview(
    test_client,
    resident_headers,
):
    response = test_client.get(
        "/api/dashboard/overview",
        headers=resident_headers,
    )

    assert response.status_code == 403


def test_missing_token_cannot_retrieve_dashboard_overview(
    test_client,
):
    response = test_client.get("/api/dashboard/overview")

    assert response.status_code == 401


def test_dashboard_overview_returns_zero_counts_when_empty(
    test_client,
    admin_headers,
):
    response = test_client.get(
        "/api/dashboard/overview",
        headers=admin_headers,
    )

    assert response.status_code == 200

    assert response.json() == {
        "total_nodes": 0,
        "active_nodes": 0,
        "inactive_nodes": 0,
        "active_alerts": 0,
        "resolved_alerts": 0,
    }


def create_test_telemetry(
    db_session,
    node_id,
    recorded_at,
    latency,
    throughput,
    packet_loss,
    is_up=True,
):
    """Create a test telemetry measurement."""

    record = TelemetryRecord(
        node_id=node_id,
        recorded_at=recorded_at,
        latency_ms=latency,
        throughput_mbps=throughput,
        packet_loss_pct=packet_loss,
        is_up=is_up,
        scenario="live_normal" if is_up else "live_node_downtime",
    )

    db_session.add(record)
    db_session.flush()

    return record


def test_dashboard_performance_returns_latest_snapshot(
    test_client,
    db_session,
    admin_headers,
):
    node1 = create_test_node(db_session, "Node A1")
    node2 = create_test_node(db_session, "Node A2")
    node3 = create_test_node(db_session, "Node A3")

    create_test_telemetry(
        db_session, node1.id, "2026-11-20T08:00:00+00:00",
        100.0, 50.0, 2.0,
    )

    create_test_telemetry(
        db_session, node1.id, "2026-11-20T08:05:00+00:00",
        20.0, 100.0, 1.0,
    )

    create_test_telemetry(
        db_session, node2.id, "2026-11-20T08:05:00+00:00",
        40.0, 200.0, 3.0,
    )

    create_test_telemetry(
        db_session, node3.id, "2026-11-20T08:05:00+00:00",
        None, None, None, is_up=False,
    )

    response = test_client.get(
        "/api/dashboard/performance",
        headers=admin_headers,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total_measurements"] == 3
    assert data["online_measurements"] == 2
    assert data["offline_measurements"] == 1
    assert data["average_latency_ms"] == 30.0
    assert data["average_throughput_mbps"] == 150.0
    assert data["average_packet_loss_pct"] == 2.0
    assert data["recorded_at"] == "2026-11-20T08:05:00+00:00"


def test_dashboard_performance_handles_empty_telemetry(
    test_client,
    admin_headers,
):
    response = test_client.get(
        "/api/dashboard/performance",
        headers=admin_headers,
    )

    assert response.status_code == 200

    assert response.json() == {
        "recorded_at": None,
        "total_measurements": 0,
        "online_measurements": 0,
        "offline_measurements": 0,
        "average_latency_ms": None,
        "average_throughput_mbps": None,
        "average_packet_loss_pct": None,
    }


def test_resident_cannot_retrieve_dashboard_performance(
    test_client,
    resident_headers,
):
    response = test_client.get(
        "/api/dashboard/performance",
        headers=resident_headers,
    )

    assert response.status_code == 403


def test_missing_token_cannot_retrieve_dashboard_performance(
    test_client,
):
    response = test_client.get("/api/dashboard/performance")

    assert response.status_code == 401



def test_dashboard_nodes_returns_latest_telemetry(
    test_client,
    db_session,
    admin_headers,
):
    node1 = create_test_node(db_session, "Node A1")
    node2 = create_test_node(db_session, "Node A2")

    # Older measurement for Node A1
    create_test_telemetry(
        db_session,
        node1.id,
        "2026-11-20T08:00:00+00:00",
        100.0,
        50.0,
        5.0,
    )

    # Latest measurement for Node A1
    create_test_telemetry(
        db_session,
        node1.id,
        "2026-11-20T08:05:00+00:00",
        25.0,
        150.0,
        1.0,
    )

    # Latest measurement for Node A2: offline
    create_test_telemetry(
        db_session,
        node2.id,
        "2026-11-20T08:05:00+00:00",
        None,
        None,
        None,
        is_up=False,
    )

    response = test_client.get(
        "/api/dashboard/nodes",
        headers=admin_headers,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["count"] == 2

    node_a1 = data["nodes"][0]
    assert node_a1["name"] == "Node A1"
    assert node_a1["is_up"] is True
    assert node_a1["latency_ms"] == 25.0
    assert node_a1["throughput_mbps"] == 150.0
    assert node_a1["packet_loss_pct"] == 1.0

    node_a2 = data["nodes"][1]
    assert node_a2["name"] == "Node A2"
    assert node_a2["is_up"] is False
    assert node_a2["latency_ms"] is None


def test_dashboard_nodes_includes_nodes_without_telemetry(
    test_client,
    db_session,
    admin_headers,
):
    create_test_node(db_session, "Node A1")

    response = test_client.get(
        "/api/dashboard/nodes",
        headers=admin_headers,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["count"] == 1

    node = data["nodes"][0]

    assert node["name"] == "Node A1"
    assert node["is_up"] is None
    assert node["latency_ms"] is None
    assert node["last_recorded_at"] is None


def test_resident_cannot_retrieve_dashboard_nodes(
    test_client,
    resident_headers,
):
    response = test_client.get("/api/dashboard/nodes", headers=resident_headers)

    assert response.status_code == 403


def test_missing_token_cannot_retrieve_dashboard_nodes(test_client):
    response = test_client.get("/api/dashboard/nodes")

    assert response.status_code == 401


def test_dashboard_nodes_returns_empty_list_when_no_nodes(
    test_client,
    admin_headers,
):
    response = test_client.get(
        "/api/dashboard/nodes",
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert response.json() == {
        "count": 0,
        "nodes": [],
    }
