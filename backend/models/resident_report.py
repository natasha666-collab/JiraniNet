"""Resident-submitted network issue report ORM model."""

from datetime import datetime, timezone

from sqlalchemy import Column, ForeignKey, Index, Integer, Text

from backend.database import Base


class ResidentReport(Base):
    """Stores a resident's report of a community network issue."""

    __tablename__ = "resident_reports"

    id = Column(Integer, primary_key=True, autoincrement=True)

    resident_id = Column(
        Integer,
        ForeignKey("residents.id"),
        nullable=False,
    )

    zone = Column(Text, nullable=False)

    issue_type = Column(Text, nullable=False)

    description = Column(Text, nullable=True)

    # Original time the resident experienced the issue.
    occurred_at = Column(Text, nullable=False)

    # Time the server received the report.
    submitted_at = Column(
        Text,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).isoformat(),
    )

    # Client-generated UUID used to prevent duplicate submissions
    # when an offline report is synchronized more than once.
    idempotency_key = Column(Text, nullable=False, unique=True)

    __table_args__ = (
        Index("ix_resident_reports_resident_id", "resident_id"),
        Index("ix_resident_reports_zone", "zone"),
        Index("ix_resident_reports_occurred_at", "occurred_at"),
    )
