"""Add pgvector extension and knowledge_chunks table for RAG.

Revision ID: 0003_add_rag_documents
Revises: 0002_add_chat_tables
Create Date: 2026-12-28
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_add_rag_documents"
down_revision: Union[str, None] = "0002_add_chat_tables"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "knowledge_chunks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("source_type", sa.String(length=50), nullable=False),
        sa.Column("user_id", sa.String(length=120), nullable=False),
        sa.Column("repository_id", sa.Integer(), nullable=True),
        sa.Column("repository_full_name", sa.String(length=201), nullable=True),
        sa.Column("pipeline_id", sa.BigInteger(), nullable=True),
        sa.Column("job_name", sa.String(length=255), nullable=True),
        sa.Column("error_type", sa.String(length=120), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("embedding_model", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("content_hash"),
    )
    op.execute("ALTER TABLE knowledge_chunks ADD COLUMN embedding vector(768) NOT NULL")
    op.create_index("ix_knowledge_chunks_content_hash", "knowledge_chunks", ["content_hash"], unique=True)
    op.create_index("ix_knowledge_chunks_error_type", "knowledge_chunks", ["error_type"], unique=False)
    op.create_index("ix_knowledge_chunks_pipeline_id", "knowledge_chunks", ["pipeline_id"], unique=False)
    op.create_index("ix_knowledge_chunks_repository_full_name", "knowledge_chunks", ["repository_full_name"], unique=False)
    op.create_index("ix_knowledge_chunks_repository_id", "knowledge_chunks", ["repository_id"], unique=False)
    op.create_index("ix_knowledge_chunks_source_type", "knowledge_chunks", ["source_type"], unique=False)
    op.create_index("ix_knowledge_chunks_user_id", "knowledge_chunks", ["user_id"], unique=False)
    op.create_index(
        "ix_knowledge_chunks_user_pipeline",
        "knowledge_chunks",
        ["user_id", "pipeline_id"],
        unique=False,
    )
    op.create_index(
        "ix_knowledge_chunks_user_repo",
        "knowledge_chunks",
        ["user_id", "repository_full_name"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_knowledge_chunks_user_repo", table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_chunks_user_pipeline", table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_chunks_user_id", table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_chunks_source_type", table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_chunks_repository_id", table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_chunks_repository_full_name", table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_chunks_pipeline_id", table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_chunks_error_type", table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_chunks_content_hash", table_name="knowledge_chunks")
    op.drop_table("knowledge_chunks")
