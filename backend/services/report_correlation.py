"""Correlation rules for resident network issue reports."""
import json
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from backend.config import (
    COMMUNITY_TIMEZONE,
    CORRELATION_WINDOW_MINUTES,
)
from backend.models.network_node import NetworkNode
from backend.models.correlation_record import CorrelationRecord
from backend.models.telemetry_record import TelemetryRecord
from backend.services.anomaly_detection import (
    ANOMALY,
    NORMAL,
    INSUFFICIENT_DATA,
    calculate_baseline,
    evaluate_metric,
)
from backend.config import VALID_ISSUE_TYPES


# Maps each resident issue type to the telemetry metrics
# that can provide evidence for or against the report.
ISSUE_METRIC_MAP = {
    "slow_connection": (
        "latency_ms",
        "throughput_mbps",
    ),
    "intermittent_connection": (
        "packet_loss_pct",
        "uptime",
    ),
    "no_signal": (
        "uptime",
    ),
    "other": (
        "latency_ms",
        "packet_loss_pct",
        "throughput_mbps",
        "uptime",
    ),
}


def get_relevant_metrics(issue_type: str) -> tuple[str, ...]:
    """Return telemetry metrics relevant to a resident issue type."""

    if issue_type not in VALID_ISSUE_TYPES:
        raise ValueError(f"Unsupported issue type: {issue_type}")

    return ISSUE_METRIC_MAP[issue_type]


def assess_report(db: Session, report) -> dict:
    """
    Assess a resident report against telemetry from its affected zone.

    The incident window is the configured period immediately
    preceding the original incident timestamp.
    """

    incident_at = datetime.fromisoformat(report.occurred_at)

    if incident_at.tzinfo is None or incident_at.utcoffset() is None:
        raise ValueError("Report occurred_at must be timezone-aware.")

    incident_at = incident_at.astimezone(timezone.utc)

    window_start = incident_at - timedelta(
        minutes=CORRELATION_WINDOW_MINUTES
    )
    window_end = incident_at

    community_tz = ZoneInfo(COMMUNITY_TIMEZONE)

    nodes = (
        db.query(NetworkNode)
        .filter(NetworkNode.zone == report.zone)
        .all()
    )

    relevant_metrics = get_relevant_metrics(report.issue_type)

    evidence = []
    sufficient_pairs = 0
    anomalous_metrics = set()

    for node in nodes:
        # Get the latest telemetry reading within the incident window.
        record = (
            db.query(TelemetryRecord)
            .filter(
                TelemetryRecord.node_id == node.id,
                TelemetryRecord.recorded_at >= window_start.isoformat(),
                TelemetryRecord.recorded_at <= window_end.isoformat(),
            )
            .order_by(TelemetryRecord.recorded_at.desc())
            .first()
        )

        for metric in relevant_metrics:
            if record is None:
                evidence.append({
                    "node_id": node.id,
                    "node_name": node.name,
                    "metric": metric,
                    "status": INSUFFICIENT_DATA,
                    "reason": "No telemetry available in the incident window.",
                    "baseline_samples": 0,
                })
                continue

            current_value = (
                record.is_up
                if metric == "uptime"
                else getattr(record, metric)
            )
                        # A down node cannot provide valid numeric performance readings.
            # Its uptime status is still assessed separately.
            if metric != "uptime" and not record.is_up:
                evidence.append({
                    "node_id": node.id,
                    "node_name": node.name,
                    "metric": metric,
                    "current_value": None,
                    "status": INSUFFICIENT_DATA,
                    "threshold": None,
                    "reason": (
                        "Node was down; numeric telemetry is not "
                        "treated as valid evidence."
                    ),
                    "baseline_mean": None,
                    "baseline_std": None,
                    "baseline_samples": 0,
                    "recorded_at": record.recorded_at,
                })
                continue
            # Uptime is evaluated independently of numeric baselines.
            if metric == "uptime":
                evaluation = evaluate_metric(
                    metric="uptime",
                    current_value=None,
                    baseline_mean=None,
                    baseline_std=None,
                    sample_count=1,
                    is_up=record.is_up,
                )
                baseline = {
                    "mean": None,
                    "std": None,
                    "sample_count": 1,
                }
            else:
                baseline = calculate_baseline(
                    db=db,
                    node_id=node.id,
                    metric=metric,
                    incident_at=incident_at,
                )
                evaluation = evaluate_metric(
                    metric=metric,
                    current_value=current_value,
                    baseline_mean=baseline["mean"],
                    baseline_std=baseline["std"],
                    sample_count=baseline["sample_count"],
                    is_up=record.is_up,
                )

            if evaluation["status"] != INSUFFICIENT_DATA:
                sufficient_pairs += 1

            if evaluation["status"] == ANOMALY:
                anomalous_metrics.add(metric)

            evidence.append({
                "node_id": node.id,
                "node_name": node.name,
                "metric": metric,
                "current_value": evaluation["current_value"],
                "status": evaluation["status"],
                "threshold": evaluation["threshold"],
                "reason": evaluation["reason"],
                "baseline_mean": baseline["mean"],
                "baseline_std": baseline["std"],
                "baseline_samples": baseline["sample_count"],
                "recorded_at": record.recorded_at,
            })

    # Determine the report's final outcome.
    if sufficient_pairs == 0:
        outcome = "BLIND_SPOT"

    elif report.issue_type == "other":
        outcome = (
            "CORROBORATED"
            if len(anomalous_metrics) >= 2
            else "UNVERIFIED"
        )

    else:
        outcome = (
            "CORROBORATED"
            if anomalous_metrics
            else "UNVERIFIED"
        )

    rationale = {
        "summary": (
            "Relevant network anomalies were detected."
            if outcome == "CORROBORATED"
            else (
                "Sufficient telemetry was available, "
                "but no qualifying anomalies were detected."
                if outcome == "UNVERIFIED"
                else "Insufficient telemetry was available to assess this report."
            )
        ),
        "zone": report.zone,
        "issue_type": report.issue_type,
        "incident_at": incident_at.isoformat(),
        "window_start": window_start.isoformat(),
        "window_end": window_end.isoformat(),
        "timezone": COMMUNITY_TIMEZONE,
        "relevant_metrics": list(relevant_metrics),
        "anomalous_metrics": sorted(anomalous_metrics),
        "sufficient_pairs": sufficient_pairs,
        "evidence": evidence,
    }

    return {
        "outcome": outcome,
        "window_start": window_start.isoformat(),
        "window_end": window_end.isoformat(),
        "timezone": COMMUNITY_TIMEZONE,
        "rationale": json.dumps(rationale),
    }

def save_correlation_assessment(
    db: Session,
    report,
    assessment_type: str = "initial",
) -> CorrelationRecord:
    """Calculate and persist a correlation assessment."""

    if assessment_type not in {"initial", "reassessment"}:
        raise ValueError(
            "assessment_type must be 'initial' or 'reassessment'."
        )

    result = assess_report(db, report)

    record = CorrelationRecord(
        report_id=report.id,
        outcome=result["outcome"],
        rationale=result["rationale"],
        window_start=result["window_start"],
        window_end=result["window_end"],
        timezone=result["timezone"],
        assessment_type=assessment_type,
    )

    try:
        db.add(record)
        db.flush()
    except Exception:
        db.rollback()
        raise

    return record