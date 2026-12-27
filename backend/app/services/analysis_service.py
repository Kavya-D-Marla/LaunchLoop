"""Failure analysis orchestration and database persistence service."""

from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.error_analyzer import ErrorAnalyzer
from app.core.logging import get_logger
from app.core.security import validate_repo_identifiers
from app.models.analysis import FailureAnalysis
from app.models.repository import Repository
from app.models.workflow import WorkflowRun
from app.schemas.analysis import (
    AIAnalysisResult,
    AnalysisHistoryResponse,
    AnalysisResponse,
)
from app.services.github_service import GitHubService
from app.services.workflow_service import WorkflowService

logger = get_logger(__name__)


class AnalysisService:
    """Coordinates workflow log retrieval, AI diagnosis, and PostgreSQL persistence."""

    def __init__(
        self,
        *,
        github_service: GitHubService,
        workflow_service: WorkflowService,
        error_analyzer: ErrorAnalyzer,
        db: AsyncSession,
    ) -> None:
        self._github = github_service
        self._workflows = workflow_service
        self._analyzer = error_analyzer
        self._db = db

    async def _upsert_repository(self, owner: str, repo: str) -> Repository:
        full_name = f"{owner}/{repo}"
        stmt = select(Repository).where(Repository.full_name == full_name)
        existing = (await self._db.execute(stmt)).scalar_one_or_none()

        repo_detail = await self._github.get_repository(owner, repo)
        if existing is not None:
            existing.github_repo_id = repo_detail.id
            existing.default_branch = repo_detail.default_branch
            existing.html_url = repo_detail.html_url
            existing.description = repo_detail.description
            existing.is_private = repo_detail.private
            return existing

        new_repo = Repository(
            github_repo_id=repo_detail.id,
            owner=repo_detail.owner or owner,
            name=repo_detail.name or repo,
            full_name=repo_detail.full_name or full_name,
            default_branch=repo_detail.default_branch,
            html_url=repo_detail.html_url,
            description=repo_detail.description,
            is_private=repo_detail.private,
        )
        self._db.add(new_repo)
        await self._db.flush()
        return new_repo

    async def _upsert_workflow_run(
        self,
        repository: Repository,
        owner: str,
        repo: str,
        run_id: int,
    ) -> tuple[WorkflowRun, object]:
        run_detail = await self._workflows.get_workflow_run_detail(owner, repo, run_id)

        stmt = select(WorkflowRun).where(
            WorkflowRun.repository_id == repository.id,
            WorkflowRun.github_run_id == run_id,
        )
        existing = (await self._db.execute(stmt)).scalar_one_or_none()

        if existing is not None:
            existing.workflow_name = run_detail.workflow_name
            existing.run_number = run_detail.run_number
            existing.branch = run_detail.branch
            existing.commit_sha = run_detail.commit_sha
            existing.commit_message = run_detail.commit_message
            existing.status = run_detail.status
            existing.conclusion = run_detail.conclusion
            existing.outcome_category = run_detail.outcome_category
            existing.html_url = run_detail.html_url
            existing.run_started_at = run_detail.run_started_at
            existing.duration_seconds = run_detail.duration_seconds
            return existing, run_detail

        new_run = WorkflowRun(
            repository_id=repository.id,
            github_run_id=run_detail.run_id,
            workflow_name=run_detail.workflow_name,
            run_number=run_detail.run_number,
            branch=run_detail.branch,
            commit_sha=run_detail.commit_sha,
            commit_message=run_detail.commit_message,
            status=run_detail.status,
            conclusion=run_detail.conclusion,
            outcome_category=run_detail.outcome_category,
            html_url=run_detail.html_url,
            run_started_at=run_detail.run_started_at,
            duration_seconds=run_detail.duration_seconds,
        )
        self._db.add(new_run)
        await self._db.flush()
        return new_run, run_detail

    async def analyze_workflow_run(
        self,
        owner: str,
        repo: str,
        run_id: int,
    ) -> AnalysisResponse:
        """Analyze a workflow run's logs, persist the diagnosis, and return structured results."""
        clean_owner, clean_repo = validate_repo_identifiers(owner, repo)
        repository = await self._upsert_repository(clean_owner, clean_repo)
        workflow_run, run_detail = await self._upsert_workflow_run(
            repository, clean_owner, clean_repo, run_id
        )
        log_result = await self._workflows.get_workflow_run_logs(clean_owner, clean_repo, run_id)

        outcome = await self._analyzer.analyze(
            repository_full_name=repository.full_name,
            run_detail=run_detail,
            log_result=log_result,
        )

        error_summary = (
            "; ".join(f"{e.pattern_name}: {e.message}" for e in log_result.extracted_errors[:3])
            or log_result.message
            or "No specific error pattern extracted."
        )

        record = FailureAnalysis(
            repository_id=repository.id,
            workflow_run_id=workflow_run.id,
            github_run_id=run_id,
            error_category=outcome.result.error_category,
            root_cause=outcome.result.root_cause,
            severity=outcome.result.severity,
            confidence=outcome.result.confidence,
            affected_component=outcome.result.affected_component,
            error_summary=error_summary[:2000],
            analysis_source=outcome.analysis_source,
            provider=outcome.provider,
            model=outcome.model,
            evidence_sufficient=log_result.evidence_sufficient,
            human_approval_required=True,
            ai_result_json=outcome.result.model_dump(),
            created_at=datetime.now(timezone.utc),
        )
        self._db.add(record)
        await self._db.commit()
        await self._db.refresh(record)

        return AnalysisResponse(
            analysis_id=record.id,
            repository_full_name=repository.full_name,
            run_id=run_id,
            workflow_name=workflow_run.workflow_name,
            branch=workflow_run.branch,
            commit_sha=workflow_run.commit_sha,
            status=workflow_run.status,
            conclusion=workflow_run.conclusion,
            analysis_source=outcome.analysis_source,  # type: ignore[arg-type]
            provider=outcome.provider,
            model=outcome.model,
            evidence_sufficient=record.evidence_sufficient,
            human_approval_required=record.human_approval_required,
            analysis=outcome.result,
            created_at=record.created_at,
        )

    @staticmethod
    def _to_response(
        record: FailureAnalysis,
        repository: Repository,
        workflow_run: WorkflowRun,
    ) -> AnalysisResponse:
        return AnalysisResponse(
            analysis_id=record.id,
            repository_full_name=repository.full_name,
            run_id=record.github_run_id,
            workflow_name=workflow_run.workflow_name,
            branch=workflow_run.branch,
            commit_sha=workflow_run.commit_sha,
            status=workflow_run.status,
            conclusion=workflow_run.conclusion,
            analysis_source=record.analysis_source,  # type: ignore[arg-type]
            provider=record.provider,
            model=record.model,
            evidence_sufficient=record.evidence_sufficient,
            human_approval_required=record.human_approval_required,
            analysis=AIAnalysisResult.model_validate(record.ai_result_json),
            created_at=record.created_at,
        )

    async def get_analysis_by_id(self, analysis_id: int) -> AnalysisResponse:
        """Retrieve a stored failure analysis by its database ID."""
        stmt = (
            select(FailureAnalysis, Repository, WorkflowRun)
            .join(Repository, FailureAnalysis.repository_id == Repository.id)
            .join(WorkflowRun, FailureAnalysis.workflow_run_id == WorkflowRun.id)
            .where(FailureAnalysis.id == analysis_id)
        )
        row = (await self._db.execute(stmt)).first()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Analysis with id {analysis_id} not found.",
            )
        record, repository, workflow_run = row
        return self._to_response(record, repository, workflow_run)

    async def get_analysis_history(
        self,
        owner: str,
        repo: str,
        *,
        page: int = 1,
        per_page: int = 20,
    ) -> AnalysisHistoryResponse:
        """Return paginated failure analysis history for a repository."""
        clean_owner, clean_repo = validate_repo_identifiers(owner, repo)
        full_name = f"{clean_owner}/{clean_repo}"

        repo_stmt = select(Repository).where(Repository.full_name == full_name)
        repository = (await self._db.execute(repo_stmt)).scalar_one_or_none()
        if repository is None:
            return AnalysisHistoryResponse(
                items=[],
                total_count=0,
                page=page,
                per_page=per_page,
            )

        count_stmt = select(func.count(FailureAnalysis.id)).where(
            FailureAnalysis.repository_id == repository.id
        )
        total_count = int((await self._db.execute(count_stmt)).scalar_one())

        offset = (page - 1) * per_page
        items_stmt = (
            select(FailureAnalysis, WorkflowRun)
            .join(WorkflowRun, FailureAnalysis.workflow_run_id == WorkflowRun.id)
            .where(FailureAnalysis.repository_id == repository.id)
            .order_by(FailureAnalysis.created_at.desc(), FailureAnalysis.id.desc())
            .offset(offset)
            .limit(per_page)
        )
        rows = (await self._db.execute(items_stmt)).all()
        items = [self._to_response(record, repository, wf_run) for record, wf_run in rows]

        return AnalysisHistoryResponse(
            items=items,
            total_count=total_count,
            page=page,
            per_page=per_page,
        )
