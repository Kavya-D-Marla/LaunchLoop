"""GitHub repository integration endpoints."""

from fastapi import APIRouter, HTTPException, Query

from app.api.dependencies import GitHubServiceDep
from app.core.security import validate_repo_identifiers
from app.schemas.github import GitHubRepositoryDetail, GitHubRepositoryListResponse
from app.services.github_service import GitHubServiceError

router = APIRouter(prefix="/github", tags=["GitHub"])


@router.get(
    "/repositories",
    response_model=GitHubRepositoryListResponse,
    summary="List authenticated user's GitHub repositories",
)
async def list_repositories(
    github_service: GitHubServiceDep,
    page: int = Query(default=1, ge=1, le=100, description="Page number (1-indexed)"),
    per_page: int = Query(default=30, ge=1, le=100, description="Items per page"),
) -> GitHubRepositoryListResponse:
    """Fetch repositories accessible via the configured GitHub token."""
    try:
        return await github_service.list_repositories(page=page, per_page=per_page)
    except GitHubServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get(
    "/repositories/{owner}/{repo}",
    response_model=GitHubRepositoryDetail,
    summary="Get repository details",
)
async def get_repository(
    owner: str,
    repo: str,
    github_service: GitHubServiceDep,
) -> GitHubRepositoryDetail:
    """Fetch detailed information for a specific owner/repository."""
    clean_owner, clean_repo = validate_repo_identifiers(owner, repo)
    try:
        return await github_service.get_repository(clean_owner, clean_repo)
    except GitHubServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
