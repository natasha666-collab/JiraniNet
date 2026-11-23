"""Resident reports API routes."""

from fastapi import APIRouter
from fastapi import Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from backend.auth.dependencies import (
    get_current_role,
    require_admin,
    require_resident,
)
from backend.database import get_db
from backend.models.resident_report import ResidentReport
from backend.models.resident import Resident
from backend.models.correlation_record import CorrelationRecord
from backend.schemas.correlation import CorrelationHistoryResponse
from backend.schemas.correlation import CorrelationRecordResponse
from backend.schemas.resident_report import ResidentReportDetail
from backend.services.resident_identity import get_or_create_live_resident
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

    resident = get_or_create_live_resident(db)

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
        resident = get_or_create_live_resident(db)

        if report.resident_id != resident.id:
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
        resident = get_or_create_live_resident(db)

        if report.resident_id != resident.id:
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