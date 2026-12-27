"""AI failure analysis and history endpoints."""

from fastapi import APIRouter, HTTPException, Query, status

from app.api.dependencies import AnalysisServiceDep
from app.core.security import validate_repo_identifiers
from app.schemas.analysis import AnalysisHistoryResponse, AnalysisResponse
from app.services.github_service import GitHubServiceError

router = APIRouter(prefix="/analysis", tags=["AI Analysis"])


@router.post(
    "/{owner}/{repo}/{run_id}",
    response_model=AnalysisResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Analyze a workflow run failure",
)
async def analyze_workflow_run(
    owner: str,
    repo: str,
    run_id: int,
    analysis_service: AnalysisServiceDep,
) -> AnalysisResponse:
    """Fetch workflow run details & logs, run AI/fallback diagnosis, and persist the result."""
    clean_owner, clean_repo = validate_repo_identifiers(owner, repo)
    try:
        return await analysis_service.analyze_workflow_run(clean_owner, clean_repo, run_id)
    except GitHubServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get(
    "/{owner}/{repo}/history",
    response_model=AnalysisHistoryResponse,
    summary="Get repository analysis history",
)
async def get_analysis_history(
    owner: str,
    repo: str,
    analysis_service: AnalysisServiceDep,
    page: int = Query(default=1, ge=1, le=100),
    per_page: int = Query(default=20, ge=1, le=100),
) -> AnalysisHistoryResponse:
    """Return paginated failure analysis history for a repository."""
    clean_owner, clean_repo = validate_repo_identifiers(owner, repo)
    return await analysis_service.get_analysis_history(
        clean_owner, clean_repo, page=page, per_page=per_page
    )


@router.get(
    "/{analysis_id}",
    response_model=AnalysisResponse,
    summary="Get analysis by ID",
)
async def get_analysis_by_id(
    analysis_id: int,
    analysis_service: AnalysisServiceDep,
) -> AnalysisResponse:
    """Retrieve a previously stored failure analysis by ID."""
    return await analysis_service.get_analysis_by_id(analysis_id)
