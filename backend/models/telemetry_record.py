"""Telemetry record ORM model."""

from sqlalchemy import (
    Boolean,
    Column,
    ForeignKey,
    Index,
    Integer,
    Float,
    Text,
)

from backend.database import Base


class TelemetryRecord(Base):
    """Represents one network measurement for a monitored node."""

    __tablename__ = "telemetry_records"

    id = Column(Integer, primary_key=True, autoincrement=True)

    node_id = Column(
        Integer,
        ForeignKey("network_nodes.id"),
        nullable=False,
    )

    recorded_at = Column(Text, nullable=False)

    latency_ms = Column(Float, nullable=True)
    packet_loss_pct = Column(Float, nullable=True)
    throughput_mbps = Column(Float, nullable=True)

    is_up = Column(Boolean, nullable=False, default=True)

    scenario = Column(Text, nullable=True)

    __table_args__ = (
        Index(
            "ix_telemetry_node_recorded",
            "node_id",
            "recorded_at",
        ),
        Index(
            "ix_telemetry_recorded_at",
            "recorded_at",
        ),
    )
