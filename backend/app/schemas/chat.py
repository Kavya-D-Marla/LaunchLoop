"""Pydantic schemas for the AI Debugging Chatbot endpoints."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class ChatRequest(BaseModel):
    """Request payload for sending a message to the AI debugging assistant."""

    pipeline_id: int = Field(gt=0, description="GitHub Actions workflow run ID")
    message: str = Field(min_length=1, max_length=4000, description="User debugging question")
    conversation_id: str | None = Field(
        default=None,
        description="Existing conversation ID for follow-up questions; omit or null to start a new session",
    )
    context: dict[str, Any] | None = Field(
        default=None,
        description="Optional client-supplied pipeline/log context if not yet persisted",
    )
    history: list[dict[str, str]] | None = Field(
        default=None,
        description="Optional recent client history when starting from an existing UI session",
    )

    @field_validator("message")
    @classmethod
    def _validate_non_empty_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message cannot be empty or whitespace only.")
        return cleaned

    @field_validator("conversation_id")
    @classmethod
    def _normalize_conversation_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ChatLLMOutput(BaseModel):
    """Validated JSON structure expected from the LLM for chat replies."""

    message: str = Field(min_length=1)
    suggestions: list[str] = Field(default_factory=list)


class ChatResponse(BaseModel):
    """Response returned by POST /api/ai/chat."""

    conversation_id: str
    pipeline_id: int
    message: str
    role: Literal["assistant"] = "assistant"
    suggestions: list[str] = Field(default_factory=list)
    analysis_source: Literal["ai", "rule_based_fallback"]
    provider: str
    model: str
    human_approval_required: bool = True
    created_at: datetime


class ChatMessageItem(BaseModel):
    """A single persisted message inside a conversation."""

    id: int
    role: Literal["user", "assistant"]
    content: str
    suggestions: list[str] = Field(default_factory=list)
    created_at: datetime


class ConversationDetailResponse(BaseModel):
    """Full conversation metadata and chronological messages."""

    conversation_id: str
    pipeline_id: int
    repository_full_name: str | None = None
    title: str
    created_at: datetime
    updated_at: datetime
    messages: list[ChatMessageItem] = Field(default_factory=list)


class ConversationSummary(BaseModel):
    """Summary item for listing conversations associated with a pipeline."""

    conversation_id: str
    pipeline_id: int
    repository_full_name: str | None = None
    title: str
    message_count: int = 0
    created_at: datetime
    updated_at: datetime


class ConversationListResponse(BaseModel):
    """List of conversations for a pipeline."""

    items: list[ConversationSummary]
    total_count: int
