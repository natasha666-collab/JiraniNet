"""Resident ORM model for community report ownership."""

from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, Index, Integer, Text

from backend.database import Base


class Resident(Base):
    """Represents a pseudonymous resident identity."""

    __tablename__ = "residents"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # Stable server-generated identifier; never supplied by the frontend.
    resident_session_id = Column(Text, nullable=False, unique=True)

    display_name = Column(Text, nullable=False)

    is_demo = Column(Boolean, nullable=False, default=True)

    created_at = Column(
        Text,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).isoformat(),
    )

    __table_args__ = (
        Index("ix_residents_session_id", "resident_session_id"),
    )
