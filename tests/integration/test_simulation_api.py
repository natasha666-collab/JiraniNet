"""Integration tests for the admin network simulation control API."""

import pytest

from backend.services.simulation import VALID_SCENARIOS, NetworkSimulation


@pytest.fixture
def simulation(test_client):
    """A test-only simulation instance that never touches the database."""
    sim = NetworkSimulation(interval_seconds=3600)
    sim.run_once = lambda: 0  # keep the worker thread idle
    test_client.app.state.simulation = sim
    yield sim
    sim.stop()


# ── Access control ────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "method, path, body",
    [
        ("get", "/api/simulation/status", None),
        ("post", "/api/simulation/scenario", {"scenario": "normal"}),
        ("post", "/api/simulation/start", None),
        ("post", "/api/simulation/stop", None),
    ],
)
def test_resident_is_forbidden(test_client, simulation, resident_headers, method, path, body):
    response = test_client.request(method.upper(), path, headers=resident_headers, json=body)

    assert response.status_code == 403
    assert simulation.scenario == "normal"
    assert simulation.is_running is False


@pytest.mark.parametrize(
    "method, path",
    [
        ("get", "/api/simulation/status"),
        ("post", "/api/simulation/start"),
    ],
)
def test_missing_token_is_unauthorized(test_client, simulation, method, path):
    response = getattr(test_client, method)(path)

    assert response.status_code == 401
    assert simulation.is_running is False


# ── Status ────────────────────────────────────────────────────────────────────
def test_admin_can_read_status(test_client, simulation, admin_headers):
    response = test_client.get("/api/simulation/status", headers=admin_headers)

    assert response.status_code == 200
    data = response.json()
    assert data["running"] is False
    assert data["scenario"] == "normal"
    assert data["interval_seconds"] == 3600
    assert {item["name"] for item in data["available_scenarios"]} == VALID_SCENARIOS


# ── Scenario selection ────────────────────────────────────────────────────────
def test_admin_can_change_scenario_and_repeat_is_safe(test_client, simulation, admin_headers):
    first = test_client.post(
        "/api/simulation/scenario",
        headers=admin_headers,
        json={"scenario": "high_latency_packet_loss"},
    )
    repeat = test_client.post(
        "/api/simulation/scenario",
        headers=admin_headers,
        json={"scenario": "high_latency_packet_loss"},
    )

    assert first.status_code == 200
    assert first.json()["changed"] is True
    assert repeat.status_code == 200
    assert repeat.json()["changed"] is False
    assert simulation.scenario == "high_latency_packet_loss"


def test_admin_can_return_to_normal(test_client, simulation, admin_headers):
    simulation.set_scenario("node_downtime")

    response = test_client.post(
        "/api/simulation/scenario",
        headers=admin_headers,
        json={"scenario": "normal"},
    )

    assert response.status_code == 200
    assert response.json()["scenario"] == "normal"
    assert simulation.scenario == "normal"


@pytest.mark.parametrize("body", [{"scenario": "meteor_strike"}, {"scenario": ""}, {}])
def test_invalid_scenario_is_rejected(test_client, simulation, admin_headers, body):
    response = test_client.post(
        "/api/simulation/scenario",
        headers=admin_headers,
        json=body,
    )

    assert response.status_code == 422
    assert simulation.scenario == "normal"


# ── Start / stop ──────────────────────────────────────────────────────────────
def test_start_and_stop_are_idempotent_and_use_one_thread(test_client, simulation, admin_headers):
    started = test_client.post("/api/simulation/start", headers=admin_headers)
    worker = simulation._thread
    started_again = test_client.post("/api/simulation/start", headers=admin_headers)

    assert started.status_code == 200
    assert started.json()["running"] is True
    assert started.json()["changed"] is True
    assert started_again.json()["changed"] is False
    assert simulation._thread is worker  # no second worker thread

    stopped = test_client.post("/api/simulation/stop", headers=admin_headers)
    stopped_again = test_client.post("/api/simulation/stop", headers=admin_headers)

    assert stopped.status_code == 200
    assert stopped.json()["running"] is False
    assert stopped.json()["changed"] is True
    assert stopped_again.json()["changed"] is False
    assert simulation.is_running is False
