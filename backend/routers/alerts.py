"""Admin API endpoints for network anomaly alerts."""

import logging
from typing import Literal, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.auth.dependencies import require_admin
from backend.database import get_db
from backend.models.alert import Alert

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/alerts",
    tags=["alerts"],
    dependencies=[Depends(require_admin)],
)


def serialize_alert(alert: Alert) -> dict[str, Any]:
    """Convert an Alert database record into an API response."""

    return {
        "id": alert.id,
        "node_id": alert.node_id,
        "metric": alert.metric,
        "current_value": alert.current_value,
        "threshold": alert.threshold,
        "reason": alert.reason,
        "status": alert.status,
        "first_detected_at": alert.first_detected_at,
        "last_detected_at": alert.last_detected_at,
        "resolved_at": alert.resolved_at,
    }


@router.get("")
def get_alerts(
    status: Literal["active", "resolved"] | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Retrieve network alerts, optionally filtered by status."""

    query = db.query(Alert)

    if status is not None:
        query = query.filter(Alert.status == status)

    alerts = query.order_by(Alert.last_detected_at.desc()).all()

    return {
        "count": len(alerts),
        "alerts": [serialize_alert(alert) for alert in alerts],
    }


@router.get("/{alert_id}")
def get_alert(
    alert_id: int,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Retrieve one alert by its database ID."""

    alert = db.query(Alert).filter(Alert.id == alert_id).first()

    if alert is None:
        raise HTTPException(
            status_code=404,
            detail="Alert not found.",
        )

    return serialize_alert(alert)
