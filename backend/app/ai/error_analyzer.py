"""AI root cause analyzer with Pydantic validation and rule-based fallback."""

from dataclasses import dataclass

from pydantic import ValidationError

from app.ai.llm_client import BaseLLMClient, LLMClientError
from app.ai.prompts import SYSTEM_PROMPT, build_analysis_user_prompt
from app.core.config import Settings
from app.core.logging import get_logger
from app.schemas.analysis import AIAnalysisResult, SuggestedFix
from app.schemas.workflow import WorkflowLogResponse, WorkflowRunDetail

logger = get_logger(__name__)


@dataclass(frozen=True)
class AnalysisOutcome:
    """Internal result pairing validated analysis with provenance metadata."""

    result: AIAnalysisResult
    analysis_source: str  # "ai" | "rule_based_fallback"
    provider: str
    model: str


class ErrorAnalyzer:
    """Analyzes CI/CD failures using an LLM with deterministic rule-based fallback."""

    def __init__(
        self,
        settings: Settings,
        llm_client: BaseLLMClient | None = None,
    ) -> None:
        self._settings = settings
        self._llm_client = llm_client

    async def analyze(
        self,
        *,
        repository_full_name: str,
        run_detail: WorkflowRunDetail,
        log_result: WorkflowLogResponse,
    ) -> AnalysisOutcome:
        """Run AI analysis when available; otherwise fall back to rule-based analysis."""
        if self._llm_client is not None:
            user_prompt = build_analysis_user_prompt(
                repository_full_name=repository_full_name,
                run_detail=run_detail,
                log_result=log_result,
                max_log_chars=self._settings.max_ai_log_chars,
            )
            try:
                raw_json = await self._llm_client.generate_json(SYSTEM_PROMPT, user_prompt)
                validated = AIAnalysisResult.model_validate(raw_json)
                if not log_result.evidence_sufficient and validated.confidence > 0.35:
                    validated = validated.model_copy(update={"confidence": 0.35})
                return AnalysisOutcome(
                    result=validated,
                    analysis_source="ai",
                    provider=self._llm_client.provider_name,
                    model=self._llm_client.model_name,
                )
            except (LLMClientError, ValidationError) as exc:
                logger.warning(
                    "LLM analysis failed (%s); falling back to rule-based analyzer: %s",
                    type(exc).__name__,
                    exc,
                )

        fallback_result = self._rule_based_fallback(run_detail=run_detail, log_result=log_result)
        return AnalysisOutcome(
            result=fallback_result,
            analysis_source="rule_based_fallback",
            provider="rule_based",
            model="deterministic-v1",
        )

    @staticmethod
    def _rule_based_fallback(
        *,
        run_detail: WorkflowRunDetail,
        log_result: WorkflowLogResponse,
    ) -> AIAnalysisResult:
        """Produce a clearly labeled rule-based diagnosis when AI is unavailable."""
        if not log_result.logs_available or not log_result.evidence_sufficient:
            failed_job_names = ", ".join(j.name for j in run_detail.failed_jobs) or "unknown job"
            return AIAnalysisResult(
                error_category="Insufficient Evidence",
                root_cause=(
                    "Rule-based fallback: Unable to determine a definitive root cause because "
                    "workflow logs were unavailable or contained no recognized error patterns."
                ),
                severity="medium",
                confidence=0.2,
                affected_component=failed_job_names,
                explanation=(
                    f"Workflow '{run_detail.workflow_name}' ended with conclusion "
                    f"'{run_detail.conclusion}'. Logs available: {log_result.logs_available}. "
                    "Manual inspection of the GitHub Actions run page is recommended."
                ),
                suggested_fixes=[
                    SuggestedFix(
                        title="Inspect GitHub Actions run logs manually",
                        description="Review the failed job steps directly in GitHub Actions.",
                        steps=[
                            f"Open {run_detail.html_url}",
                            f"Inspect failed job(s): {failed_job_names}",
                        ],
                        risk_level="low",
                    )
                ],
                prevention_tips=[
                    "Enable verbose logging or structured test reporting in CI workflows."
                ],
            )

        primary = log_result.extracted_errors[0]
        category = primary.error_category
        failed_component = primary.job_file

        fixes_by_category: dict[str, list[SuggestedFix]] = {
            "Dependency Error": [
                SuggestedFix(
                    title="Verify and pin missing or incompatible dependencies",
                    description="Ensure all required packages are declared in your manifest and installed in CI.",
                    steps=[
                        "Check requirements.txt, pyproject.toml, or package.json for the missing package.",
                        "Re-run dependency installation locally and commit the updated lockfile/manifest.",
                    ],
                    risk_level="low",
                )
            ],
            "Test Failure": [
                SuggestedFix(
                    title="Reproduce and fix failing unit tests locally",
                    description="Run the failing test suite locally with verbose output.",
                    steps=[
                        "Run pytest / test runner locally against the failing commit.",
                        "Inspect assertion failures and update either the implementation or test expectations.",
                    ],
                    risk_level="low",
                )
            ],
            "Docker Build Error": [
                SuggestedFix(
                    title="Validate Dockerfile instructions and build context",
                    description="Check failing COPY/RUN steps and base image tags.",
                    steps=[
                        "Run `docker build .` locally to reproduce the failing layer.",
                        "Verify file paths and pinned base image versions.",
                    ],
                    risk_level="medium",
                )
            ],
            "Permission Error": [
                SuggestedFix(
                    title="Review GitHub Actions token permissions",
                    description="Ensure workflow `permissions:` block grants required scopes.",
                    steps=[
                        "Inspect the workflow YAML `permissions:` configuration.",
                        "Verify required secrets or repository permissions are configured.",
                    ],
                    risk_level="medium",
                )
            ],
        }

        suggested = fixes_by_category.get(
            category,
            [
                SuggestedFix(
                    title="Inspect extracted error context and re-run locally",
                    description="Use the extracted error message to reproduce the failure locally.",
                    steps=[
                        f"Review {primary.job_file} around line {primary.line_number}.",
                        "Reproduce the failing command locally before pushing a fix.",
                    ],
                    risk_level="low",
                )
            ],
        )

        return AIAnalysisResult(
            error_category=category,
            root_cause=f"Rule-based fallback detected {primary.pattern_name}: {primary.message}",
            severity="high" if run_detail.is_failed else "medium",
            confidence=0.65,
            affected_component=failed_component,
            explanation=(
                f"Rule-based pattern matching identified {len(log_result.extracted_errors)} "
                f"error signal(s) in {primary.job_file}. Primary match ({primary.pattern_name}): "
                f"{primary.message}"
            ),
            suggested_fixes=suggested,
            prevention_tips=[
                "Run linting, dependency checks, and unit tests locally or in pre-commit hooks before pushing."
            ],
        )
