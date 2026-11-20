"""Dashboard API endpoints for network overview statistics."""

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from sqlalchemy.orm import aliased

from backend.auth.dependencies import require_admin
from backend.database import get_db
from backend.models.alert import Alert
from backend.models.network_node import NetworkNode
from backend.models.telemetry_record import TelemetryRecord

router = APIRouter(
    prefix="/dashboard",
    tags=["dashboard"],
    dependencies=[Depends(require_admin)],
)


@router.get("/overview")
def get_dashboard_overview(
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return high-level network and alert statistics."""

    total_nodes = db.query(NetworkNode).count()

    active_nodes = (
        db.query(NetworkNode)
        .filter(NetworkNode.is_active.is_(True))
        .count()
    )

    inactive_nodes = (
        db.query(NetworkNode)
        .filter(NetworkNode.is_active.is_(False))
        .count()
    )

    active_alerts = (
        db.query(Alert)
        .filter(Alert.status == "active")
        .count()
    )

    resolved_alerts = (
        db.query(Alert)
        .filter(Alert.status == "resolved")
        .count()
    )

    return {
        "total_nodes": total_nodes,
        "active_nodes": active_nodes,
        "inactive_nodes": inactive_nodes,
        "active_alerts": active_alerts,
        "resolved_alerts": resolved_alerts,
    }

@router.get("/performance")
def get_dashboard_performance(
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return performance metrics from the latest telemetry snapshot."""

    latest_timestamp = db.query(
        func.max(TelemetryRecord.recorded_at)
    ).scalar()

    if latest_timestamp is None:
        return {
            "recorded_at": None,
            "total_measurements": 0,
            "online_measurements": 0,
            "offline_measurements": 0,
            "average_latency_ms": None,
            "average_throughput_mbps": None,
            "average_packet_loss_pct": None,
        }

    latest_records = db.query(TelemetryRecord).filter(
        TelemetryRecord.recorded_at == latest_timestamp
    )

    total_measurements = latest_records.count()

    online_measurements = latest_records.filter(
        TelemetryRecord.is_up.is_(True)
    ).count()

    offline_measurements = latest_records.filter(
        TelemetryRecord.is_up.is_(False)
    ).count()

    averages = latest_records.filter(
        TelemetryRecord.is_up.is_(True)
    ).with_entities(
        func.avg(TelemetryRecord.latency_ms),
        func.avg(TelemetryRecord.throughput_mbps),
        func.avg(TelemetryRecord.packet_loss_pct),
    ).first()

    return {
        "recorded_at": latest_timestamp,
        "total_measurements": total_measurements,
        "online_measurements": online_measurements,
        "offline_measurements": offline_measurements,
        "average_latency_ms": (
            round(averages[0], 3) if averages[0] is not None else None
        ),
        "average_throughput_mbps": (
            round(averages[1], 3) if averages[1] is not None else None
        ),
        "average_packet_loss_pct": (
            round(averages[2], 3) if averages[2] is not None else None
        ),
    }


@router.get("/nodes")
def get_dashboard_nodes(
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return each network node with its latest telemetry."""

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
        db.query(
            NetworkNode,
            latest_telemetry,
        )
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
        .order_by(NetworkNode.id)
        .all()
    )

    results = []

    for node, telemetry in nodes:
        results.append({
            "id": node.id,
            "name": node.name,
            "zone": node.zone,
            "is_active": node.is_active,
            "is_up": telemetry.is_up if telemetry else None,
            "latency_ms": telemetry.latency_ms if telemetry else None,
            "throughput_mbps": (
                telemetry.throughput_mbps if telemetry else None
            ),
            "packet_loss_pct": (
                telemetry.packet_loss_pct if telemetry else None
            ),
            "last_recorded_at": (
                telemetry.recorded_at if telemetry else None
            ),
        })

    return {
        "count": len(results),
        "nodes": results,
    }
