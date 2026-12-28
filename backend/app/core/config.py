"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Strongly-typed application settings loaded from `.env` and environment."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "LaunchLoop"
    app_version: str = "0.1.0"
    environment: Literal["development", "staging", "production", "test"] = "development"
    debug: bool = False
    log_level: str = "INFO"
    api_prefix: str = "/api"
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://localhost:5173"]
    )

    # Database
    database_url: str = "postgresql+asyncpg://launchloop:launchloop@localhost:5432/launchloop"
    database_sync_url: str | None = None

    # GitHub
    github_token: SecretStr | None = None
    github_api_base_url: str = "https://api.github.com"
    github_timeout_seconds: float = Field(default=20.0, gt=0, le=120.0)

    # AI / LLM
    llm_provider: Literal["gemini", "openai", "none"] = "gemini"
    llm_timeout_seconds: float = Field(default=30.0, gt=0, le=180.0)
    llm_max_retries: int = Field(default=2, ge=0, le=5)
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-2.0-flash"
    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-4o-mini"

    # Log processing safeguards
    max_log_archive_bytes: int = Field(default=20 * 1024 * 1024, gt=0)
    max_log_lines_per_job: int = Field(default=5000, gt=0)
    max_ai_log_chars: int = Field(default=12000, gt=500)

    # RAG & Vector Retrieval settings
    rag_embedding_dim: int = Field(default=768, gt=0)
    rag_chunk_size: int = Field(default=900, gt=100)
    rag_chunk_overlap: int = Field(default=150, ge=0)
    rag_top_k: int = Field(default=5, ge=1, le=20)
    rag_min_similarity: float = Field(default=0.20, ge=0.0, le=1.0)
    gemini_embedding_model: str = "text-embedding-004"
    openai_embedding_model: str = "text-embedding-3-small"

    @field_validator("github_api_base_url")
    @classmethod
    def _strip_trailing_slash(cls, value: str) -> str:
        return value.rstrip("/")

    @field_validator("api_prefix")
    @classmethod
    def _normalize_api_prefix(cls, value: str) -> str:
        if not value.startswith("/"):
            value = f"/{value}"
        return value.rstrip("/") or "/api"

    @property
    def sync_database_url(self) -> str:
        """Return a synchronous SQLAlchemy URL for Alembic migrations."""
        if self.database_sync_url:
            return self.database_sync_url
        return self.database_url.replace("+asyncpg", "+psycopg2")

    @property
    def has_github_token(self) -> bool:
        return bool(self.github_token and self.github_token.get_secret_value().strip())

    @property
    def has_llm_credentials(self) -> bool:
        if self.llm_provider == "gemini":
            return bool(self.gemini_api_key and self.gemini_api_key.get_secret_value().strip())
        if self.llm_provider == "openai":
            return bool(self.openai_api_key and self.openai_api_key.get_secret_value().strip())
        return False


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
