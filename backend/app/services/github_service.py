"""GitHub REST API integration service."""

from typing import Any

import httpx
from fastapi import status

from app.core.config import Settings
from app.core.logging import get_logger
from app.core.security import redact_secrets, validate_repo_identifiers
from app.schemas.github import (
    GitHubRepositoryDetail,
    GitHubRepositoryListResponse,
    GitHubRepositorySummary,
)

logger = get_logger(__name__)


class GitHubServiceError(Exception):
    """Base exception for GitHub API integration errors."""

    def __init__(self, message: str, status_code: int = status.HTTP_502_BAD_GATEWAY) -> None:
        super().__init__(redact_secrets(message))
        self.message = redact_secrets(message)
        self.status_code = status_code


class GitHubAuthError(GitHubServiceError):
    """Raised when GitHub token is missing or rejected."""

    def __init__(self, message: str = "GitHub authentication failed or token is missing.") -> None:
        super().__init__(message, status_code=status.HTTP_401_UNAUTHORIZED)


class GitHubPermissionError(GitHubServiceError):
    """Raised when the token lacks required GitHub permissions."""

    def __init__(self, message: str = "Insufficient GitHub permissions for this resource.") -> None:
        super().__init__(message, status_code=status.HTTP_403_FORBIDDEN)


class GitHubRateLimitError(GitHubServiceError):
    """Raised when GitHub API rate limit is exceeded."""

    def __init__(self, message: str = "GitHub API rate limit exceeded. Please retry later.") -> None:
        super().__init__(message, status_code=status.HTTP_429_TOO_MANY_REQUESTS)


class GitHubNotFoundError(GitHubServiceError):
    """Raised when a GitHub repository, workflow, run, or log archive is not found."""

    def __init__(self, message: str = "Requested GitHub resource was not found.") -> None:
        super().__init__(message, status_code=status.HTTP_404_NOT_FOUND)


class GitHubUpstreamError(GitHubServiceError):
    """Raised on GitHub upstream 5xx or network/timeout failures."""

    def __init__(self, message: str = "GitHub API request failed.") -> None:
        super().__init__(message, status_code=status.HTTP_502_BAD_GATEWAY)


class GitHubService:
    """Async client wrapper for GitHub REST API v3."""

    def __init__(
        self,
        settings: Settings,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings
        self._external_client = http_client

    def _get_token(self) -> str:
        if not self._settings.has_github_token or self._settings.github_token is None:
            raise GitHubAuthError(
                "GITHUB_TOKEN is not configured. Set GITHUB_TOKEN in your environment."
            )
        return self._settings.github_token.get_secret_value().strip()

    def _build_headers(self) -> dict[str, str]:
        token = self._get_token()
        return {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": f"{self._settings.app_name}/{self._settings.app_version}",
        }

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        follow_redirects: bool = True,
    ) -> httpx.Response:
        headers = self._build_headers()
        url = f"{self._settings.github_api_base_url}{path}"

        try:
            if self._external_client is not None:
                response = await self._external_client.request(
                    method,
                    url,
                    headers=headers,
                    params=params,
                    follow_redirects=follow_redirects,
                )
            else:
                async with httpx.AsyncClient(
                    timeout=self._settings.github_timeout_seconds,
                    follow_redirects=follow_redirects,
                ) as client:
                    response = await client.request(
                        method,
                        url,
                        headers=headers,
                        params=params,
                    )
        except httpx.TimeoutException as exc:
            logger.warning("GitHub API timeout on %s %s", method, path)
            raise GitHubUpstreamError("GitHub API request timed out.") from exc
        except httpx.RequestError as exc:
            logger.warning("GitHub API network error on %s %s: %s", method, path, type(exc).__name__)
            raise GitHubUpstreamError("Unable to reach GitHub API.") from exc

        self._raise_for_status(response, path)
        return response

    @staticmethod
    def _raise_for_status(response: httpx.Response, path: str) -> None:
        if response.status_code < 400:
            return

        if response.status_code == status.HTTP_401_UNAUTHORIZED:
            raise GitHubAuthError("GitHub rejected the configured access token.")

        if response.status_code == status.HTTP_403_FORBIDDEN:
            remaining = response.headers.get("X-RateLimit-Remaining")
            if remaining == "0":
                reset_ts = response.headers.get("X-RateLimit-Reset")
                msg = "GitHub API rate limit exceeded."
                if reset_ts:
                    msg = f"GitHub API rate limit exceeded (resets at epoch {reset_ts})."
                raise GitHubRateLimitError(msg)
            raise GitHubPermissionError("GitHub token lacks permission to access this resource.")

        if response.status_code == status.HTTP_404_NOT_FOUND:
            raise GitHubNotFoundError(f"GitHub resource not found for path '{path}'.")

        if response.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
            raise GitHubRateLimitError("GitHub API rate limit exceeded.")

        if response.status_code == status.HTTP_410_GONE:
            raise GitHubNotFoundError("Requested GitHub resource or log archive has expired.")

        logger.warning("GitHub API returned unexpected status %s for %s", response.status_code, path)
        raise GitHubUpstreamError(f"GitHub API error (status {response.status_code}).")

    @staticmethod
    def _map_repo_summary(payload: dict[str, Any]) -> GitHubRepositorySummary:
        owner_data = payload.get("owner") or {}
        return GitHubRepositorySummary(
            id=payload["id"],
            name=payload["name"],
            full_name=payload["full_name"],
            owner=owner_data.get("login", ""),
            private=bool(payload.get("private", False)),
            default_branch=payload.get("default_branch", "main"),
            html_url=payload["html_url"],
            description=payload.get("description"),
            language=payload.get("language"),
            updated_at=payload.get("updated_at"),
        )

    async def list_repositories(
        self,
        *,
        page: int = 1,
        per_page: int = 30,
        sort: str = "updated",
    ) -> GitHubRepositoryListResponse:
        """Fetch repositories accessible to the authenticated GitHub user."""
        response = await self._request(
            "GET",
            "/user/repos",
            params={"page": page, "per_page": per_page, "sort": sort},
        )
        raw_items = response.json()
        items = [self._map_repo_summary(item) for item in raw_items]
        return GitHubRepositoryListResponse(
            items=items,
            page=page,
            per_page=per_page,
            count=len(items),
        )

    async def get_repository(self, owner: str, repo: str) -> GitHubRepositoryDetail:
        """Fetch detailed metadata for a specific GitHub repository."""
        clean_owner, clean_repo = validate_repo_identifiers(owner, repo)
        response = await self._request("GET", f"/repos/{clean_owner}/{clean_repo}")
        payload = response.json()
        summary = self._map_repo_summary(payload)
        return GitHubRepositoryDetail(
            **summary.model_dump(),
            visibility=payload.get("visibility"),
            open_issues_count=payload.get("open_issues_count", 0),
            forks_count=payload.get("forks_count", 0),
            stargazers_count=payload.get("stargazers_count", 0),
            topics=payload.get("topics") or [],
            created_at=payload.get("created_at"),
            pushed_at=payload.get("pushed_at"),
        )

    async def list_workflows(
        self,
        owner: str,
        repo: str,
        *,
        page: int = 1,
        per_page: int = 30,
    ) -> dict[str, Any]:
        """Fetch GitHub Actions workflow definitions for a repository."""
        clean_owner, clean_repo = validate_repo_identifiers(owner, repo)
        response = await self._request(
            "GET",
            f"/repos/{clean_owner}/{clean_repo}/actions/workflows",
            params={"page": page, "per_page": per_page},
        )
        return response.json()

    async def list_workflow_runs(
        self,
        owner: str,
        repo: str,
        *,
        page: int = 1,
        per_page: int = 20,
        branch: str | None = None,
        status_filter: str | None = None,
    ) -> dict[str, Any]:
        """Fetch GitHub Actions workflow runs for a repository."""
        clean_owner, clean_repo = validate_repo_identifiers(owner, repo)
        params: dict[str, Any] = {"page": page, "per_page": per_page}
        if branch:
            params["branch"] = branch
        if status_filter:
            params["status"] = status_filter
        response = await self._request(
            "GET",
            f"/repos/{clean_owner}/{clean_repo}/actions/runs",
            params=params,
        )
        return response.json()

    async def get_workflow_run(self, owner: str, repo: str, run_id: int) -> dict[str, Any]:
        """Fetch details for a specific workflow run."""
        clean_owner, clean_repo = validate_repo_identifiers(owner, repo)
        response = await self._request(
            "GET",
            f"/repos/{clean_owner}/{clean_repo}/actions/runs/{run_id}",
        )
        return response.json()

    async def list_workflow_run_jobs(self, owner: str, repo: str, run_id: int) -> dict[str, Any]:
        """Fetch jobs and steps for a specific workflow run."""
        clean_owner, clean_repo = validate_repo_identifiers(owner, repo)
        response = await self._request(
            "GET",
            f"/repos/{clean_owner}/{clean_repo}/actions/runs/{run_id}/jobs",
            params={"per_page": 100},
        )
        return response.json()

    async def download_workflow_run_logs(self, owner: str, repo: str, run_id: int) -> bytes:
        """Download the raw ZIP archive of logs for a workflow run."""
        clean_owner, clean_repo = validate_repo_identifiers(owner, repo)
        response = await self._request(
            "GET",
            f"/repos/{clean_owner}/{clean_repo}/actions/runs/{run_id}/logs",
            follow_redirects=True,
        )
        if len(response.content) > self._settings.max_log_archive_bytes:
            raise GitHubServiceError(
                "Workflow log archive exceeds configured maximum size limit.",
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )
        return response.content
