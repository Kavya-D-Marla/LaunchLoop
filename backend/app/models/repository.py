"""Repository ORM model."""

from datetime import datetime, timezone

from sqlalchemy import BigInteger, Boolean, DateTime, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Repository(Base):
    """Tracked GitHub repository metadata (never stores raw access tokens)."""

    __tablename__ = "repositories"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    github_repo_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    owner: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    full_name: Mapped[str] = mapped_column(String(201), nullable=False, unique=True, index=True)
    default_branch: Mapped[str] = mapped_column(String(120), nullable=False, default="main")
    html_url: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_private: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    workflow_runs = relationship(
        "WorkflowRun", back_populates="repository", cascade="all, delete-orphan"
    )
    analyses = relationship(
        "FailureAnalysis", back_populates="repository", cascade="all, delete-orphan"
    )

    __table_args__ = (Index("ix_repositories_owner_name", "owner", "name"),)
