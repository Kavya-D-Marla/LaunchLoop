"""AI Debugging Chatbot REST API endpoints."""

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy.exc import SQLAlchemyError

from app.api.dependencies import ChatServiceDep, CurrentUserIdDep
from app.core.logging import get_logger
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ConversationDetailResponse,
    ConversationListResponse,
)

logger = get_logger(__name__)

router = APIRouter(prefix="/ai/chat", tags=["AI Chatbot"])


@router.post(
    "",
    response_model=ChatResponse,
    status_code=status.HTTP_200_OK,
    summary="Send a message to the AI Debugging Chatbot",
)
async def send_chat_message(
    payload: ChatRequest,
    chat_service: ChatServiceDep,
    user_id: CurrentUserIdDep,
) -> ChatResponse:
    """Send a context-aware debugging question for a pipeline run and persist the conversation."""
    try:
        return await chat_service.send_message(request=payload, user_id=user_id)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        logger.error("Database error in POST /api/ai/chat: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to persist chat conversation.",
        ) from exc


@router.get(
    "/conversations",
    response_model=ConversationListResponse,
    summary="List conversations for a pipeline",
)
async def list_conversations(
    chat_service: ChatServiceDep,
    user_id: CurrentUserIdDep,
    pipeline_id: int = Query(..., gt=0, description="GitHub Actions workflow run ID"),
) -> ConversationListResponse:
    """Return all conversations associated with the specified pipeline run for the current user."""
    try:
        return await chat_service.list_conversations(pipeline_id=pipeline_id, user_id=user_id)
    except SQLAlchemyError as exc:
        logger.error("Database error in GET /api/ai/chat/conversations: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve conversations.",
        ) from exc


@router.get(
    "/{conversation_id}",
    response_model=ConversationDetailResponse,
    summary="Retrieve conversation history",
)
async def get_conversation_history(
    conversation_id: str,
    chat_service: ChatServiceDep,
    user_id: CurrentUserIdDep,
) -> ConversationDetailResponse:
    """Retrieve all messages in a conversation in chronological order."""
    if not conversation_id.strip():
        raise HTTPException(
            status_code=422,
            detail="conversation_id must not be empty.",
        )
    try:
        return await chat_service.get_conversation(
            conversation_id=conversation_id.strip(), user_id=user_id
        )
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        logger.error("Database error in GET /api/ai/chat/{id}: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve conversation history.",
        ) from exc
