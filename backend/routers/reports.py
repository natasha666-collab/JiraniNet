"""Resident reports API routes."""

from fastapi import APIRouter
from fastapi import Depends, HTTPException, Response, status
from sqlalchemy import func
from sqlalchemy.orm import Session, aliased

from backend.auth.dependencies import (
    get_current_role,
    require_admin,
    require_resident,
)
from backend.database import get_db
from backend.models.resident_report import ResidentReport
from backend.models.resident import Resident
from backend.models.network_node import NetworkNode
from backend.models.telemetry_record import TelemetryRecord
from backend.models.correlation_record import CorrelationRecord
from backend.schemas.correlation import CorrelationHistoryResponse
from backend.schemas.correlation import CorrelationRecordResponse
from backend.schemas.resident_report import ResidentReportDetail
from backend.services.resident_identity import (
    LIVE_RESIDENT_DISPLAY_NAME,
    find_live_resident,
    get_or_create_live_resident,
)
from backend.services.report_correlation import save_correlation_assessment
from backend.schemas.resident_report import (
    ResidentReportCreate,
    ResidentReportResponse,
)

router = APIRouter(
    prefix="/reports",
    tags=["Resident Reports"],
)

@router.post(
    "",
    response_model=ResidentReportResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_resident_report(
    payload: ResidentReportCreate,
    response: Response,
    db: Session = Depends(get_db),
    role: str = Depends(require_resident),
):
    """Submit a report and immediately assess it against telemetry."""

    # Write path: the resident is created (once) together with the report.
    resident = get_or_create_live_resident(db)

    # Prevent duplicate submissions during offline synchronization.
    existing_report = (
        db.query(ResidentReport)
        .filter(
            ResidentReport.idempotency_key == payload.idempotency_key
        )
        .first()
    )

    if existing_report is not None:
        if existing_report.resident_id != resident.id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This idempotency key is already in use.",
            )

        response.status_code = status.HTTP_200_OK
        return existing_report

    report = ResidentReport(
        resident_id=resident.id,
        zone=payload.zone,
        issue_type=payload.issue_type,
        description=payload.description,
        occurred_at=payload.occurred_at.isoformat(),
        idempotency_key=payload.idempotency_key,
    )

    try:
        db.add(report)
        db.flush()

        save_correlation_assessment(
            db=db,
            report=report,
            assessment_type="initial",
        )

        db.commit()
        db.refresh(report)

    except Exception:
        db.rollback()
        raise

    return report

@router.get(
    "/mine",
    response_model=list[ResidentReportResponse],
)
def get_my_reports(
    db: Session = Depends(get_db),
    role: str = Depends(require_resident),
):
    """Return reports belonging only to the authenticated resident."""

    # Read-only: never creates the resident.
    resident = find_live_resident(db)

    if resident is None:
        return []

    return (
        db.query(ResidentReport)
        .filter(ResidentReport.resident_id == resident.id)
        .order_by(ResidentReport.submitted_at.desc())
        .all()
    )

@router.get(
    "",
    response_model=list[ResidentReportResponse],
)
def get_all_reports(
    db: Session = Depends(get_db),
    role: str = Depends(require_admin),
):
    """Return all resident reports for administrators."""

    return (
        db.query(ResidentReport)
        .order_by(ResidentReport.submitted_at.desc())
        .all()
    )

@router.get(
    "/{report_id}/history",
    response_model=CorrelationHistoryResponse,
)
@router.get(
    "/{report_id}/history",
    response_model=CorrelationHistoryResponse,
)
def get_report_correlation_history(
    report_id: int,
    db: Session = Depends(get_db),
    role: str = Depends(get_current_role),
):
    """Return correlation history with role-based report access."""

    report = (
        db.query(ResidentReport)
        .filter(ResidentReport.id == report_id)
        .first()
    )

    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found.",
        )

    if role == "resident":
        # Read-only: never creates the resident.
        resident = find_live_resident(db)

        if resident is None or report.resident_id != resident.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot access another resident's report.",
            )

    assessments = (
        db.query(CorrelationRecord)
        .filter(CorrelationRecord.report_id == report_id)
        .order_by(CorrelationRecord.assessed_at.asc())
        .all()
    )

    return {
        "report_id": report_id,
        "assessments": assessments,
    }

@router.post(
    "/{report_id}/reassess",
    response_model=CorrelationRecordResponse,
)
def reassess_resident_report(
    report_id: int,
    db: Session = Depends(get_db),
    role: str = Depends(require_admin),
):
    """Allow administrators to reassess a resident report."""

    report = (
        db.query(ResidentReport)
        .filter(ResidentReport.id == report_id)
        .first()
    )

    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found.",
        )

    try:
        assessment = save_correlation_assessment(
            db=db,
            report=report,
            assessment_type="reassessment",
        )

        db.commit()
        db.refresh(assessment)

    except Exception:
        db.rollback()
        raise

    return assessment
    
@router.get("/profile")
def get_my_profile(
    db: Session = Depends(get_db),
    role: str = Depends(require_resident),
):
    """Return the profile of the authenticated resident only."""

    # Read-only: never creates the resident. Before the first report the
    # resident has no record yet, so no id is returned.
    resident = find_live_resident(db)

    if resident is None:
        return {
            "id": None,
            "display_name": LIVE_RESIDENT_DISPLAY_NAME,
            "is_demo": True,
        }

    return {
        "id": resident.id,
        "display_name": resident.display_name,
        "is_demo": resident.is_demo,
    }

@router.get(
    "/{report_id}",
    response_model=ResidentReportDetail,
)
def get_report_detail(
    report_id: int,
    db: Session = Depends(get_db),
    role: str = Depends(get_current_role),
):
    """Return a report with its latest correlation assessment."""

    report = (
        db.query(ResidentReport)
        .filter(ResidentReport.id == report_id)
        .first()
    )

    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found.",
        )

    if role == "resident":
        # Read-only: never creates the resident.
        resident = find_live_resident(db)

        if resident is None or report.resident_id != resident.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot access another resident's report.",
            )

    latest_assessment = (
        db.query(CorrelationRecord)
        .filter(CorrelationRecord.report_id == report_id)
        .order_by(CorrelationRecord.assessed_at.desc())
        .first()
    )

    return {
        "id": report.id,
        "zone": report.zone,
        "issue_type": report.issue_type,
        "description": report.description,
        "occurred_at": report.occurred_at,
        "submitted_at": report.submitted_at,
        "outcome": (
            latest_assessment.outcome
            if latest_assessment
            else None
        ),
        "rationale": (
            latest_assessment.rationale
            if latest_assessment
            else None
        ),
    }

@router.get("/connectivity/summary", tags=["Resident Connectivity"])
def get_resident_connectivity(
    db: Session = Depends(get_db),
    role: str = Depends(require_resident),
) -> dict:
    """Return community-level connectivity information for residents."""

    latest_records = (
        db.query(
            TelemetryRecord.node_id,
            func.max(TelemetryRecord.recorded_at).label("latest_timestamp"),
        )
        .group_by(TelemetryRecord.node_id)
        .subquery()
    )

    latest_telemetry = aliased(TelemetryRecord)

    nodes = (
        db.query(NetworkNode, latest_telemetry)
        .outerjoin(
            latest_records,
            NetworkNode.id == latest_records.c.node_id,
        )
        .outerjoin(
            latest_telemetry,
            (
                (latest_telemetry.node_id == latest_records.c.node_id)
                & (
                    latest_telemetry.recorded_at
                    == latest_records.c.latest_timestamp
                )
            ),
        )
        .filter(NetworkNode.is_active.is_(True))
        .all()
    )

    total_nodes = len(nodes)

    known_statuses = [
        telemetry.is_up
        for node, telemetry in nodes
        if telemetry is not None and telemetry.is_up is not None
    ]

    up_nodes = sum(status is True for status in known_statuses)
    down_nodes = sum(status is False for status in known_statuses)
    unmonitored_nodes = total_nodes - len(known_statuses)

    if not known_statuses:
        network_status = "unknown"
    elif up_nodes == total_nodes and unmonitored_nodes == 0:
        network_status = "available"
    elif up_nodes > 0:
        network_status = "degraded"
    else:
        network_status = "unavailable"

    def average_metric(attribute: str):
        values = [
            float(getattr(telemetry, attribute))
            for node, telemetry in nodes
            if telemetry is not None
            and getattr(telemetry, attribute) is not None
        ]

        return round(sum(values) / len(values), 2) if values else None

    timestamps = [
        telemetry.recorded_at
        for node, telemetry in nodes
        if telemetry is not None and telemetry.recorded_at is not None
    ]

    latest_update = max(timestamps) if timestamps else None

    return {
        "status": network_status,
        "total_nodes": total_nodes,
        "active_nodes": up_nodes,
        "down_nodes": down_nodes,
        "unmonitored_nodes": unmonitored_nodes,
        "average_latency_ms": average_metric("latency_ms"),
        "average_throughput_mbps": average_metric("throughput_mbps"),
        "average_packet_loss_pct": average_metric("packet_loss_pct"),
        "last_updated": (
            str(latest_update) if latest_update else None
        ),
    }
