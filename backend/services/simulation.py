"""Live network telemetry simulation service."""

import logging
import random
import threading
from datetime import datetime, timezone
from typing import Callable

from sqlalchemy.orm import Session

from backend.config import (
    NODE_BASELINE_PARAMS,
    NODE_DOWNTIME_TARGETS,
    SIMULATION_INTERVAL_SECONDS,
)
from backend.database import SessionLocal
from backend.services.anomaly_detection import evaluate_telemetry_record
from backend.services.alert_manager import process_alert
from backend.models.network_node import NetworkNode
from backend.models.telemetry_record import TelemetryRecord


logger = logging.getLogger(__name__)

VALID_SCENARIOS = {
    "normal",
    "high_latency_packet_loss",
    "node_downtime",
}


class NetworkSimulation:
    """Generates live telemetry in a managed background thread."""

    def __init__(
        self,
        interval_seconds: int = SIMULATION_INTERVAL_SECONDS,
        session_factory: Callable[[], Session] = SessionLocal,
    ):
        if interval_seconds <= 0:
            raise ValueError("Simulation interval must be positive.")

        self.interval_seconds = interval_seconds
        self.session_factory = session_factory

        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()
        self._scenario = "normal"
        self._rng = random.Random()

    @property
    def scenario(self) -> str:
        """Return the currently selected scenario."""
        with self._lock:
            return self._scenario

    @property
    def is_running(self) -> bool:
        """Return True while the background simulation thread is alive."""
        return self._thread is not None and self._thread.is_alive()

    def set_scenario(self, scenario: str) -> None:
        """Change the scenario used by future simulation cycles."""
        if scenario not in VALID_SCENARIOS:
            raise ValueError(f"Unsupported scenario: {scenario}")

        with self._lock:
            self._scenario = scenario

        logger.info("Simulation scenario changed to %s", scenario)

    def _generate_metrics(self, node_name: str, scenario: str) -> dict:
        """Generate one node's metrics using its configured baseline."""

        baseline = NODE_BASELINE_PARAMS.get(node_name)

        if baseline is None:
            raise ValueError(f"No baseline configuration for {node_name}")

        latency_mean, latency_std = baseline["latency_ms"]
        loss_mean, loss_std = baseline["packet_loss_pct"]
        throughput_mean, throughput_std = baseline["throughput_mbps"]

        latency = max(0.0, self._rng.gauss(latency_mean, latency_std))
        packet_loss = max(0.0, self._rng.gauss(loss_mean, loss_std))
        throughput = max(
            0.0,
            self._rng.gauss(throughput_mean, throughput_std),
        )

        if scenario == "high_latency_packet_loss":
            latency *= 3
            packet_loss = max(packet_loss * 5, 12.0)
            throughput *= 0.5

        return {
            "latency_ms": round(latency, 2),
            "packet_loss_pct": round(min(packet_loss, 100.0), 2),
            "throughput_mbps": round(throughput, 2),
        }

    def run_once(self) -> int:
        """Generate and save one telemetry record per network node."""

        db = self.session_factory()

        try:
            nodes = (
                db.query(NetworkNode)
                .order_by(NetworkNode.id)
                .all()
            )

            if not nodes:
                logger.warning("No network nodes found; skipping simulation.")
                return 0

            scenario = self.scenario
            recorded_at = datetime.now(timezone.utc).isoformat()

            records = []

            for node in nodes:
                is_down = (
                    scenario == "node_downtime"
                    and node.name in NODE_DOWNTIME_TARGETS
                )

                if is_down:
                    metrics = {
                        "latency_ms": None,
                        "packet_loss_pct": None,
                        "throughput_mbps": None,
                    }
                    is_up = False
                else:
                    metrics = self._generate_metrics(node.name, scenario)
                    is_up = True

                record = TelemetryRecord(
                    node_id=node.id,
                    recorded_at=recorded_at,
                    latency_ms=metrics["latency_ms"],
                    packet_loss_pct=metrics["packet_loss_pct"],
                    throughput_mbps=metrics["throughput_mbps"],
                    is_up=is_up,
                    scenario=f"live_{scenario}",
                )

                records.append(record)

            
            db.add_all(records)

            # Evaluate each newly generated live telemetry record.
                        # Evaluate telemetry and manage persistent alerts.
            for record in records:
                evaluation = evaluate_telemetry_record(db, record)

                for metric_name, metric_result in evaluation["metrics"].items():
                    alert = process_alert(
                        db=db,
                        node_id=record.node_id,
                        metric=metric_name,
                        metric_result=metric_result,
                    )

                    if alert and alert.status == "active":
                        logger.warning(
                            "Network anomaly detected: node=%s metric=%s current_value=%s threshold=%s",
                            record.node_id,
                            metric_name,
                            metric_result["current_value"],
                            metric_result["threshold"],
                        )

            db.commit()

            logger.info(
                "Generated %d live telemetry records using scenario %s",
                len(records),
                scenario,
            )

            return len(records)

        except Exception:
            db.rollback()
            logger.exception("Live telemetry generation failed.")
            raise

        finally:
            db.close()

    def _run_loop(self) -> None:
        """Run simulation cycles until shutdown is requested."""

        while not self._stop_event.is_set():
            try:
                self.run_once()
            except Exception:
                logger.exception("Simulation cycle failed.")

            self._stop_event.wait(self.interval_seconds)

    def start(self) -> None:
        """Start the background simulation if it is not already running."""

        if self._thread is not None and self._thread.is_alive():
            logger.info("Simulation is already running.")
            return

        self._stop_event.clear()

        self._thread = threading.Thread(
            target=self._run_loop,
            name="jiraninet-simulation",
            daemon=True,
        )

        self._thread.start()
        logger.info("Live network simulation started.")

    def stop(self) -> None:
        """Request shutdown and wait for the simulation thread to finish."""

        self._stop_event.set()

        if self._thread is not None:
            self._thread.join(timeout=5)

            if self._thread.is_alive():
                logger.warning("Simulation thread did not stop within 5 seconds.")
            else:
                logger.info("Live network simulation stopped.")
