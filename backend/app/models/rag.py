"""KnowledgeChunk ORM model for RAG vector storage in PostgreSQL."""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import JSON, BigInteger, DateTime, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base

try:
    from pgvector.sqlalchemy import Vector as PgVectorType
except ImportError:  # pragma: no cover - fallback when pgvector package is not installed
    PgVectorType = None


class KnowledgeChunk(Base):
    """Chunked, secret-redacted knowledge item with vector embedding for RAG retrieval."""

    __tablename__ = "knowledge_chunks"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    source_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(120), nullable=False, default="default", index=True)
    repository_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    repository_full_name: Mapped[str | None] = mapped_column(String(201), nullable=True, index=True)
    pipeline_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    job_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    error_type: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    embedding_model: Mapped[str] = mapped_column(String(120), nullable=False, default="local-hash-768")
    embedding: Mapped[list[float]] = mapped_column(
        PgVectorType(768) if PgVectorType is not None else JSON,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        Index("ix_knowledge_chunks_user_repo", "user_id", "repository_full_name"),
        Index("ix_knowledge_chunks_user_pipeline", "user_id", "pipeline_id"),
    )
