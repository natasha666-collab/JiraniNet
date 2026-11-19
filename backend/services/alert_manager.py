"""Manage the lifecycle of network anomaly alerts."""

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from backend.models.alert import Alert


def process_alert(
    db: Session,
    node_id: int,
    metric: str,
    metric_result: dict,
) -> Alert | None:
    """Create, update, or resolve an alert for one node metric."""

    now = datetime.now(timezone.utc).isoformat()

    existing_alert = (
        db.query(Alert)
        .filter(
            Alert.node_id == node_id,
            Alert.metric == metric,
            Alert.status == "active",
        )
        .first()
    )

    if metric_result["status"] == "ANOMALY":
        if existing_alert:
            existing_alert.current_value = metric_result["current_value"]
            existing_alert.threshold = metric_result["threshold"]
            existing_alert.reason = metric_result["reason"]
            existing_alert.last_detected_at = now
            return existing_alert

        alert = Alert(
            node_id=node_id,
            metric=metric,
            current_value=metric_result["current_value"],
            threshold=metric_result["threshold"],
            reason=metric_result["reason"],
            status="active",
            first_detected_at=now,
            last_detected_at=now,
        )

        db.add(alert)
        db.flush()
        return alert

    if metric_result["status"] == "NORMAL" and existing_alert:
        existing_alert.status = "resolved"
        existing_alert.resolved_at = now

        return existing_alert

    return None
