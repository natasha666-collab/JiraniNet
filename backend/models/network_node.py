"""Network node ORM model."""

from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, Integer, Text, Index

from backend.database import Base


class NetworkNode(Base):
    """Represents a monitored network node."""

    __tablename__ = "network_nodes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(Text, nullable=False)
    zone = Column(Text, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(
        Text,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).isoformat(),
    )

    __table_args__ = (
        Index("ix_network_nodes_zone", "zone"),
    )
