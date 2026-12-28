"""RAG orchestration service: coordinates ingestion, permissions, and retrieval."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.logging import get_logger
from app.models.analysis import FailureAnalysis
from app.models.repository import Repository
from app.services.document_service import DocumentProcessingService, ProcessedChunk
from app.services.vector_service import RetrievedChunk, VectorRetrievalService

logger = get_logger(__name__)


class RAGService:
    """Orchestrates document ingestion and permission-filtered retrieval for the chatbot."""

    def __init__(
        self,
        *,
        settings: Settings,
        document_service: DocumentProcessingService,
        vector_service: VectorRetrievalService,
        db: AsyncSession,
    ) -> None:
        self._settings = settings
        self._docs = document_service
        self._vectors = vector_service
        self._db = db

    async def ensure_docs_seeded(self) -> int:
        """Idempotently seed built-in CI/CD troubleshooting docs into vector storage."""
        doc_chunks = self._docs.build_builtin_doc_chunks()
        return await self._vectors.upsert_chunks(doc_chunks)

    async def ingest_pipeline_context(
        self,
        *,
        user_id: str,
        pipeline_id: int,
        pipeline_context: dict[str, Any],
    ) -> int:
        """Ingest current logs, analysis, repo metadata, and past resolutions idempotently."""
        chunks: list[ProcessedChunk] = []
        repo_name = pipeline_context.get("repository")
        workflow_name = pipeline_context.get("workflow_name")
        branch = pipeline_context.get("branch")
        analysis = (
            pipeline_context.get("analysis")
            if isinstance(pipeline_context.get("analysis"), dict)
            else {}
        )
        error_type = analysis.get("error_category")

        # 1. Seed public CI/CD documentation
        chunks.extend(self._docs.build_builtin_doc_chunks())

        # 2. Current pipeline execution logs
        log_excerpt = pipeline_context.get("log_excerpt")
        if isinstance(log_excerpt, str) and log_excerpt.strip():
            chunks.extend(
                self._docs.process_document(
                    raw_text=log_excerpt,
                    source_type="pipeline_log",
                    user_id=user_id,
                    repository_full_name=repo_name,
                    pipeline_id=pipeline_id,
                    job_name=workflow_name,
                    error_type=error_type,
                    extra_metadata={"branch": branch},
                )
            )

        # 3. Current AI-generated root cause analysis & suggested fixes
        if analysis:
            fixes_text = "\n".join(
                f"- {f.get('title', '')}: {f.get('description', '')} "
                f"Steps: {'; '.join(f.get('steps') or [])}"
                for f in (analysis.get("suggested_fixes") or [])
                if isinstance(f, dict)
            )
            analysis_doc = (
                f"Workflow: {workflow_name or 'CI'} (Run #{pipeline_id})\n"
                f"Error Category: {error_type or 'Unknown'}\n"
                f"Affected Component: {analysis.get('affected_component', 'unknown')}\n"
                f"Root Cause: {analysis.get('root_cause', '')}\n"
                f"Explanation: {analysis.get('explanation', '')}\n"
                f"Suggested Fixes:\n{fixes_text}"
            )
            chunks.extend(
                self._docs.process_document(
                    raw_text=analysis_doc,
                    source_type="ai_analysis",
                    user_id=user_id,
                    repository_full_name=repo_name,
                    pipeline_id=pipeline_id,
                    job_name=workflow_name,
                    error_type=error_type,
                )
            )

        # 4. Repository & workflow configuration metadata
        if repo_name or workflow_name or branch:
            config_doc = (
                f"Repository: {repo_name or 'unknown'}\n"
                f"Workflow: {workflow_name or 'unknown'}\n"
                f"Branch: {branch or 'unknown'}\n"
                f"Commit SHA: {pipeline_context.get('commit_sha', 'unknown')}\n"
                f"Status: {pipeline_context.get('status', 'unknown')} | "
                f"Conclusion: {pipeline_context.get('conclusion', 'unknown')}"
            )
            chunks.extend(
                self._docs.process_document(
                    raw_text=config_doc,
                    source_type="repo_config",
                    user_id=user_id,
                    repository_full_name=repo_name,
                    pipeline_id=pipeline_id,
                    job_name=workflow_name,
                )
            )

        # 5. Previously encountered failures and their resolutions in the same repository
        if repo_name:
            try:
                past_stmt = (
                    select(FailureAnalysis)
                    .join(Repository, FailureAnalysis.repository_id == Repository.id)
                    .where(
                        Repository.full_name == repo_name,
                        FailureAnalysis.github_run_id != pipeline_id,
                    )
                    .order_by(FailureAnalysis.created_at.desc())
                    .limit(5)
                )
                past_rows = (await self._db.execute(past_stmt)).scalars().all()
                for past in past_rows:
                    res_json = past.ai_result_json or {}
                    past_fixes = "; ".join(
                        str(f.get("title"))
                        for f in (res_json.get("suggested_fixes") or [])
                        if isinstance(f, dict) and f.get("title")
                    )
                    past_text = (
                        f"Previous Failure (Run #{past.github_run_id}) in {repo_name}: "
                        f"{past.error_category} affecting {past.affected_component}. "
                        f"Root cause: {past.root_cause}. Resolution: {past_fixes or past.error_summary}"
                    )
                    chunks.extend(
                        self._docs.process_document(
                            raw_text=past_text,
                            source_type="past_resolution",
                            user_id=user_id,
                            repository_id=past.repository_id,
                            repository_full_name=repo_name,
                            pipeline_id=past.github_run_id,
                            error_type=past.error_category,
                        )
                    )
            except SQLAlchemyError as exc:
                logger.warning("Failed loading past resolutions for RAG: %s", type(exc).__name__)

        return await self._vectors.upsert_chunks(chunks)

    async def retrieve_relevant_context(
        self,
        *,
        query: str,
        user_id: str,
        pipeline_id: int,
        repository_full_name: str | None = None,
        error_type: str | None = None,
        top_k: int | None = None,
    ) -> list[RetrievedChunk]:
        """Retrieve relevant, permission-filtered chunks for the user's question."""
        return await self._vectors.retrieve(
            query=query,
            user_id=user_id,
            repository_full_name=repository_full_name,
            pipeline_id=pipeline_id,
            error_type=error_type,
            top_k=top_k,
        )
