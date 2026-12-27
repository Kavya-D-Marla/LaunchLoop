"""Initial LaunchLoop schema: repositories, workflow_runs, failure_analyses.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-26
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "repositories",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("github_repo_id", sa.BigInteger(), nullable=True),
        sa.Column("owner", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("full_name", sa.String(length=201), nullable=False),
        sa.Column("default_branch", sa.String(length=120), nullable=False),
        sa.Column("html_url", sa.String(length=500), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_private", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("full_name"),
    )
    op.create_index("ix_repositories_full_name", "repositories", ["full_name"], unique=True)
    op.create_index("ix_repositories_github_repo_id", "repositories", ["github_repo_id"], unique=False)
    op.create_index("ix_repositories_owner_name", "repositories", ["owner", "name"], unique=False)

    op.create_table(
        "workflow_runs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("repository_id", sa.Integer(), nullable=False),
        sa.Column("github_run_id", sa.BigInteger(), nullable=False),
        sa.Column("workflow_name", sa.String(length=255), nullable=False),
        sa.Column("run_number", sa.Integer(), nullable=True),
        sa.Column("branch", sa.String(length=255), nullable=True),
        sa.Column("commit_sha", sa.String(length=64), nullable=True),
        sa.Column("commit_message", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("conclusion", sa.String(length=50), nullable=True),
        sa.Column("outcome_category", sa.String(length=32), nullable=False),
        sa.Column("html_url", sa.String(length=500), nullable=False),
        sa.Column("run_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_seconds", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["repository_id"], ["repositories.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("repository_id", "github_run_id", name="uq_repo_github_run_id"),
    )
    op.create_index("ix_workflow_runs_branch", "workflow_runs", ["branch"], unique=False)
    op.create_index("ix_workflow_runs_conclusion", "workflow_runs", ["conclusion"], unique=False)
    op.create_index("ix_workflow_runs_github_run_id", "workflow_runs", ["github_run_id"], unique=False)
    op.create_index("ix_workflow_runs_repository_id", "workflow_runs", ["repository_id"], unique=False)

    op.create_table(
        "failure_analyses",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("repository_id", sa.Integer(), nullable=False),
        sa.Column("workflow_run_id", sa.Integer(), nullable=False),
        sa.Column("github_run_id", sa.BigInteger(), nullable=False),
        sa.Column("error_category", sa.String(length=120), nullable=False),
        sa.Column("root_cause", sa.Text(), nullable=False),
        sa.Column("severity", sa.String(length=32), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("affected_component", sa.String(length=255), nullable=False),
        sa.Column("error_summary", sa.Text(), nullable=False),
        sa.Column("analysis_source", sa.String(length=32), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("model", sa.String(length=120), nullable=False),
        sa.Column("evidence_sufficient", sa.Boolean(), nullable=False),
        sa.Column("human_approval_required", sa.Boolean(), nullable=False),
        sa.Column("ai_result_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["repository_id"], ["repositories.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workflow_run_id"], ["workflow_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_failure_analyses_created_at", "failure_analyses", ["created_at"], unique=False)
    op.create_index("ix_failure_analyses_github_run_id", "failure_analyses", ["github_run_id"], unique=False)
    op.create_index(
        "ix_failure_analyses_repo_created",
        "failure_analyses",
        ["repository_id", "created_at"],
        unique=False,
    )
    op.create_index("ix_failure_analyses_repository_id", "failure_analyses", ["repository_id"], unique=False)
    op.create_index("ix_failure_analyses_workflow_run_id", "failure_analyses", ["workflow_run_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_failure_analyses_workflow_run_id", table_name="failure_analyses")
    op.drop_index("ix_failure_analyses_repository_id", table_name="failure_analyses")
    op.drop_index("ix_failure_analyses_repo_created", table_name="failure_analyses")
    op.drop_index("ix_failure_analyses_github_run_id", table_name="failure_analyses")
    op.drop_index("ix_failure_analyses_created_at", table_name="failure_analyses")
    op.drop_table("failure_analyses")

    op.drop_index("ix_workflow_runs_repository_id", table_name="workflow_runs")
    op.drop_index("ix_workflow_runs_github_run_id", table_name="workflow_runs")
    op.drop_index("ix_workflow_runs_conclusion", table_name="workflow_runs")
    op.drop_index("ix_workflow_runs_branch", table_name="workflow_runs")
    op.drop_table("workflow_runs")

    op.drop_index("ix_repositories_owner_name", table_name="repositories")
    op.drop_index("ix_repositories_github_repo_id", table_name="repositories")
    op.drop_index("ix_repositories_full_name", table_name="repositories")
    op.drop_table("repositories")
