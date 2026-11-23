"""Correlation assessment ORM model."""

from datetime import datetime, timezone

from sqlalchemy import Column, ForeignKey, Index, Integer, Text

from backend.database import Base


class CorrelationRecord(Base):
    """Stores an assessment of a resident report against network telemetry."""

    __tablename__ = "correlation_records"

    id = Column(Integer, primary_key=True, autoincrement=True)

    report_id = Column(
        Integer,
        ForeignKey("resident_reports.id"),
        nullable=False,
    )

    # CORROBORATED, UNVERIFIED or BLIND_SPOT.
    outcome = Column(Text, nullable=False)

    # JSON string containing the evidence, baseline statistics,
    # thresholds, affected nodes and assessment explanation.
    rationale = Column(Text, nullable=False)

    window_start = Column(Text, nullable=False)

    window_end = Column(Text, nullable=False)

    timezone = Column(Text, nullable=False)

    # Initial assessment or an explicit admin reassessment.
    assessment_type = Column(Text, nullable=False, default="initial")

    assessed_at = Column(
        Text,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).isoformat(),
    )

    __table_args__ = (
        Index("ix_correlation_records_report_id", "report_id"),
        Index(
            "ix_correlation_records_report_assessed",
            "report_id",
            "assessed_at",
        ),
        Index("ix_correlation_records_outcome", "outcome"),
    )
