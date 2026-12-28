"""Shared FastAPI dependencies."""

from typing import Annotated

from fastapi import Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.error_analyzer import ErrorAnalyzer
from app.ai.llm_client import BaseLLMClient, create_llm_client
from app.core.config import Settings, get_settings
from app.database.connection import get_db_session
from app.services.analysis_service import AnalysisService
from app.services.chat_service import ChatService
from app.services.document_service import DocumentProcessingService
from app.services.embedding_service import EmbeddingService
from app.services.github_service import GitHubService
from app.services.log_service import LogProcessingService
from app.services.rag_service import RAGService
from app.services.vector_service import VectorRetrievalService
from app.services.workflow_service import WorkflowService

SettingsDep = Annotated[Settings, Depends(get_settings)]
DbSessionDep = Annotated[AsyncSession, Depends(get_db_session)]


def get_github_service(settings: SettingsDep) -> GitHubService:
    """Provide a GitHubService instance configured from settings."""
    return GitHubService(settings=settings)


GitHubServiceDep = Annotated[GitHubService, Depends(get_github_service)]


def get_log_service(settings: SettingsDep) -> LogProcessingService:
    """Provide a LogProcessingService instance."""
    return LogProcessingService(settings=settings)


def get_workflow_service(
    github_service: GitHubServiceDep,
    log_service: Annotated[LogProcessingService, Depends(get_log_service)],
) -> WorkflowService:
    """Provide a WorkflowService instance."""
    return WorkflowService(github_service=github_service, log_service=log_service)


WorkflowServiceDep = Annotated[WorkflowService, Depends(get_workflow_service)]


def get_error_analyzer(settings: SettingsDep) -> ErrorAnalyzer:
    """Provide an ErrorAnalyzer configured with the active LLM provider (if any)."""
    llm_client = create_llm_client(settings=settings)
    return ErrorAnalyzer(settings=settings, llm_client=llm_client)


ErrorAnalyzerDep = Annotated[ErrorAnalyzer, Depends(get_error_analyzer)]


def get_analysis_service(
    github_service: GitHubServiceDep,
    workflow_service: WorkflowServiceDep,
    error_analyzer: ErrorAnalyzerDep,
    db: DbSessionDep,
) -> AnalysisService:
    """Provide an AnalysisService instance."""
    return AnalysisService(
        github_service=github_service,
        workflow_service=workflow_service,
        error_analyzer=error_analyzer,
        db=db,
    )


AnalysisServiceDep = Annotated[AnalysisService, Depends(get_analysis_service)]


def get_current_user_id(
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
) -> str:
    """Resolve current user identifier for conversation ownership (defaults to 'default' in MVP)."""
    if x_user_id and x_user_id.strip():
        return x_user_id.strip()[:120]
    return "default"


CurrentUserIdDep = Annotated[str, Depends(get_current_user_id)]


def get_llm_client(settings: SettingsDep) -> BaseLLMClient | None:
    """Provide the configured LLM client instance (or None if unconfigured)."""
    return create_llm_client(settings=settings)


def get_document_service(settings: SettingsDep) -> DocumentProcessingService:
    """Provide a DocumentProcessingService instance."""
    return DocumentProcessingService(settings=settings)


def get_embedding_service(settings: SettingsDep) -> EmbeddingService:
    """Provide an EmbeddingService instance."""
    return EmbeddingService(settings=settings)


def get_vector_service(
    settings: SettingsDep,
    embedding_service: Annotated[EmbeddingService, Depends(get_embedding_service)],
    db: DbSessionDep,
) -> VectorRetrievalService:
    """Provide a VectorRetrievalService instance."""
    return VectorRetrievalService(
        settings=settings,
        embedding_service=embedding_service,
        db=db,
    )


def get_rag_service(
    settings: SettingsDep,
    document_service: Annotated[DocumentProcessingService, Depends(get_document_service)],
    vector_service: Annotated[VectorRetrievalService, Depends(get_vector_service)],
    db: DbSessionDep,
) -> RAGService:
    """Provide a RAGService instance."""
    return RAGService(
        settings=settings,
        document_service=document_service,
        vector_service=vector_service,
        db=db,
    )


def get_chat_service(
    settings: SettingsDep,
    llm_client: Annotated[BaseLLMClient | None, Depends(get_llm_client)],
    db: DbSessionDep,
    rag_service: Annotated[RAGService, Depends(get_rag_service)],
) -> ChatService:
    """Provide a RAG-enabled ChatService instance."""
    return ChatService(
        settings=settings,
        llm_client=llm_client,
        db=db,
        rag_service=rag_service,
    )


ChatServiceDep = Annotated[ChatService, Depends(get_chat_service)]
