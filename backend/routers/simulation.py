"""Admin API for controlling the live network simulation.

Uses the application's single NetworkSimulation instance (app.state.simulation,
set in backend/main.py). It never creates a second simulation or worker thread:
start() is a no-op when the thread is already alive.

Scenario state is held in memory by NetworkSimulation and resets to "normal"
when the server restarts.
"""

import logging
import threading
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from backend.auth.dependencies import require_admin
from backend.config import NODE_DOWNTIME_TARGETS
from backend.services.simulation import VALID_SCENARIOS, NetworkSimulation

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/simulation",
    tags=["simulation"],
    dependencies=[Depends(require_admin)],
)

# Serialises start/stop requests so concurrent clicks cannot race.
_control_lock = threading.Lock()

SCENARIO_DESCRIPTIONS = {
    "normal": "Metrics follow each node's normal baseline.",
    "high_latency_packet_loss": (
        "All nodes: latency x3, packet loss at least 12%, throughput halved."
    ),
    "node_downtime": "Configured downtime nodes report as DOWN with no metrics.",
}


class ScenarioRequest(BaseModel):
    scenario: str = Field(min_length=1, max_length=64)


def get_simulation(request: Request) -> NetworkSimulation:
    """Return the application's shared simulation instance."""
    simulation = getattr(request.app.state, "simulation", None)

    if simulation is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Network simulation is not available.",
        )

    return simulation


def serialize_state(simulation: NetworkSimulation) -> dict[str, Any]:
    return {
        "running": simulation.is_running,
        "scenario": simulation.scenario,
        "interval_seconds": simulation.interval_seconds,
        "available_scenarios": [
            {"name": name, "description": SCENARIO_DESCRIPTIONS.get(name, "")}
            for name in sorted(VALID_SCENARIOS)
        ],
        "downtime_targets": sorted(NODE_DOWNTIME_TARGETS),
    }


@router.get("/status")
def get_simulation_status(
    simulation: NetworkSimulation = Depends(get_simulation),
):
    """Current simulation state."""
    return serialize_state(simulation)


@router.post("/scenario")
def set_simulation_scenario(
    payload: ScenarioRequest,
    simulation: NetworkSimulation = Depends(get_simulation),
):
    """Select the scenario used from the next simulation cycle."""
    requested = payload.scenario.strip()

    if requested not in VALID_SCENARIOS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Unsupported scenario. Choose one of: "
                f"{', '.join(sorted(VALID_SCENARIOS))}."
            ),
        )

    changed = simulation.scenario != requested

    if changed:
        simulation.set_scenario(requested)

    return {**serialize_state(simulation), "changed": changed}


@router.post("/start")
def start_simulation(
    simulation: NetworkSimulation = Depends(get_simulation),
):
    """Start the background simulation if it is not already running."""
    with _control_lock:
        changed = not simulation.is_running

        if changed:
            simulation.start()

    return {**serialize_state(simulation), "changed": changed}


@router.post("/stop")
def stop_simulation(
    simulation: NetworkSimulation = Depends(get_simulation),
):
    """Stop the background simulation. Existing data is kept."""
    with _control_lock:
        changed = simulation.is_running

        if changed:
            simulation.stop()

    if simulation.is_running:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The simulation did not stop in time. Try again shortly.",
        )

    return {**serialize_state(simulation), "changed": changed}
