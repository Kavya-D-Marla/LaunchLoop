"""Shared FastAPI dependencies."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.error_analyzer import ErrorAnalyzer
from app.ai.llm_client import create_llm_client
from app.core.config import Settings, get_settings
from app.database.connection import get_db_session
from app.services.analysis_service import AnalysisService
from app.services.github_service import GitHubService
from app.services.log_service import LogProcessingService
from app.services.workflow_service import WorkflowService

SettingsDep = Annotated[Settings, Depends(get_settings)]
DbSessionDep = Annotated[AsyncSession, Depends(get_db_session)]


def get_github_service(settings: SettingsDep) -> GitHubService:
    """Provide a GitHubService instance configured from settings."""
    return GitHubService(settings=settings)


GitHubServiceDep = Annotated[GitHubService, Depends(get_github_service)]


def get_log_service(settings: SettingsDep) -> LogProcessingService:
    """Provide a LogProcessingService instance."""
    return LogProcessingService(settings=settings)


def get_workflow_service(
    github_service: GitHubServiceDep,
    log_service: Annotated[LogProcessingService, Depends(get_log_service)],
) -> WorkflowService:
    """Provide a WorkflowService instance."""
    return WorkflowService(github_service=github_service, log_service=log_service)


WorkflowServiceDep = Annotated[WorkflowService, Depends(get_workflow_service)]


def get_error_analyzer(settings: SettingsDep) -> ErrorAnalyzer:
    """Provide an ErrorAnalyzer configured with the active LLM provider (if any)."""
    llm_client = create_llm_client(settings=settings)
    return ErrorAnalyzer(settings=settings, llm_client=llm_client)


ErrorAnalyzerDep = Annotated[ErrorAnalyzer, Depends(get_error_analyzer)]


def get_analysis_service(
    github_service: GitHubServiceDep,
    workflow_service: WorkflowServiceDep,
    error_analyzer: ErrorAnalyzerDep,
    db: DbSessionDep,
) -> AnalysisService:
    """Provide an AnalysisService instance."""
    return AnalysisService(
        github_service=github_service,
        workflow_service=workflow_service,
        error_analyzer=error_analyzer,
        db=db,
    )


AnalysisServiceDep = Annotated[AnalysisService, Depends(get_analysis_service)]
