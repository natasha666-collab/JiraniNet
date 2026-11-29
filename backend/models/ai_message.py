"""AI message ORM model."""

from datetime import datetime, timezone

from sqlalchemy import Column, ForeignKey, Integer, Text, Index

from backend.database import Base


class AIMessage(Base):
    """Stores messages and evidence references for AI conversations."""

    __tablename__ = "ai_messages"

    id = Column(Integer, primary_key=True, autoincrement=True)

    conversation_id = Column(
        Integer,
        ForeignKey("ai_conversations.id"),
        nullable=False,
    )

    role = Column(Text, nullable=False)

    content = Column(Text, nullable=False)

    # JSON string containing evidence IDs and the context snapshot.
    context_references = Column(Text, nullable=True)

    created_at = Column(
        Text,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).isoformat(),
    )

    __table_args__ = (
        Index("ix_ai_messages_conversation_id", "conversation_id"),
    )