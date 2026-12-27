"""Health check endpoint."""

from datetime import datetime, timezone

from fastapi import APIRouter
from pydantic import BaseModel

from app.api.dependencies import SettingsDep
from app.core.security import HUMAN_APPROVAL_POLICY

router = APIRouter(tags=["Health"])


class HealthResponse(BaseModel):
    """Response schema for the health check endpoint."""

    status: str
    app_name: str
    version: str
    environment: str
    timestamp: datetime
    github_configured: bool
    llm_configured: bool
    llm_provider: str
    human_approval_policy: dict[str, object]


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Service health check",
    description="Returns service status, version, configuration readiness, and human-in-the-loop safety policy.",
)
async def health_check(settings: SettingsDep) -> HealthResponse:
    """Return current application health and non-sensitive readiness flags."""
    return HealthResponse(
        status="healthy",
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        timestamp=datetime.now(timezone.utc),
        github_configured=settings.has_github_token,
        llm_configured=settings.has_llm_credentials,
        llm_provider=settings.llm_provider,
        human_approval_policy=HUMAN_APPROVAL_POLICY,
    )
