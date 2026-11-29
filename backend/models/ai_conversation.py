"""AI conversation ORM model."""

from datetime import datetime, timezone

from sqlalchemy import Column, ForeignKey, Integer, Text, Index

from backend.database import Base


class AIConversation(Base):
    """Stores an isolated Jirani AI conversation session."""

    __tablename__ = "ai_conversations"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # Admin identifier or Resident.id, depending on role.
    user_id = Column(Integer, nullable=False)

    role = Column(Text, nullable=False)

    created_at = Column(
        Text,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).isoformat(),
    )

    updated_at = Column(
        Text,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).isoformat(),
    )

    __table_args__ = (
        Index("ix_ai_conversations_user_role", "user_id", "role"),
    )