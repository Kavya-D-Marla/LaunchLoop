"""Workflow monitoring and log extraction endpoints."""

from fastapi import APIRouter, HTTPException, Query

from app.api.dependencies import WorkflowServiceDep
from app.core.security import validate_repo_identifiers
from app.schemas.workflow import (
    WorkflowListResponse,
    WorkflowLogResponse,
    WorkflowRunDetail,
    WorkflowRunListResponse,
)
from app.services.github_service import GitHubServiceError

router = APIRouter(prefix="/workflows", tags=["Workflows"])


@router.get(
    "/{owner}/{repo}",
    response_model=WorkflowListResponse,
    summary="List repository workflows",
)
async def list_workflows(
    owner: str,
    repo: str,
    workflow_service: WorkflowServiceDep,
    page: int = Query(default=1, ge=1, le=100),
    per_page: int = Query(default=30, ge=1, le=100),
) -> WorkflowListResponse:
    """List GitHub Actions workflow files for a repository."""
    clean_owner, clean_repo = validate_repo_identifiers(owner, repo)
    try:
        return await workflow_service.list_workflows(
            clean_owner, clean_repo, page=page, per_page=per_page
        )
    except GitHubServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get(
    "/{owner}/{repo}/runs",
    response_model=WorkflowRunListResponse,
    summary="List workflow runs",
)
async def list_workflow_runs(
    owner: str,
    repo: str,
    workflow_service: WorkflowServiceDep,
    page: int = Query(default=1, ge=1, le=100),
    per_page: int = Query(default=20, ge=1, le=100),
    branch: str | None = Query(default=None, description="Filter by branch name"),
    status_filter: str | None = Query(
        default=None, alias="status", description="Filter by GitHub workflow run status"
    ),
) -> WorkflowRunListResponse:
    """Fetch and classify GitHub Actions workflow runs for a repository."""
    clean_owner, clean_repo = validate_repo_identifiers(owner, repo)
    try:
        return await workflow_service.list_workflow_runs(
            clean_owner,
            clean_repo,
            page=page,
            per_page=per_page,
            branch=branch,
            status_filter=status_filter,
        )
    except GitHubServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get(
    "/{owner}/{repo}/runs/{run_id}",
    response_model=WorkflowRunDetail,
    summary="Get workflow run details",
)
async def get_workflow_run(
    owner: str,
    repo: str,
    run_id: int,
    workflow_service: WorkflowServiceDep,
) -> WorkflowRunDetail:
    """Fetch workflow run metadata along with failed job and step breakdown."""
    clean_owner, clean_repo = validate_repo_identifiers(owner, repo)
    try:
        return await workflow_service.get_workflow_run_detail(clean_owner, clean_repo, run_id)
    except GitHubServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get(
    "/{owner}/{repo}/runs/{run_id}/logs",
    response_model=WorkflowLogResponse,
    summary="Extract errors from workflow run logs",
)
async def get_workflow_run_logs(
    owner: str,
    repo: str,
    run_id: int,
    workflow_service: WorkflowServiceDep,
) -> WorkflowLogResponse:
    """Download, sanitize, and extract error patterns from workflow run logs."""
    clean_owner, clean_repo = validate_repo_identifiers(owner, repo)
    try:
        return await workflow_service.get_workflow_run_logs(clean_owner, clean_repo, run_id)
    except GitHubServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
