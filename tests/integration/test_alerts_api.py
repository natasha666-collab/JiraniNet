"""Integration tests for the JiraniNet Alert API."""

from backend.models.alert import Alert
from backend.models.network_node import NetworkNode


def create_test_alert(db_session, status="active", metric="latency_ms"):
    """Create a network node and an associated alert."""

    node = NetworkNode(
        name="Node A1",
        zone="Zone A",
    )
    db_session.add(node)
    db_session.flush()

    alert = Alert(
        node_id=node.id,
        metric=metric,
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


def test_admin_can_retrieve_alerts(
    test_client,
    db_session,
    admin_headers,
):
    alert = create_test_alert(db_session)

    response = test_client.get(
        "/api/alerts",
        headers=admin_headers,
    )

    assert response.status_code == 200

    data = response.json()
    assert data["count"] == 1
    assert data["alerts"][0]["id"] == alert.id
    assert data["alerts"][0]["metric"] == "latency_ms"


def test_resident_cannot_retrieve_alerts(
    test_client,
    resident_headers,
):
    response = test_client.get(
        "/api/alerts",
        headers=resident_headers,
    )

    assert response.status_code == 403


def test_missing_token_cannot_retrieve_alerts(test_client):
    response = test_client.get("/api/alerts")

    assert response.status_code == 401


def test_alerts_can_be_filtered_by_status(
    test_client,
    db_session,
    admin_headers,
):
    create_test_alert(db_session, status="active")
    create_test_alert(db_session, status="resolved")

    response = test_client.get(
        "/api/alerts?status=active",
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert response.json()["count"] == 1
    assert response.json()["alerts"][0]["status"] == "active"


def test_admin_can_retrieve_single_alert(
    test_client,
    db_session,
    admin_headers,
):
    alert = create_test_alert(db_session)

    response = test_client.get(
        f"/api/alerts/{alert.id}",
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert response.json()["id"] == alert.id


def test_nonexistent_alert_returns_404(
    test_client,
    admin_headers,
):
    response = test_client.get(
        "/api/alerts/99999",
        headers=admin_headers,
    )

    assert response.status_code == 404
