"""Tests for live network telemetry simulation."""

import pytest

from backend.models.network_node import NetworkNode
from backend.models.telemetry_record import TelemetryRecord
from backend.services.simulation import NetworkSimulation


@pytest.fixture
def simulation_db():
    """Create an isolated in-memory database for simulation tests."""

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from backend.database import Base

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )

    Base.metadata.create_all(bind=engine)

    TestSession = sessionmaker(bind=engine)

    db = TestSession()

    for name, zone in [
        ("Node A1", "Zone A"),
        ("Node A2", "Zone A"),
        ("Node A3", "Zone A"),
        ("Node B1", "Zone B"),
        ("Node B2", "Zone B"),
        ("Node B3", "Zone B"),
        ("Node C1", "Zone C"),
        ("Node C2", "Zone C"),
        ("Node C3", "Zone C"),
        ("Node D1", "Zone D"),
        ("Node D2", "Zone D"),
        ("Node E1", "Zone E"),
        ("Node E2", "Zone E"),
    ]:
        db.add(NetworkNode(name=name, zone=zone))

    db.commit()

    yield db, TestSession

    db.close()
    engine.dispose()


def test_normal_scenario_generates_13_records(simulation_db):
    db, TestSession = simulation_db

    simulation = NetworkSimulation(
        session_factory=TestSession,
    )

    count = simulation.run_once()

    assert count == 13

    records = db.query(TelemetryRecord).all()

    assert len(records) == 13
    assert all(record.is_up for record in records)
    assert all(record.scenario == "live_normal" for record in records)


def test_high_latency_scenario_generates_degraded_records(simulation_db):
    db, TestSession = simulation_db

    simulation = NetworkSimulation(
        session_factory=TestSession,
    )

    simulation.set_scenario("high_latency_packet_loss")

    count = simulation.run_once()

    assert count == 13

    records = db.query(TelemetryRecord).all()

    assert all(record.is_up for record in records)
    assert all(
        record.scenario == "live_high_latency_packet_loss"
        for record in records
    )

    assert all(record.packet_loss_pct >= 12.0 for record in records)


def test_node_downtime_marks_configured_nodes_down(simulation_db):
    db, TestSession = simulation_db

    simulation = NetworkSimulation(
        session_factory=TestSession,
    )

    simulation.set_scenario("node_downtime")

    count = simulation.run_once()

    assert count == 13

    records = db.query(TelemetryRecord).all()

    down_records = [
        record for record in records
        if not record.is_up
    ]

    assert len(down_records) == 2

    down_nodes = {
        db.query(NetworkNode).filter_by(id=record.node_id).first().name
        for record in down_records
    }

    assert down_nodes == {"Node B2", "Node D1"}

    assert all(
        record.latency_ms is None
        and record.packet_loss_pct is None
        and record.throughput_mbps is None
        for record in down_records
    )


def test_invalid_scenario_is_rejected():
    simulation = NetworkSimulation()

    with pytest.raises(ValueError):
        simulation.set_scenario("invalid_scenario")


def test_simulation_interval_must_be_positive():
    with pytest.raises(ValueError):
        NetworkSimulation(interval_seconds=0)


def test_repeated_cycles_append_records_without_overwriting(simulation_db):
    db, TestSession = simulation_db

    simulation = NetworkSimulation(
        session_factory=TestSession,
    )

    simulation.run_once()
    simulation.run_once()

    assert db.query(TelemetryRecord).count() == 26


def test_simulation_does_not_modify_historical_records(simulation_db):
    db, TestSession = simulation_db

    historical = TelemetryRecord(
        node_id=1,
        recorded_at="2026-11-18T10:00:00+00:00",
        latency_ms=30.0,
        packet_loss_pct=1.0,
        throughput_mbps=90.0,
        is_up=True,
        scenario="historical_seed",
    )

    db.add(historical)
    db.commit()

    simulation = NetworkSimulation(
        session_factory=TestSession,
    )

    simulation.run_once()

    historical_records = (
        db.query(TelemetryRecord)
        .filter_by(scenario="historical_seed")
        .all()
    )

    assert len(historical_records) == 1
    assert historical_records[0].latency_ms == 30.0


def test_simulation_evaluates_every_generated_record(
    simulation_db,
    monkeypatch,
):
    """Every generated live record should be passed to anomaly detection."""

    evaluated_scenarios = []

    def mock_evaluate_telemetry_record(db, record):
        evaluated_scenarios.append(record.scenario)
        return {"metrics": {}}

    monkeypatch.setattr(
        "backend.services.simulation.evaluate_telemetry_record",
        mock_evaluate_telemetry_record,
    )

    db, TestSession = simulation_db

    simulation = NetworkSimulation(
        session_factory=TestSession,
    )

    count = simulation.run_once()

    assert count == 13
    assert len(evaluated_scenarios) == 13
    assert all(
        scenario == "live_normal"
        for scenario in evaluated_scenarios
    )
