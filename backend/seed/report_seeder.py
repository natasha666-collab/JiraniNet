"""Seed demonstration resident reports and correlation assessments."""

from sqlalchemy.orm import Session

from backend.models.resident import Resident
from backend.models.resident_report import ResidentReport
from backend.models.network_node import NetworkNode
from backend.models.telemetry_record import TelemetryRecord
from backend.services.report_correlation import save_correlation_assessment


DEMO_REPORTS = [
    {
        "resident_session_id": "demo_resident_001",
        "zone": "Zone A",
        "issue_type": "slow_connection",
        "description": "Experiencing unusually slow internet speeds.",
        "idempotency_key": "a1000000-0000-4000-8000-000000000001",
    },
    {
        "resident_session_id": "demo_resident_002",
        "zone": "Zone B",
        "issue_type": "intermittent_connection",
        "description": "Connection keeps dropping intermittently.",
        "idempotency_key": "a1000000-0000-4000-8000-000000000002",
    },
    {
        "resident_session_id": "demo_resident_003",
        "zone": "Zone C",
        "issue_type": "no_signal",
        "description": "Unable to connect to the community network.",
        "idempotency_key": "a1000000-0000-4000-8000-000000000003",
    },
    {
        "resident_session_id": "demo_resident_004",
        "zone": "Zone D",
        "issue_type": "slow_connection",
        "description": "Internet performance has been poor.",
        "idempotency_key": "a1000000-0000-4000-8000-000000000004",
    },
    {
        "resident_session_id": "demo_resident_005",
        "zone": "Zone E",
        "issue_type": "other",
        "description": "Reporting an unusual network connectivity problem.",
        "idempotency_key": "a1000000-0000-4000-8000-000000000005",
    },
]


def seed_demo_reports(db: Session) -> list[ResidentReport]:
    """Create demonstration reports once and assess them against telemetry."""

    seeded_reports = []

    for data in DEMO_REPORTS:
        existing = (
            db.query(ResidentReport)
            .filter(
                ResidentReport.idempotency_key
                == data["idempotency_key"]
            )
            .first()
        )

        if existing is not None:
            seeded_reports.append(existing)
            continue

        resident = (
            db.query(Resident)
            .filter(
                Resident.resident_session_id
                == data["resident_session_id"]
            )
            .first()
        )

        if resident is None:
            raise RuntimeError(
                f"Demo resident not found: {data['resident_session_id']}"
            )

        node = (
            db.query(NetworkNode)
            .filter(NetworkNode.zone == data["zone"])
            .first()
        )

        if node is None:
            raise RuntimeError(
                f"No network node found for {data['zone']}."
            )

        latest_telemetry = (
            db.query(TelemetryRecord)
            .filter(TelemetryRecord.node_id == node.id)
            .order_by(TelemetryRecord.recorded_at.desc())
            .first()
        )

        if latest_telemetry is None:
            raise RuntimeError(
                f"No telemetry available for {data['zone']}."
            )

        report = ResidentReport(
            resident_id=resident.id,
            zone=data["zone"],
            issue_type=data["issue_type"],
            description=data["description"],
            occurred_at=latest_telemetry.recorded_at,
            idempotency_key=data["idempotency_key"],
        )

        db.add(report)
        db.flush()

        save_correlation_assessment(
            db=db,
            report=report,
            assessment_type="initial",
        )

        seeded_reports.append(report)

    return seeded_reports