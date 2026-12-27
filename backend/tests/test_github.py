"""Tests for GitHub authentication and repository integration."""

import httpx
import pytest

from app.api.dependencies import get_github_service
from app.core.config import Settings
from app.services.github_service import GitHubService


def _settings_with_token(token: str | None = "ghp_testtoken12345678901234567890") -> Settings:
    return Settings(
        environment="test",
        github_token=token,
        llm_provider="none",
    )


@pytest.mark.asyncio
async def test_missing_github_token_returns_401(app, client):
    """Requests fail with 401 when GITHUB_TOKEN is not configured."""
    app.dependency_overrides[get_github_service] = lambda: GitHubService(
        settings=_settings_with_token(None)
    )
    response = await client.get("/api/github/repositories")
    assert response.status_code == 401
    assert "GITHUB_TOKEN" in response.json()["detail"]


@pytest.mark.asyncio
async def test_invalid_github_token_returns_401(app, client):
    """GitHub 401 response maps to 401 without exposing the token."""
    secret_token = "ghp_supersecret12345678901234567890"

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"message": "Bad credentials"})

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    app.dependency_overrides[get_github_service] = lambda: GitHubService(
        settings=_settings_with_token(secret_token),
        http_client=mock_client,
    )

    response = await client.get("/api/github/repositories")
    await mock_client.aclose()

    assert response.status_code == 401
    assert secret_token not in response.text


@pytest.mark.asyncio
async def test_list_repositories_success(app, client):
    """GET /api/github/repositories returns mapped repository summaries."""

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/user/repos"
        assert request.headers["Authorization"].startswith("Bearer ")
        return httpx.Response(
            200,
            json=[
                {
                    "id": 101,
                    "name": "LaunchLoop",
                    "full_name": "Kavya-D-Marla/LaunchLoop",
                    "owner": {"login": "Kavya-D-Marla"},
                    "private": False,
                    "default_branch": "main",
                    "html_url": "https://github.com/Kavya-D-Marla/LaunchLoop",
                    "description": "AI CI/CD debugger",
                    "language": "Python",
                    "updated_at": "2026-12-25T10:00:00Z",
                }
            ],
        )

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    app.dependency_overrides[get_github_service] = lambda: GitHubService(
        settings=_settings_with_token(),
        http_client=mock_client,
    )

    response = await client.get("/api/github/repositories?page=1&per_page=10")
    await mock_client.aclose()

    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 1
    assert body["items"][0]["full_name"] == "Kavya-D-Marla/LaunchLoop"
    assert body["items"][0]["owner"] == "Kavya-D-Marla"


@pytest.mark.asyncio
async def test_get_repository_detail_success(app, client):
    """GET /api/github/repositories/{owner}/{repo} returns repository detail."""

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/repos/octocat/hello-world"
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
                "description": "Demo repo",
                "language": "Python",
                "visibility": "public",
                "open_issues_count": 3,
                "forks_count": 5,
                "stargazers_count": 42,
                "topics": ["ci", "fastapi"],
            },
        )

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    app.dependency_overrides[get_github_service] = lambda: GitHubService(
        settings=_settings_with_token(),
        http_client=mock_client,
    )

    response = await client.get("/api/github/repositories/octocat/hello-world")
    await mock_client.aclose()

    assert response.status_code == 200
    data = response.json()
    assert data["full_name"] == "octocat/hello-world"
    assert data["stargazers_count"] == 42
    assert data["topics"] == ["ci", "fastapi"]


@pytest.mark.asyncio
async def test_get_repository_not_found_and_rate_limit(app, client):
    """404 and rate-limit 403 responses map to 404 and 429."""

    def handler_404(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"message": "Not Found"})

    mock_404 = httpx.AsyncClient(transport=httpx.MockTransport(handler_404))
    app.dependency_overrides[get_github_service] = lambda: GitHubService(
        settings=_settings_with_token(),
        http_client=mock_404,
    )
    res_404 = await client.get("/api/github/repositories/octocat/missing")
    await mock_404.aclose()
    assert res_404.status_code == 404

    def handler_rate_limit(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            403,
            headers={"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1766700000"},
            json={"message": "API rate limit exceeded"},
        )

    mock_rl = httpx.AsyncClient(transport=httpx.MockTransport(handler_rate_limit))
    app.dependency_overrides[get_github_service] = lambda: GitHubService(
        settings=_settings_with_token(),
        http_client=mock_rl,
    )
    res_rl = await client.get("/api/github/repositories/octocat/hello-world")
    await mock_rl.aclose()
    assert res_rl.status_code == 429


@pytest.mark.asyncio
async def test_invalid_repository_identifier_returns_422(client):
    """Invalid GitHub owner/repo identifiers are rejected with 422."""
    response = await client.get("/api/github/repositories/-invalid-owner/repo")
    assert response.status_code == 422
