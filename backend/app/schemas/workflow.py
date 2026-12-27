"""Schemas for GitHub Actions workflows, runs, and extracted logs."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class WorkflowDefinition(BaseModel):
    """GitHub Actions workflow file definition."""

    id: int
    name: str
    path: str
    state: str
    html_url: str
    created_at: datetime | None = None
    updated_at: datetime | None = None


class WorkflowListResponse(BaseModel):
    """Paginated list of workflows in a repository."""

    items: list[WorkflowDefinition]
    total_count: int
    page: int
    per_page: int


class FailedStepInfo(BaseModel):
    """Information about a failed step inside a workflow job."""

    name: str
    number: int | None = None
    status: str | None = None
    conclusion: str | None = None


class FailedJobInfo(BaseModel):
    """Information about a workflow job and its failed steps."""

    job_id: int
    name: str
    status: str | None = None
    conclusion: str | None = None
    html_url: str | None = None
    failed_steps: list[FailedStepInfo] = Field(default_factory=list)


OutcomeCategory = Literal["failed", "success", "cancelled", "in_progress", "other"]


class WorkflowRunSummary(BaseModel):
    """Normalized summary of a GitHub Actions workflow run."""

    run_id: int
    workflow_id: int | None = None
    workflow_name: str
    run_number: int | None = None
    branch: str | None = None
    commit_sha: str | None = None
    commit_message: str | None = None
    status: str
    conclusion: str | None = None
    outcome_category: OutcomeCategory
    is_failed: bool
    html_url: str
    created_at: datetime | None = None
    updated_at: datetime | None = None
    run_started_at: datetime | None = None
    duration_seconds: float | None = None


class WorkflowRunListResponse(BaseModel):
    """Paginated list of workflow runs."""

    items: list[WorkflowRunSummary]
    total_count: int
    page: int
    per_page: int


class WorkflowRunDetail(WorkflowRunSummary):
    """Detailed workflow run including job/step failure breakdown."""

    jobs: list[FailedJobInfo] = Field(default_factory=list)
    failed_jobs: list[FailedJobInfo] = Field(default_factory=list)
    logs_available: bool = True


class ExtractedErrorItem(BaseModel):
    """A structured error match extracted from workflow logs."""

    job_file: str
    error_category: str
    pattern_name: str
    line_number: int
    message: str
    context_lines: list[str] = Field(default_factory=list)


class WorkflowLogResponse(BaseModel):
    """Processed and secret-redacted log extraction result for a workflow run."""

    run_id: int
    logs_available: bool
    message: str | None = None
    total_files_processed: int = 0
    total_lines_scanned: int = 0
    detected_categories: list[str] = Field(default_factory=list)
    evidence_sufficient: bool = False
    extracted_errors: list[ExtractedErrorItem] = Field(default_factory=list)
    relevant_excerpt: str = ""
