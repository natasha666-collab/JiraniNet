"""Administrator AI Insights data endpoints."""

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.auth.dependencies import require_admin
from backend.database import get_db
from backend.models.alert import Alert
from backend.models.correlation_record import CorrelationRecord
from backend.models.resident_report import ResidentReport
from backend.config import AI_PROVIDER, AI_MODEL, GEMINI_MODEL

router = APIRouter(
    prefix="/insights",
    tags=["AI Insights"],
    dependencies=[Depends(require_admin)],
)


@router.get("/summary")
def get_insights_summary(
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return accurate community report and alert statistics."""

    total_reports = db.query(ResidentReport).count()

    active_alerts = (
        db.query(Alert)
        .filter(Alert.status == "active")
        .count()
    )

    # Select the latest assessment for each report.
    # ID provides a deterministic tie-breaker if timestamps match.
    latest_assessment_id = (
        select(CorrelationRecord.id)
        .where(
            CorrelationRecord.report_id == ResidentReport.id
        )
        .order_by(
            CorrelationRecord.assessed_at.desc(),
            CorrelationRecord.id.desc(),
        )
        .limit(1)
        .correlate(ResidentReport)
        .scalar_subquery()
    )

    latest_assessments = (
        db.query(
            CorrelationRecord.outcome,
            func.count(ResidentReport.id),
        )
        .select_from(ResidentReport)
        .outerjoin(
            CorrelationRecord,
            CorrelationRecord.id == latest_assessment_id,
        )
        .group_by(CorrelationRecord.outcome)
        .all()
    )

    outcome_counts = {
        "CORROBORATED": 0,
        "UNVERIFIED": 0,
        "BLIND_SPOT": 0,
    }

    for outcome, count in latest_assessments:
        if outcome in outcome_counts:
            outcome_counts[outcome] = count

    unassessed_reports = (
        db.query(ResidentReport)
        .filter(
            ~ResidentReport.id.in_(
                db.query(CorrelationRecord.report_id).distinct()
            )
        )
        .count()
    )

    reports_by_zone = (
        db.query(
            ResidentReport.zone,
            func.count(ResidentReport.id),
        )
        .group_by(ResidentReport.zone)
        .order_by(ResidentReport.zone)
        .all()
    )

    reports_by_issue_type = (
        db.query(
            ResidentReport.issue_type,
            func.count(ResidentReport.id),
        )
        .group_by(ResidentReport.issue_type)
        .order_by(func.count(ResidentReport.id).desc())
        .all()
    )

    return {
        "total_reports": total_reports,
        "active_alerts": active_alerts,
        "corroborated_reports": outcome_counts["CORROBORATED"],
        "unverified_reports": outcome_counts["UNVERIFIED"],
        "blind_spot_reports": outcome_counts["BLIND_SPOT"],
        "unassessed_reports": unassessed_reports,
        "reports_by_zone": [
            {"zone": zone, "count": count}
            for zone, count in reports_by_zone
        ],
        "reports_by_issue_type": [
            {"issue_type": issue_type, "count": count}
            for issue_type, count in reports_by_issue_type
        ],
    }

@router.get("/config")
def get_ai_configuration() -> dict[str, str]:
    """Return safe, non-secret AI configuration for administrators."""

    if AI_PROVIDER == "gemini":
        model = GEMINI_MODEL
    elif AI_PROVIDER == "openai":
        model = AI_MODEL
    else:
        model = "MockAIProvider"

    return {
        "provider": AI_PROVIDER.upper(),
        "model": model,
    }