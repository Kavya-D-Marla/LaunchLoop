"""Tests for AI failure analysis, fallback behavior, ORM models, and API endpoints."""

from datetime import datetime, timezone
import io
import json
import zipfile

import httpx
import pytest

from app.ai.error_analyzer import ErrorAnalyzer
from app.ai.llm_client import GeminiLLMClient
from app.api.dependencies import get_error_analyzer, get_github_service
from app.core.config import Settings
from app.database.connection import get_db_session
from app.models.analysis import FailureAnalysis
from app.models.repository import Repository
from app.models.workflow import WorkflowRun
from app.services.github_service import GitHubService


def _build_zip_bytes(files: dict[str, str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, content in files.items():
            zf.writestr(name, content)
    return buffer.getvalue()


def _test_settings(
    *,
    llm_provider: str = "gemini",
    gemini_key: str | None = "AIzaTestKey12345678901234567890123456",
) -> Settings:
    return Settings(
        environment="test",
        github_token="ghp_testtoken12345678901234567890",
        llm_provider=llm_provider,  # type: ignore[arg-type]
        gemini_api_key=gemini_key,
    )


def _github_mock_transport() -> httpx.MockTransport:
    zip_bytes = _build_zip_bytes(
        {
            "1_pytest.txt": (
                "2026-12-25T10:00:01Z Collecting dependencies\n"
                "2026-12-25T10:00:02Z ModuleNotFoundError: No module named 'pydantic_settings'\n"
                "2026-12-25T10:00:03Z Process completed with exit code 1.\n"
            )
        }
    )

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/repos/octocat/hello-world":
            return httpx.Response(
                200,
                json={
                    "id": 202,
                    "name": "hello-world",
                    "full_name": "octocat/hello-world",
                    "owner": {"login": "octocat"},
                    "private": False,
                    "default_branch": "main",
                    "html_url": "https://github.com/octocat/hello-world",
                },
            )
        if path == "/repos/octocat/hello-world/actions/runs/5001":
            return httpx.Response(
                200,
                json={
                    "id": 5001,
                    "workflow_id": 1,
                    "name": "Backend CI",
                    "run_number": 42,
                    "head_branch": "backend",
                    "head_sha": "deadbeef1234",
                    "head_commit": {"message": "Add config module"},
                    "status": "completed",
                    "conclusion": "failure",
                    "html_url": "https://github.com/octocat/hello-world/actions/runs/5001",
                },
            )
        if path == "/repos/octocat/hello-world/actions/runs/5001/jobs":
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "id": 99,
                            "name": "test",
                            "status": "completed",
                            "conclusion": "failure",
                            "steps": [
                                {
                                    "name": "Run pytest",
                                    "number": 3,
                                    "status": "completed",
                                    "conclusion": "failure",
                                }
                            ],
                        }
                    ]
                },
            )
        if path == "/repos/octocat/hello-world/actions/runs/5001/logs":
            return httpx.Response(200, content=zip_bytes)
        return httpx.Response(404)

    return httpx.MockTransport(handler)


class _ScalarResult:
    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        return self._value

    def scalar_one(self):
        return self._value

    def first(self):
        return self._value

    def all(self):
        return self._value


class InMemoryAsyncSession:
    """Lightweight async session double for ORM persistence tests when SQLite DLLs are unavailable."""

    def __init__(self) -> None:
        self.repositories: list[Repository] = []
        self.workflow_runs: list[WorkflowRun] = []
        self.analyses: list[FailureAnalysis] = []
        self._seq = {"repo": 0, "run": 0, "analysis": 0}
        self._pending: list[object] = []

    def add(self, obj: object) -> None:
        self._pending.append(obj)

    async def flush(self) -> None:
        for obj in self._pending:
            if isinstance(obj, Repository):
                if obj.id is None:
                    self._seq["repo"] += 1
                    obj.id = self._seq["repo"]
                if obj not in self.repositories:
                    self.repositories.append(obj)
            elif isinstance(obj, WorkflowRun):
                if obj.id is None:
                    self._seq["run"] += 1
                    obj.id = self._seq["run"]
                if obj not in self.workflow_runs:
                    self.workflow_runs.append(obj)
            elif isinstance(obj, FailureAnalysis):
                if obj.id is None:
                    self._seq["analysis"] += 1
                    obj.id = self._seq["analysis"]
                if obj.created_at is None:
                    obj.created_at = datetime.now(timezone.utc)
                if obj not in self.analyses:
                    self.analyses.append(obj)
        self._pending.clear()

    async def commit(self) -> None:
        await self.flush()

    async def refresh(self, _obj: object) -> None:
        return None

    async def execute(self, stmt):
        sql = str(stmt)
        if "count(" in sql.lower() and "failure_analyses" in sql:
            return _ScalarResult(len(self.analyses))
        if "FROM repositories" in sql and "JOIN" not in sql:
            return _ScalarResult(self.repositories[0] if self.repositories else None)
        if "FROM workflow_runs" in sql and "JOIN" not in sql:
            return _ScalarResult(self.workflow_runs[0] if self.workflow_runs else None)
        if "FROM failure_analyses" in sql and "WHERE failure_analyses.id" in sql:
            if not self.analyses:
                return _ScalarResult(None)
            # Check bound parameter value if compiled
            compiled = stmt.compile()
            target_id = next(iter(compiled.params.values()), None)
            for rec in self.analyses:
                if rec.id == target_id:
                    repo = next(r for r in self.repositories if r.id == rec.repository_id)
                    wf = next(w for w in self.workflow_runs if w.id == rec.workflow_run_id)
                    return _ScalarResult((rec, repo, wf))
            return _ScalarResult(None)
        if "FROM failure_analyses" in sql:
            rows = []
            for rec in reversed(self.analyses):
                wf = next(w for w in self.workflow_runs if w.id == rec.workflow_run_id)
                rows.append((rec, wf))
            return _ScalarResult(rows)
        return _ScalarResult(None)


@pytest.fixture
def memory_db():
    return InMemoryAsyncSession()


@pytest.mark.asyncio
async def test_analyze_workflow_run_with_mocked_gemini_and_persistence(app, client, memory_db):
    """POST /api/analysis/{owner}/{repo}/{run_id} runs AI diagnosis and persists it."""
    gh_client = httpx.AsyncClient(transport=_github_mock_transport())
    settings = _test_settings()

    ai_payload = {
        "error_category": "Dependency Error",
        "root_cause": "The package 'pydantic_settings' is missing from requirements.txt.",
        "severity": "high",
        "confidence": 0.94,
        "affected_component": "requirements.txt",
        "explanation": "Pytest failed during import because pydantic-settings is not installed.",
        "suggested_fixes": [
            {
                "title": "Add pydantic-settings to requirements.txt",
                "description": "Declare pydantic-settings in backend/requirements.txt.",
                "steps": ["Add `pydantic-settings>=2.6.0` to requirements.txt", "Re-run CI"],
                "risk_level": "low",
            }
        ],
        "prevention_tips": ["Run pip check and pytest in a clean virtualenv before pushing."],
    }

    def gemini_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": json.dumps(ai_payload)}]}}]},
        )

    llm_http = httpx.AsyncClient(transport=httpx.MockTransport(gemini_handler))
    gemini_client = GeminiLLMClient(settings=settings, http_client=llm_http)

    async def override_db():
        yield memory_db

    app.dependency_overrides[get_db_session] = override_db
    app.dependency_overrides[get_github_service] = lambda: GitHubService(
        settings=settings, http_client=gh_client
    )
    app.dependency_overrides[get_error_analyzer] = lambda: ErrorAnalyzer(
        settings=settings, llm_client=gemini_client
    )

    post_res = await client.post("/api/analysis/octocat/hello-world/5001")
    await gh_client.aclose()
    await llm_http.aclose()

    assert post_res.status_code == 201
    data = post_res.json()
    assert data["analysis_id"] == 1
    assert data["analysis_source"] == "ai"
    assert data["provider"] == "gemini"
    assert data["human_approval_required"] is True
    assert data["evidence_sufficient"] is True
    assert data["analysis"]["error_category"] == "Dependency Error"
    assert data["analysis"]["confidence"] == 0.94

    # Verify GET by ID
    get_res = await client.get("/api/analysis/1")
    assert get_res.status_code == 200
    assert get_res.json()["analysis_id"] == 1

    # Verify GET history
    hist_res = await client.get("/api/analysis/octocat/hello-world/history")
    assert hist_res.status_code == 200
    hist = hist_res.json()
    assert hist["total_count"] == 1
    assert hist["items"][0]["run_id"] == 5001


@pytest.mark.asyncio
async def test_analyze_falls_back_to_rule_based_on_invalid_llm_output(app, client, memory_db):
    """Invalid LLM JSON triggers rule-based fallback and labels analysis_source accordingly."""
    gh_client = httpx.AsyncClient(transport=_github_mock_transport())
    settings = _test_settings()

    def bad_gemini_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": "NOT VALID JSON"}]}}]},
        )

    llm_http = httpx.AsyncClient(transport=httpx.MockTransport(bad_gemini_handler))
    gemini_client = GeminiLLMClient(settings=settings, http_client=llm_http)

    async def override_db():
        yield memory_db

    app.dependency_overrides[get_db_session] = override_db
    app.dependency_overrides[get_github_service] = lambda: GitHubService(
        settings=settings, http_client=gh_client
    )
    app.dependency_overrides[get_error_analyzer] = lambda: ErrorAnalyzer(
        settings=settings, llm_client=gemini_client
    )

    res = await client.post("/api/analysis/octocat/hello-world/5001")
    await gh_client.aclose()
    await llm_http.aclose()

    assert res.status_code == 201
    body = res.json()
    assert body["analysis_source"] == "rule_based_fallback"
    assert body["provider"] == "rule_based"
    assert body["analysis"]["error_category"] == "Dependency Error"
    assert "Rule-based fallback" in body["analysis"]["root_cause"]


@pytest.mark.asyncio
async def test_get_nonexistent_analysis_returns_404(app, client, memory_db):
    """GET /api/analysis/{analysis_id} returns 404 when record does not exist."""

    async def override_db():
        yield memory_db

    app.dependency_overrides[get_db_session] = override_db
    res = await client.get("/api/analysis/99999")
    assert res.status_code == 404


def test_orm_models_metadata_and_constraints():
    """Verify SQLAlchemy ORM tables, relationships, and absence of token columns."""
    assert Repository.__tablename__ == "repositories"
    assert WorkflowRun.__tablename__ == "workflow_runs"
    assert FailureAnalysis.__tablename__ == "failure_analyses"
    repo_cols = set(Repository.__table__.columns.keys())
    assert "github_token" not in repo_cols
    assert "access_token" not in repo_cols
