"""Workflow monitoring and failure detection service."""

from datetime import datetime
from typing import Any

from app.core.logging import get_logger
from app.core.security import redact_secrets
from app.schemas.workflow import (
    FailedJobInfo,
    FailedStepInfo,
    OutcomeCategory,
    WorkflowDefinition,
    WorkflowListResponse,
    WorkflowLogResponse,
    WorkflowRunDetail,
    WorkflowRunListResponse,
    WorkflowRunSummary,
)
from app.services.github_service import GitHubNotFoundError, GitHubService
from app.services.log_service import LogProcessingService

logger = get_logger(__name__)

_FAILED_CONCLUSIONS = {"failure", "timed_out", "startup_failure", "action_required"}


class WorkflowService:
    """Orchestrates GitHub Actions workflow inspection, failure detection, and log extraction."""

    def __init__(
        self,
        github_service: GitHubService,
        log_service: LogProcessingService,
    ) -> None:
        self._github = github_service
        self._logs = log_service

    @staticmethod
    def classify_outcome(status_val: str, conclusion: str | None) -> OutcomeCategory:
        """Classify a workflow run into a normalized outcome category."""
        status_lower = (status_val or "").lower()
        conclusion_lower = (conclusion or "").lower()

        if status_lower in {"queued", "in_progress", "waiting", "requested", "pending"}:
            return "in_progress"
        if conclusion_lower in _FAILED_CONCLUSIONS:
            return "failed"
        if conclusion_lower == "success":
            return "success"
        if conclusion_lower in {"cancelled", "skipped"}:
            return "cancelled"
        return "other"

    @staticmethod
    def _parse_iso_datetime(value: str | None) -> datetime | None:
        if not value:
            return None
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None

    @classmethod
    def _compute_duration_seconds(
        cls,
        started_at: str | None,
        updated_at: str | None,
    ) -> float | None:
        start_dt = cls._parse_iso_datetime(started_at)
        end_dt = cls._parse_iso_datetime(updated_at)
        if start_dt and end_dt and end_dt >= start_dt:
            return round((end_dt - start_dt).total_seconds(), 2)
        return None

    @classmethod
    def _map_run_summary(cls, raw: dict[str, Any]) -> WorkflowRunSummary:
        status_val = raw.get("status") or "unknown"
        conclusion = raw.get("conclusion")
        outcome = cls.classify_outcome(status_val, conclusion)
        head_commit = raw.get("head_commit") or {}
        commit_message = head_commit.get("message")
        if isinstance(commit_message, str):
            commit_message = redact_secrets(commit_message.splitlines()[0][:300])

        return WorkflowRunSummary(
            run_id=raw["id"],
            workflow_id=raw.get("workflow_id"),
            workflow_name=raw.get("name") or raw.get("display_title") or "Unnamed Workflow",
            run_number=raw.get("run_number"),
            branch=raw.get("head_branch"),
            commit_sha=raw.get("head_sha"),
            commit_message=commit_message,
            status=status_val,
            conclusion=conclusion,
            outcome_category=outcome,
            is_failed=(outcome == "failed"),
            html_url=raw["html_url"],
            created_at=raw.get("created_at"),
            updated_at=raw.get("updated_at"),
            run_started_at=raw.get("run_started_at"),
            duration_seconds=cls._compute_duration_seconds(
                raw.get("run_started_at"), raw.get("updated_at")
            ),
        )

    @staticmethod
    def _map_jobs(jobs_payload: dict[str, Any]) -> tuple[list[FailedJobInfo], list[FailedJobInfo]]:
        all_jobs: list[FailedJobInfo] = []
        failed_jobs: list[FailedJobInfo] = []

        for job in jobs_payload.get("jobs") or []:
            steps = job.get("steps") or []
            failed_steps = [
                FailedStepInfo(
                    name=step.get("name", "Unnamed step"),
                    number=step.get("number"),
                    status=step.get("status"),
                    conclusion=step.get("conclusion"),
                )
                for step in steps
                if (step.get("conclusion") or "").lower() in _FAILED_CONCLUSIONS
            ]
            job_info = FailedJobInfo(
                job_id=job["id"],
                name=job.get("name", "Unnamed job"),
                status=job.get("status"),
                conclusion=job.get("conclusion"),
                html_url=job.get("html_url"),
                failed_steps=failed_steps,
            )
            all_jobs.append(job_info)
            if (job.get("conclusion") or "").lower() in _FAILED_CONCLUSIONS or failed_steps:
                failed_jobs.append(job_info)

        return all_jobs, failed_jobs

    async def list_workflows(
        self,
        owner: str,
        repo: str,
        *,
        page: int = 1,
        per_page: int = 30,
    ) -> WorkflowListResponse:
        """List GitHub Actions workflow definitions for a repository."""
        payload = await self._github.list_workflows(owner, repo, page=page, per_page=per_page)
        items = [
            WorkflowDefinition(
                id=wf["id"],
                name=wf["name"],
                path=wf["path"],
                state=wf["state"],
                html_url=wf["html_url"],
                created_at=wf.get("created_at"),
                updated_at=wf.get("updated_at"),
            )
            for wf in payload.get("workflows") or []
        ]
        return WorkflowListResponse(
            items=items,
            total_count=payload.get("total_count", len(items)),
            page=page,
            per_page=per_page,
        )

    async def list_workflow_runs(
        self,
        owner: str,
        repo: str,
        *,
        page: int = 1,
        per_page: int = 20,
        branch: str | None = None,
        status_filter: str | None = None,
    ) -> WorkflowRunListResponse:
        """List and classify GitHub Actions workflow runs."""
        payload = await self._github.list_workflow_runs(
            owner,
            repo,
            page=page,
            per_page=per_page,
            branch=branch,
            status_filter=status_filter,
        )
        items = [self._map_run_summary(run) for run in payload.get("workflow_runs") or []]
        return WorkflowRunListResponse(
            items=items,
            total_count=payload.get("total_count", len(items)),
            page=page,
            per_page=per_page,
        )

    async def get_workflow_run_detail(
        self,
        owner: str,
        repo: str,
        run_id: int,
    ) -> WorkflowRunDetail:
        """Fetch detailed workflow run metadata including failed jobs and steps."""
        raw_run = await self._github.get_workflow_run(owner, repo, run_id)
        summary = self._map_run_summary(raw_run)
        jobs_payload = await self._github.list_workflow_run_jobs(owner, repo, run_id)
        all_jobs, failed_jobs = self._map_jobs(jobs_payload)
        return WorkflowRunDetail(
            **summary.model_dump(),
            jobs=all_jobs,
            failed_jobs=failed_jobs,
            logs_available=summary.status.lower() == "completed",
        )

    async def get_workflow_run_logs(
        self,
        owner: str,
        repo: str,
        run_id: int,
    ) -> WorkflowLogResponse:
        """Download and extract relevant errors from workflow run logs."""
        try:
            archive_bytes = await self._github.download_workflow_run_logs(owner, repo, run_id)
        except GitHubNotFoundError as exc:
            logger.info("Logs unavailable for %s/%s run_id=%s: %s", owner, repo, run_id, exc.message)
            return WorkflowLogResponse(
                run_id=run_id,
                logs_available=False,
                message=exc.message,
                evidence_sufficient=False,
            )

        return self._logs.process_log_archive(run_id, archive_bytes)
