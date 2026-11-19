"""Network anomaly alert ORM model."""

from datetime import datetime, timezone

from sqlalchemy import Column, Float, ForeignKey, Index, Integer, Text

from backend.database import Base


class Alert(Base):
    """Stores detected network anomalies and their lifecycle."""

    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, autoincrement=True)

    node_id = Column(
        Integer,
        ForeignKey("network_nodes.id"),
        nullable=False,
    )

    metric = Column(Text, nullable=False)
    current_value = Column(Float, nullable=True)
    threshold = Column(Float, nullable=True)
    reason = Column(Text, nullable=False)

    status = Column(Text, nullable=False, default="active")

    first_detected_at = Column(
        Text,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).isoformat(),
    )

    last_detected_at = Column(
        Text,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).isoformat(),
    )

    resolved_at = Column(Text, nullable=True)

    __table_args__ = (
        Index("ix_alerts_node_metric_status", "node_id", "metric", "status"),
        Index("ix_alerts_status", "status"),
    )
