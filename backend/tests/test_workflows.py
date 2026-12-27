"""Tests for workflow monitoring, failure detection, and log extraction."""

import io
import zipfile

import httpx
import pytest

from app.api.dependencies import get_github_service
from app.core.config import Settings
from app.services.github_service import GitHubService
from app.services.log_service import LogProcessingService


def _build_zip_bytes(files: dict[str, str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, content in files.items():
            zf.writestr(name, content)
    return buffer.getvalue()


def _test_settings() -> Settings:
    return Settings(
        environment="test",
        github_token="ghp_testtoken12345678901234567890",
        llm_provider="none",
    )


@pytest.mark.asyncio
async def test_list_workflows_and_runs_classification(app, client):
    """GET /api/workflows/{owner}/{repo}/runs classifies failed, success, cancelled, and running runs."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/actions/workflows"):
            return httpx.Response(
                200,
                json={
                    "total_count": 1,
                    "workflows": [
                        {
                            "id": 1,
                            "name": "CI",
                            "path": ".github/workflows/ci.yml",
                            "state": "active",
                            "html_url": "https://github.com/o/r/actions/workflows/ci.yml",
                        }
                    ],
                },
            )
        if request.url.path.endswith("/actions/runs"):
            return httpx.Response(
                200,
                json={
                    "total_count": 4,
                    "workflow_runs": [
                        {
                            "id": 1001,
                            "workflow_id": 1,
                            "name": "CI",
                            "run_number": 10,
                            "head_branch": "main",
                            "head_sha": "abc1234",
                            "head_commit": {"message": "Break import\n\nDetails"},
                            "status": "completed",
                            "conclusion": "failure",
                            "html_url": "https://github.com/o/r/actions/runs/1001",
                            "run_started_at": "2026-12-25T10:00:00Z",
                            "updated_at": "2026-12-25T10:01:30Z",
                        },
                        {
                            "id": 1002,
                            "workflow_id": 1,
                            "name": "CI",
                            "run_number": 11,
                            "head_branch": "main",
                            "head_sha": "def5678",
                            "status": "completed",
                            "conclusion": "success",
                            "html_url": "https://github.com/o/r/actions/runs/1002",
                        },
                        {
                            "id": 1003,
                            "workflow_id": 1,
                            "name": "CI",
                            "run_number": 12,
                            "head_branch": "feat",
                            "head_sha": "ghi9012",
                            "status": "completed",
                            "conclusion": "cancelled",
                            "html_url": "https://github.com/o/r/actions/runs/1003",
                        },
                        {
                            "id": 1004,
                            "workflow_id": 1,
                            "name": "CI",
                            "run_number": 13,
                            "head_branch": "feat",
                            "head_sha": "jkl3456",
                            "status": "in_progress",
                            "conclusion": None,
                            "html_url": "https://github.com/o/r/actions/runs/1004",
                        },
                    ],
                },
            )
        return httpx.Response(404)

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    app.dependency_overrides[get_github_service] = lambda: GitHubService(
        settings=_test_settings(),
        http_client=mock_client,
    )

    wf_res = await client.get("/api/workflows/octocat/hello-world")
    assert wf_res.status_code == 200
    assert wf_res.json()["items"][0]["name"] == "CI"

    runs_res = await client.get("/api/workflows/octocat/hello-world/runs")
    await mock_client.aclose()

    assert runs_res.status_code == 200
    items = runs_res.json()["items"]
    assert len(items) == 4
    assert items[0]["outcome_category"] == "failed"
    assert items[0]["is_failed"] is True
    assert items[0]["duration_seconds"] == 90.0
    assert items[0]["commit_message"] == "Break import"
    assert items[1]["outcome_category"] == "success"
    assert items[2]["outcome_category"] == "cancelled"
    assert items[3]["outcome_category"] == "in_progress"


@pytest.mark.asyncio
async def test_workflow_run_detail_identifies_failed_job_and_step(app, client):
    """GET /api/workflows/{owner}/{repo}/runs/{run_id} extracts failed jobs and steps."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/actions/runs/1001"):
            return httpx.Response(
                200,
                json={
                    "id": 1001,
                    "workflow_id": 1,
                    "name": "CI",
                    "head_branch": "backend",
                    "head_sha": "abc1234",
                    "status": "completed",
                    "conclusion": "failure",
                    "html_url": "https://github.com/o/r/actions/runs/1001",
                },
            )
        if request.url.path.endswith("/actions/runs/1001/jobs"):
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "id": 55,
                            "name": "pytest",
                            "status": "completed",
                            "conclusion": "failure",
                            "html_url": "https://github.com/o/r/actions/runs/1001/job/55",
                            "steps": [
                                {"name": "Checkout", "number": 1, "status": "completed", "conclusion": "success"},
                                {"name": "Run pytest", "number": 2, "status": "completed", "conclusion": "failure"},
                            ],
                        }
                    ]
                },
            )
        return httpx.Response(404)

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    app.dependency_overrides[get_github_service] = lambda: GitHubService(
        settings=_test_settings(),
        http_client=mock_client,
    )

    res = await client.get("/api/workflows/octocat/hello-world/runs/1001")
    await mock_client.aclose()

    assert res.status_code == 200
    data = res.json()
    assert len(data["failed_jobs"]) == 1
    assert data["failed_jobs"][0]["name"] == "pytest"
    assert data["failed_jobs"][0]["failed_steps"][0]["name"] == "Run pytest"


@pytest.mark.asyncio
async def test_workflow_logs_extraction_and_secret_redaction(app, client):
    """GET /api/workflows/{owner}/{repo}/runs/{run_id}/logs extracts errors and redacts secrets."""
    zip_bytes = _build_zip_bytes(
        {
            "1_test.txt": (
                "2026-12-25T10:00:01.000Z Collecting packages...\n"
                "2026-12-25T10:00:02.000Z GITHUB_TOKEN=ghp_secret1234567890123456789012345\n"
                "2026-12-25T10:00:03.000Z \x1b[31mModuleNotFoundError: No module named 'httpx'\x1b[0m\n"
                "2026-12-25T10:00:04.000Z Process completed with exit code 1.\n"
            )
        }
    )

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=zip_bytes)

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    app.dependency_overrides[get_github_service] = lambda: GitHubService(
        settings=_test_settings(),
        http_client=mock_client,
    )

    res = await client.get("/api/workflows/octocat/hello-world/runs/1001/logs")
    await mock_client.aclose()

    assert res.status_code == 200
    body = res.json()
    assert body["logs_available"] is True
    assert body["evidence_sufficient"] is True
    assert "Dependency Error" in body["detected_categories"]
    assert "ghp_secret1234567890" not in body["relevant_excerpt"]
    assert "[REDACTED" in body["relevant_excerpt"]


@pytest.mark.asyncio
async def test_workflow_logs_missing_handled_gracefully(app, client):
    """Missing GitHub log archive returns logs_available=False instead of crashing."""

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"message": "Not Found"})

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    app.dependency_overrides[get_github_service] = lambda: GitHubService(
        settings=_test_settings(),
        http_client=mock_client,
    )

    res = await client.get("/api/workflows/octocat/hello-world/runs/9999/logs")
    await mock_client.aclose()

    assert res.status_code == 200
    body = res.json()
    assert body["logs_available"] is False
    assert body["evidence_sufficient"] is False


def test_log_service_insufficient_evidence_when_no_error_patterns():
    """LogProcessingService marks evidence_sufficient=False when no errors match."""
    service = LogProcessingService(settings=_test_settings())
    zip_bytes = _build_zip_bytes({"1_build.txt": "Step 1: Echo hello\nDone.\n"})
    result = service.process_log_archive(123, zip_bytes)
    assert result.logs_available is True
    assert result.evidence_sufficient is False
    assert result.extracted_errors == []
