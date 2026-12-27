"""Log extraction, secret redaction, and error pattern detection service."""

import io
import re
import zipfile
from dataclasses import dataclass

from app.core.config import Settings
from app.core.logging import get_logger
from app.core.security import redact_secrets
from app.schemas.workflow import ExtractedErrorItem, WorkflowLogResponse

logger = get_logger(__name__)

_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_GH_TIMESTAMP_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z\s*")


@dataclass(frozen=True)
class ErrorPatternRule:
    """Regex rule mapping log lines to a normalized error category."""

    name: str
    category: str
    pattern: re.Pattern[str]


ERROR_PATTERNS: tuple[ErrorPatternRule, ...] = (
    ErrorPatternRule(
        name="ModuleNotFoundError",
        category="Dependency Error",
        pattern=re.compile(r"ModuleNotFoundError:\s+No module named\s+['\"]?[^'\"]+['\"]?"),
    ),
    ErrorPatternRule(
        name="ImportError",
        category="Dependency Error",
        pattern=re.compile(r"ImportError:\s+.+"),
    ),
    ErrorPatternRule(
        name="PythonDependencyError",
        category="Dependency Error",
        pattern=re.compile(
            r"(?i)(ERROR:\s+Could not find a version|ResolutionImpossible|No matching distribution found|pip\s+install.*failed)"
        ),
    ),
    ErrorPatternRule(
        name="PythonSyntaxError",
        category="Syntax Error",
        pattern=re.compile(r"(SyntaxError|IndentationError):\s+.+"),
    ),
    ErrorPatternRule(
        name="UnitTestFailure",
        category="Test Failure",
        pattern=re.compile(
            r"(?i)(FAILED\s+[\w/\\.:-]+|AssertionError:|pytest.*failed|\d+\s+failed,\s+\d+\s+passed|FAIL\s+[\w/\\.:-]+)"
        ),
    ),
    ErrorPatternRule(
        name="NpmInstallFailure",
        category="Dependency Error",
        pattern=re.compile(
            r"(?i)(npm\s+ERR!|ERESOLVE\s+unable\s+to\s+resolve|ERR_PNPM_|yarn\s+error|Could not resolve dependency)"
        ),
    ),
    ErrorPatternRule(
        name="DockerBuildFailure",
        category="Docker Build Error",
        pattern=re.compile(
            r"(?i)(failed to solve|executor failed running|ERROR:\s+failed to build|Dockerfile.*error|COPY failed:)"
        ),
    ),
    ErrorPatternRule(
        name="YamlConfigError",
        category="Configuration Error",
        pattern=re.compile(
            r"(?i)(yaml\.scanner\.ScannerError|YAMLError|Invalid workflow file|mapping values are not allowed|unexpected key)"
        ),
    ),
    ErrorPatternRule(
        name="EnvConfigError",
        category="Configuration Error",
        pattern=re.compile(
            r"(?i)(environment variable\s+['\"]?[A-Z0-9_]+['\"]?\s+(is\s+not\s+set|missing|required)|KeyError:\s+['\"][A-Z0-9_]+['\"]|Missing required env)"
        ),
    ),
    ErrorPatternRule(
        name="PermissionError",
        category="Permission Error",
        pattern=re.compile(
            r"(?i)(PermissionError:|EACCES:|Permission denied|Resource not accessible by integration|403 Forbidden)"
        ),
    ),
    ErrorPatternRule(
        name="BuildFailure",
        category="Build Error",
        pattern=re.compile(
            r"(?i)(Process completed with exit code [1-9]\d*|Build failed|Compilation failed|ERROR:\s+.+|fatal:\s+.+)"
        ),
    ),
)


class LogProcessingService:
    """Safely extracts, sanitizes, and analyzes GitHub Actions ZIP log archives."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    @staticmethod
    def _clean_line(raw_line: str) -> str:
        line = _ANSI_ESCAPE_RE.sub("", raw_line)
        line = _GH_TIMESTAMP_RE.sub("", line)
        return redact_secrets(line.rstrip("\r\n"))

    def process_log_archive(self, run_id: int, archive_bytes: bytes) -> WorkflowLogResponse:
        """Parse a GitHub Actions log ZIP archive without exhausting memory."""
        if not archive_bytes:
            return WorkflowLogResponse(
                run_id=run_id,
                logs_available=False,
                message="Downloaded log archive is empty.",
                evidence_sufficient=False,
            )

        if len(archive_bytes) > self._settings.max_log_archive_bytes:
            return WorkflowLogResponse(
                run_id=run_id,
                logs_available=False,
                message="Log archive exceeds maximum allowed size.",
                evidence_sufficient=False,
            )

        try:
            zf = zipfile.ZipFile(io.BytesIO(archive_bytes))
        except zipfile.BadZipFile:
            logger.warning("Invalid ZIP log archive for run_id=%s", run_id)
            return WorkflowLogResponse(
                run_id=run_id,
                logs_available=False,
                message="Downloaded log archive is not a valid ZIP file.",
                evidence_sufficient=False,
            )

        extracted_errors: list[ExtractedErrorItem] = []
        detected_categories: list[str] = []
        excerpt_chunks: list[str] = []
        total_files = 0
        total_lines = 0
        max_lines_per_file = self._settings.max_log_lines_per_job
        max_uncompressed_total = self._settings.max_log_archive_bytes * 5
        uncompressed_seen = 0

        with zf:
            for info in zf.infolist():
                if info.is_dir() or not info.filename.lower().endswith(".txt"):
                    continue

                uncompressed_seen += info.file_size
                if uncompressed_seen > max_uncompressed_total:
                    logger.warning("Log archive uncompressed size limit reached for run_id=%s", run_id)
                    break

                total_files += 1
                file_lines: list[str] = []
                prev_line: str | None = None

                with zf.open(info, "r") as handle:
                    text_stream = io.TextIOWrapper(handle, encoding="utf-8", errors="replace")
                    for raw_line in text_stream:
                        if len(file_lines) >= max_lines_per_file:
                            break
                        cleaned = self._clean_line(raw_line)
                        if not cleaned.strip():
                            continue
                        # Deduplicate consecutive identical lines to reduce noise
                        if cleaned == prev_line:
                            continue
                        prev_line = cleaned
                        file_lines.append(cleaned)
                        total_lines += 1

                file_errors = self._scan_lines(info.filename, file_lines)
                for err in file_errors:
                    if err.error_category not in detected_categories:
                        detected_categories.append(err.error_category)
                    extracted_errors.append(err)

                if file_errors and len("\n".join(excerpt_chunks)) < self._settings.max_ai_log_chars:
                    excerpt_chunks.append(f"=== {info.filename} ===")
                    seen_excerpt_lines: set[str] = set()
                    for err in file_errors[:5]:
                        for ctx_line in err.context_lines:
                            if ctx_line not in seen_excerpt_lines:
                                seen_excerpt_lines.add(ctx_line)
                                excerpt_chunks.append(ctx_line)

        relevant_excerpt = "\n".join(excerpt_chunks)
        if len(relevant_excerpt) > self._settings.max_ai_log_chars:
            relevant_excerpt = relevant_excerpt[: self._settings.max_ai_log_chars] + "\n...[TRUNCATED]"

        evidence_sufficient = len(extracted_errors) > 0
        message = (
            None
            if evidence_sufficient
            else "Logs were processed, but no definitive error pattern was detected."
        )

        return WorkflowLogResponse(
            run_id=run_id,
            logs_available=True,
            message=message,
            total_files_processed=total_files,
            total_lines_scanned=total_lines,
            detected_categories=detected_categories,
            evidence_sufficient=evidence_sufficient,
            extracted_errors=extracted_errors[:50],
            relevant_excerpt=relevant_excerpt,
        )

    @staticmethod
    def _scan_lines(job_file: str, lines: list[str]) -> list[ExtractedErrorItem]:
        matches: list[ExtractedErrorItem] = []
        seen_line_indices: set[int] = set()

        for idx, line in enumerate(lines):
            for rule in ERROR_PATTERNS:
                if rule.pattern.search(line):
                    if idx in seen_line_indices:
                        break
                    seen_line_indices.add(idx)
                    start = max(0, idx - 3)
                    end = min(len(lines), idx + 6)
                    context = lines[start:end]
                    matches.append(
                        ExtractedErrorItem(
                            job_file=job_file,
                            error_category=rule.category,
                            pattern_name=rule.name,
                            line_number=idx + 1,
                            message=line[:500],
                            context_lines=context,
                        )
                    )
                    break
        return matches
