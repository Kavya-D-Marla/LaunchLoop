"""Pydantic schemas for AI failure analysis and history."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class SuggestedFix(BaseModel):
    """A recommended remediation step requiring explicit human approval."""

    title: str
    description: str
    steps: list[str] = Field(default_factory=list)
    risk_level: Literal["low", "medium", "high"] = "medium"


class AIAnalysisResult(BaseModel):
    """Structured root cause analysis output schema."""

    error_category: str
    root_cause: str
    severity: Literal["low", "medium", "high", "critical"]
    confidence: float = Field(ge=0.0, le=1.0)
    affected_component: str
    explanation: str
    suggested_fixes: list[SuggestedFix] = Field(default_factory=list)
    prevention_tips: list[str] = Field(default_factory=list)


class AnalysisResponse(BaseModel):
    """Full API response for a workflow failure analysis."""

    analysis_id: int | None = None
    repository_full_name: str
    run_id: int
    workflow_name: str
    branch: str | None = None
    commit_sha: str | None = None
    status: str
    conclusion: str | None = None
    analysis_source: Literal["ai", "rule_based_fallback"]
    provider: str
    model: str
    evidence_sufficient: bool
    human_approval_required: bool = True
    analysis: AIAnalysisResult
    created_at: datetime


class AnalysisHistoryResponse(BaseModel):
    """Paginated list of stored failure analyses."""

    items: list[AnalysisResponse]
    total_count: int
    page: int
    per_page: int
