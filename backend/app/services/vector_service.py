"""Vector storage and similarity retrieval service backed by PostgreSQL + pgvector."""

from dataclasses import dataclass
import math
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.logging import get_logger
from app.models.rag import KnowledgeChunk
from app.services.document_service import ProcessedChunk
from app.services.embedding_service import EmbeddingService

logger = get_logger(__name__)


@dataclass(frozen=True)
class RetrievedChunk:
    """A retrieved knowledge chunk paired with its cosine similarity score."""

    chunk_id: int | None
    source_type: str
    content: str
    similarity: float
    repository_full_name: str | None = None
    pipeline_id: int | None = None
    job_name: str | None = None
    error_type: str | None = None
    metadata: dict[str, Any] | None = None


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Compute cosine similarity between two equal-length vectors."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class VectorRetrievalService:
    """Stores embeddings in PostgreSQL/pgvector and retrieves filtered, similar chunks."""

    def __init__(
        self,
        *,
        settings: Settings,
        embedding_service: EmbeddingService,
        db: AsyncSession,
    ) -> None:
        self._settings = settings
        self._embeddings = embedding_service
        self._db = db

    async def upsert_chunks(self, chunks: list[ProcessedChunk]) -> int:
        """Persist new chunks and reuse existing embeddings for unchanged content hashes."""
        if not chunks:
            return 0

        hashes = [c.content_hash for c in chunks]
        try:
            existing_stmt = select(KnowledgeChunk.content_hash).where(
                KnowledgeChunk.content_hash.in_(hashes)
            )
            existing_hashes = set((await self._db.execute(existing_stmt)).scalars().all())
        except SQLAlchemyError as exc:
            logger.warning("Failed checking existing chunk hashes: %s", type(exc).__name__)
            return 0

        inserted = 0
        seen_in_batch: set[str] = set()
        for chunk in chunks:
            if chunk.content_hash in existing_hashes or chunk.content_hash in seen_in_batch:
                continue
            seen_in_batch.add(chunk.content_hash)

            vector, model_name = await self._embeddings.embed_text(chunk.content)
            row = KnowledgeChunk(
                content_hash=chunk.content_hash,
                source_type=chunk.source_type,
                user_id=chunk.user_id,
                repository_id=chunk.repository_id,
                repository_full_name=chunk.repository_full_name,
                pipeline_id=chunk.pipeline_id,
                job_name=chunk.job_name,
                error_type=chunk.error_type,
                content=chunk.content,
                metadata_json=chunk.metadata_json,
                embedding_model=model_name,
                embedding=vector,
            )
            self._db.add(row)
            inserted += 1

        if inserted > 0:
            try:
                await self._db.flush()
            except SQLAlchemyError as exc:
                logger.warning("Failed flushing knowledge chunks: %s", type(exc).__name__)
                return 0

        return inserted

    async def retrieve(
        self,
        *,
        query: str,
        user_id: str,
        repository_full_name: str | None = None,
        pipeline_id: int | None = None,
        source_types: list[str] | None = None,
        error_type: str | None = None,
        top_k: int | None = None,
        min_similarity: float | None = None,
    ) -> list[RetrievedChunk]:
        """Retrieve top-K chunks filtered by user ownership, metadata, and similarity threshold."""
        if not query or not query.strip():
            return []

        k = top_k or self._settings.rag_top_k
        threshold = (
            min_similarity if min_similarity is not None else self._settings.rag_min_similarity
        )

        try:
            query_vector, _ = await self._embeddings.embed_text(query)
        except Exception as exc:
            logger.warning("Query embedding failed: %s", type(exc).__name__)
            return []

        try:
            stmt = select(KnowledgeChunk).where(
                or_(
                    KnowledgeChunk.user_id == user_id,
                    KnowledgeChunk.user_id == "public",
                )
            )
            if repository_full_name is not None:
                stmt = stmt.where(
                    or_(
                        KnowledgeChunk.repository_full_name == repository_full_name,
                        KnowledgeChunk.user_id == "public",
                    )
                )
            if pipeline_id is not None:
                stmt = stmt.where(
                    or_(
                        KnowledgeChunk.pipeline_id == pipeline_id,
                        KnowledgeChunk.source_type.in_(["past_resolution", "cicd_docs", "repo_config"]),
                    )
                )
            if source_types:
                stmt = stmt.where(KnowledgeChunk.source_type.in_(source_types))
            if error_type:
                stmt = stmt.where(
                    or_(
                        KnowledgeChunk.error_type == error_type,
                        KnowledgeChunk.error_type.is_(None),
                    )
                )

            # Use native pgvector cosine_distance ordering when running on PostgreSQL
            bind = getattr(self._db, "bind", None)
            dialect_name = getattr(getattr(bind, "dialect", None), "name", "")
            if dialect_name == "postgresql" and hasattr(KnowledgeChunk.embedding, "cosine_distance"):
                distance_expr = KnowledgeChunk.embedding.cosine_distance(query_vector)
                pg_stmt = stmt.order_by(distance_expr).limit(k * 2)
                rows = (await self._db.execute(pg_stmt)).scalars().all()
            else:
                rows = (await self._db.execute(stmt)).scalars().all()
        except SQLAlchemyError as exc:
            logger.warning("Vector retrieval query failed: %s", type(exc).__name__)
            return []

        scored: list[RetrievedChunk] = []
        for row in rows:
            emb = list(row.embedding) if row.embedding is not None else []
            sim = cosine_similarity(query_vector, emb)
            if sim >= threshold:
                scored.append(
                    RetrievedChunk(
                        chunk_id=row.id,
                        source_type=row.source_type,
                        content=row.content,
                        similarity=round(sim, 4),
                        repository_full_name=row.repository_full_name,
                        pipeline_id=row.pipeline_id,
                        job_name=row.job_name,
                        error_type=row.error_type,
                        metadata=row.metadata_json,
                    )
                )

        scored.sort(key=lambda item: item.similarity, reverse=True)
        return scored[:k]
