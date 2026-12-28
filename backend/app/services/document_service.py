"""Document preprocessing, chunking, and metadata extraction for RAG."""

from dataclasses import dataclass, field
import hashlib
import re
from typing import Any

from app.core.config import Settings
from app.core.security import sanitize_untrusted_log_text

_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_GH_TIMESTAMP_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z\s*")


@dataclass(frozen=True)
class ProcessedChunk:
    """A cleaned, chunked document ready for embedding and vector storage."""

    content_hash: str
    source_type: str
    user_id: str
    content: str
    repository_id: int | None = None
    repository_full_name: str | None = None
    pipeline_id: int | None = None
    job_name: str | None = None
    error_type: str | None = None
    metadata_json: dict[str, Any] = field(default_factory=dict)


BUILTIN_CICD_DOCS: tuple[dict[str, str], ...] = (
    {
        "error_type": "Dependency Error",
        "title": "Python ModuleNotFoundError & pip dependency resolution in GitHub Actions",
        "content": (
            "CI/CD Documentation — Python Dependency Errors: "
            "ModuleNotFoundError or ImportError in GitHub Actions usually occurs when a package is "
            "installed locally but missing from requirements.txt or pyproject.toml, or when the "
            "workflow installs into a different Python environment than pytest uses. "
            "Fix: Declare the exact package in requirements.txt/pyproject.toml, run `python -m pip install -r requirements.txt`, "
            "and invoke `python -m pytest` so the same interpreter is used. Prevent recurrence by running `pip check` in CI."
        ),
    },
    {
        "error_type": "Docker Build Error",
        "title": "Docker build failures and COPY/layer errors in CI",
        "content": (
            "CI/CD Documentation — Docker Build Errors: "
            "Docker build failures such as 'COPY failed' or 'failed to solve' typically happen when "
            "the Docker build context does not include the referenced path, .dockerignore excludes a required file, "
            "or a base image tag is unavailable. Fix: Verify the `context:` path in docker-compose or `docker build`, "
            "check `.dockerignore`, and pin explicit base image tags (e.g. python:3.11-slim)."
        ),
    },
    {
        "error_type": "Permission Error",
        "title": "GitHub Actions GITHUB_TOKEN permissions and 403 Forbidden errors",
        "content": (
            "CI/CD Documentation — GitHub Actions Permissions: "
            "Errors like 'Resource not accessible by integration' or '403 Forbidden' mean the workflow's "
            "`permissions:` block lacks the required scope (e.g., `contents: read`, `actions: read`, `packages: write`) "
            "or a repository secret is missing. Fix: Add minimal explicit `permissions:` to the workflow YAML "
            "and verify repository/environment secrets are configured."
        ),
    },
    {
        "error_type": "Configuration Error",
        "title": "Missing environment variables and Alembic/database connection errors in CI",
        "content": (
            "CI/CD Documentation — Environment & Database Configuration: "
            "KeyError or missing DATABASE_URL / DATABASE_SYNC_URL errors in CI occur when workflows run migrations "
            "or tests without a Postgres service container or required env vars. "
            "Fix: Configure a `services: postgres:` container in the GitHub Actions job and pass test env vars "
            "or mock external services in unit tests."
        ),
    },
    {
        "error_type": "Test Failure",
        "title": "Diagnosing pytest and JavaScript unit test failures in CI",
        "content": (
            "CI/CD Documentation — Unit Test Failures: "
            "When pytest or Jest/Vitest fails in CI but passes locally, common causes include OS path differences "
            "(Windows vs Linux case-sensitivity), missing test fixtures, or unmocked network calls. "
            "Fix: Run tests with `-v --tb=short`, ensure external APIs are mocked, and verify case-sensitive imports."
        ),
    },
)


class DocumentProcessingService:
    """Cleans, sanitizes, chunks, and hashes documents/logs for RAG ingestion."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    @staticmethod
    def clean_text(raw_text: str, max_chars: int = 24000) -> str:
        """Strip ANSI/timestamps, redact secrets, and neutralize prompt injection."""
        if not raw_text:
            return ""
        cleaned_lines: list[str] = []
        prev_line: str | None = None
        for line in raw_text.splitlines():
            stripped = _ANSI_ESCAPE_RE.sub("", line)
            stripped = _GH_TIMESTAMP_RE.sub("", stripped).strip()
            if not stripped or stripped == prev_line:
                continue
            prev_line = stripped
            cleaned_lines.append(stripped)
        joined = "\n".join(cleaned_lines)
        return sanitize_untrusted_log_text(joined, max_chars=max_chars)

    @staticmethod
    def compute_content_hash(
        *,
        user_id: str,
        source_type: str,
        repository_full_name: str | None,
        pipeline_id: int | None,
        content: str,
    ) -> str:
        """Compute deterministic SHA-256 hash to prevent duplicate ingestion."""
        scope_key = f"{user_id}|{source_type}|{repository_full_name or ''}|{pipeline_id or ''}|{content}"
        return hashlib.sha256(scope_key.encode("utf-8")).hexdigest()

    def chunk_text(self, text: str) -> list[str]:
        """Split text into overlapping chunks while respecting line boundaries."""
        if not text:
            return []
        chunk_size = self._settings.rag_chunk_size
        overlap = min(self._settings.rag_chunk_overlap, chunk_size // 2)

        if len(text) <= chunk_size:
            return [text]

        chunks: list[str] = []
        lines = text.splitlines()
        current: list[str] = []
        current_len = 0

        for line in lines:
            line_len = len(line) + 1
            if current and current_len + line_len > chunk_size:
                chunks.append("\n".join(current))
                # Keep trailing lines up to overlap budget
                overlap_lines: list[str] = []
                overlap_len = 0
                for prev in reversed(current):
                    if overlap_len + len(prev) + 1 > overlap:
                        break
                    overlap_lines.insert(0, prev)
                    overlap_len += len(prev) + 1
                current = overlap_lines
                current_len = overlap_len
            current.append(line)
            current_len += line_len

        if current:
            chunks.append("\n".join(current))
        return chunks

    def process_document(
        self,
        *,
        raw_text: str,
        source_type: str,
        user_id: str,
        repository_id: int | None = None,
        repository_full_name: str | None = None,
        pipeline_id: int | None = None,
        job_name: str | None = None,
        error_type: str | None = None,
        extra_metadata: dict[str, Any] | None = None,
    ) -> list[ProcessedChunk]:
        """Clean, chunk, and attach metadata + content hashes to a document."""
        cleaned = self.clean_text(raw_text)
        if not cleaned:
            return []

        text_chunks = self.chunk_text(cleaned)
        total = len(text_chunks)
        processed: list[ProcessedChunk] = []

        for idx, chunk_text in enumerate(text_chunks):
            meta = dict(extra_metadata or {})
            meta.update(
                {
                    "chunk_index": idx,
                    "total_chunks": total,
                    "source_type": source_type,
                }
            )
            content_hash = self.compute_content_hash(
                user_id=user_id,
                source_type=source_type,
                repository_full_name=repository_full_name,
                pipeline_id=pipeline_id,
                content=chunk_text,
            )
            processed.append(
                ProcessedChunk(
                    content_hash=content_hash,
                    source_type=source_type,
                    user_id=user_id,
                    repository_id=repository_id,
                    repository_full_name=repository_full_name,
                    pipeline_id=pipeline_id,
                    job_name=job_name,
                    error_type=error_type,
                    content=chunk_text,
                    metadata_json=meta,
                )
            )
        return processed

    def build_builtin_doc_chunks(self) -> list[ProcessedChunk]:
        """Return public CI/CD documentation chunks for baseline RAG retrieval."""
        all_chunks: list[ProcessedChunk] = []
        for doc in BUILTIN_CICD_DOCS:
            all_chunks.extend(
                self.process_document(
                    raw_text=doc["content"],
                    source_type="cicd_docs",
                    user_id="public",
                    error_type=doc["error_type"],
                    extra_metadata={"title": doc["title"]},
                )
            )
        return all_chunks
