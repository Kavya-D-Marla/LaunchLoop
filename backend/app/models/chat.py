"""ChatConversation and ChatMessage ORM models for AI debugging sessions."""

from datetime import datetime, timezone
import uuid

from sqlalchemy import JSON, BigInteger, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class ChatConversation(Base):
    """Persistent AI debugging conversation tied to a pipeline run."""

    __tablename__ = "chat_conversations"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    user_id: Mapped[str] = mapped_column(String(120), nullable=False, default="default", index=True)
    pipeline_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    repository_full_name: Mapped[str | None] = mapped_column(String(201), nullable=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False, default="Pipeline Debugging")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        index=True,
    )

    messages = relationship(
        "ChatMessage",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="ChatMessage.created_at, ChatMessage.id",
    )

    __table_args__ = (
        Index("ix_chat_conversations_user_pipeline", "user_id", "pipeline_id"),
    )


class ChatMessage(Base):
    """Individual user or assistant message within a ChatConversation."""

    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("chat_conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    suggestions_json: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True
    )

    conversation = relationship("ChatConversation", back_populates="messages")
