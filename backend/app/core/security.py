"""Security utilities: input validation, secret redaction, and prompt-injection guards."""

import re
from fastapi import HTTPException, status

# GitHub username / org rules: 1-39 chars, alphanumeric or single hyphens, cannot start/end with hyphen
_GITHUB_OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
# GitHub repo rules: 1-100 chars, alphanumeric, '.', '_', '-' (not '.' or '..')
_GITHUB_REPO_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")

# Patterns for secrets that might accidentally appear in logs or error messages
_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"gh[pousr]_[A-Za-z0-9_]{20,}"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"github_pat_[A-Za-z0-9_]{20,}"), "[REDACTED_GITHUB_PAT]"),
    (re.compile(r"AIza[0-9A-Za-z\-_]{30,}"), "[REDACTED_GOOGLE_API_KEY]"),
    (re.compile(r"sk-[A-Za-z0-9\-_]{20,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"AKIA[0-9A-Z]{16}"), "[REDACTED_AWS_KEY]"),
    (
        re.compile(r"(?i)(authorization\s*[:=]\s*bearer\s+)[^\s\"']+"),
        r"\1[REDACTED_TOKEN]",
    ),
    (
        re.compile(
            r"(?i)\b([A-Z0-9_]*(?:TOKEN|SECRET|PASSWORD|PASSWD|API_KEY|PRIVATE_KEY|ACCESS_KEY))\s*([:=])\s*([^\s\"']+|\"[^\"]*\"|'[^']*')"
        ),
        r"\1\2[REDACTED]",
    ),
)

# Common prompt injection phrases in untrusted CI logs
_PROMPT_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)ignore\s+(all\s+)?(previous|prior|above)\s+instructions?"),
    re.compile(r"(?i)disregard\s+(all\s+)?(previous|prior|above)\s+instructions?"),
    re.compile(r"(?i)you\s+are\s+now\s+(a|an|in)\s+"),
    re.compile(r"(?i)system\s*prompt\s*:"),
    re.compile(r"(?i)<\s*/?\s*(system|assistant|instruction|tool_call)\s*>"),
)

HUMAN_APPROVAL_POLICY: dict[str, object] = {
    "autonomous_code_push": False,
    "autonomous_command_execution": False,
    "autonomous_pr_merge": False,
    "autonomous_deployment": False,
    "requires_explicit_human_approval": True,
}


def validate_github_owner(owner: str) -> str:
    """Validate and return a GitHub owner/organization identifier."""
    cleaned = owner.strip()
    if not _GITHUB_OWNER_RE.match(cleaned):
        raise HTTPException(
            status_code=422,
            detail="Invalid GitHub repository owner identifier.",
        )
    return cleaned


def validate_github_repo(repo: str) -> str:
    """Validate and return a GitHub repository name."""
    cleaned = repo.strip()
    if cleaned in {".", ".."} or not _GITHUB_REPO_RE.match(cleaned):
        raise HTTPException(
            status_code=422,
            detail="Invalid GitHub repository name.",
        )
    return cleaned


def validate_repo_identifiers(owner: str, repo: str) -> tuple[str, str]:
    """Validate both owner and repository identifiers."""
    return validate_github_owner(owner), validate_github_repo(repo)


def redact_secrets(text: str) -> str:
    """Mask tokens, API keys, and credential assignments in untrusted text or logs."""
    if not text:
        return text
    redacted = text
    for pattern, replacement in _SECRET_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted


def sanitize_untrusted_log_text(text: str, max_chars: int = 12000) -> str:
    """Redact secrets and neutralize prompt-injection patterns in CI log excerpts."""
    if not text:
        return ""
    cleaned = redact_secrets(text)
    for pattern in _PROMPT_INJECTION_PATTERNS:
        cleaned = pattern.sub("[FILTERED_UNTRUSTED_INSTRUCTION]", cleaned)
    # Strip ASCII control characters except newline and tab
    cleaned = "".join(ch for ch in cleaned if ch in ("\n", "\t") or ord(ch) >= 32)
    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars] + "\n...[TRUNCATED]"
    return cleaned
