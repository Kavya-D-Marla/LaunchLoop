"""FailureAnalysis ORM model."""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, Float, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class FailureAnalysis(Base):
    """Persisted AI or rule-based root cause analysis for a workflow run."""

    __tablename__ = "failure_analyses"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    repository_id: Mapped[int] = mapped_column(
        ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    workflow_run_id: Mapped[int] = mapped_column(
        ForeignKey("workflow_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    github_run_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    error_category: Mapped[str] = mapped_column(String(120), nullable=False)
    root_cause: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    affected_component: Mapped[str] = mapped_column(String(255), nullable=False)
    error_summary: Mapped[str] = mapped_column(Text, nullable=False)
    analysis_source: Mapped[str] = mapped_column(String(32), nullable=False)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    evidence_sufficient: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    human_approval_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    ai_result_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True
    )

    repository = relationship("Repository", back_populates="analyses")
    workflow_run = relationship("WorkflowRun", back_populates="analyses")

    __table_args__ = (
        Index("ix_failure_analyses_repo_created", "repository_id", "created_at"),
    )
