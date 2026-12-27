"""GitHub repository schemas."""

from datetime import datetime
from pydantic import BaseModel, Field


class GitHubRepositorySummary(BaseModel):
    """Summary representation of a GitHub repository."""

    id: int
    name: str
    full_name: str
    owner: str
    private: bool
    default_branch: str
    html_url: str
    description: str | None = None
    language: str | None = None
    updated_at: datetime | None = None


class GitHubRepositoryDetail(GitHubRepositorySummary):
    """Detailed representation of a GitHub repository."""

    visibility: str | None = None
    open_issues_count: int = 0
    forks_count: int = 0
    stargazers_count: int = 0
    topics: list[str] = Field(default_factory=list)
    created_at: datetime | None = None
    pushed_at: datetime | None = None


class GitHubRepositoryListResponse(BaseModel):
    """Paginated list of GitHub repositories."""

    items: list[GitHubRepositorySummary]
    page: int
    per_page: int
    count: int
