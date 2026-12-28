"""Context-aware AI Debugging Chatbot service with PostgreSQL persistence."""

from datetime import datetime, timezone
from typing import Any
import uuid

from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.chat_prompts import CHAT_SYSTEM_PROMPT, build_chat_user_prompt
from app.ai.llm_client import BaseLLMClient, LLMClientError
from app.core.config import Settings
from app.core.logging import get_logger
from app.core.security import sanitize_untrusted_log_text
from app.models.analysis import FailureAnalysis
from app.models.chat import ChatConversation, ChatMessage
from app.models.repository import Repository
from app.models.workflow import WorkflowRun
from app.schemas.chat import (
    ChatLLMOutput,
    ChatMessageItem,
    ChatRequest,
    ChatResponse,
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationSummary,
)
from app.services.rag_service import RAGService
from app.services.vector_service import RetrievedChunk

logger = get_logger(__name__)


class ChatService:
    """Handles context-aware CI/CD debugging conversations with RAG and persistence."""

    def __init__(
        self,
        *,
        settings: Settings,
        llm_client: BaseLLMClient | None,
        db: AsyncSession,
        rag_service: RAGService | None = None,
    ) -> None:
        self._settings = settings
        self._llm_client = llm_client
        self._db = db
        self._rag = rag_service

    async def _load_pipeline_context(
        self,
        pipeline_id: int,
        client_context: dict[str, Any] | None,
    ) -> dict[str, Any]:
        """Load persisted workflow run & AI analysis from DB, merging any client context."""
        context: dict[str, Any] = {"pipeline_id": pipeline_id}

        # Query persisted WorkflowRun + Repository
        wf_stmt = (
            select(WorkflowRun, Repository)
            .join(Repository, WorkflowRun.repository_id == Repository.id)
            .where(WorkflowRun.github_run_id == pipeline_id)
            .order_by(WorkflowRun.updated_at.desc())
        )
        wf_row = (await self._db.execute(wf_stmt)).first()
        if wf_row is not None:
            wf_run, repo = wf_row
            context["repository"] = repo.full_name
            context["workflow_name"] = wf_run.workflow_name
            context["branch"] = wf_run.branch
            context["commit_sha"] = wf_run.commit_sha
            context["status"] = wf_run.status
            context["conclusion"] = wf_run.conclusion
            context["outcome_category"] = wf_run.outcome_category

        # Query latest persisted FailureAnalysis (avoid re-analyzing logs)
        analysis_stmt = (
            select(FailureAnalysis)
            .where(FailureAnalysis.github_run_id == pipeline_id)
            .order_by(FailureAnalysis.created_at.desc(), FailureAnalysis.id.desc())
        )
        latest_analysis = (await self._db.execute(analysis_stmt)).scalar_one_or_none()
        if latest_analysis is not None:
            context["error_summary"] = latest_analysis.error_summary
            context["analysis"] = latest_analysis.ai_result_json

        # Merge client-supplied context for fields not present in DB
        if isinstance(client_context, dict):
            for key in ("repository", "workflow_name", "branch", "commit_sha", "status", "conclusion"):
                if key not in context and client_context.get(key):
                    context[key] = client_context[key]
            if "analysis" not in context and isinstance(client_context.get("analysis"), dict):
                context["analysis"] = client_context["analysis"]
            logs_obj = client_context.get("logs")
            if isinstance(logs_obj, dict) and isinstance(logs_obj.get("relevant_excerpt"), str):
                context["log_excerpt"] = logs_obj["relevant_excerpt"]
            elif isinstance(client_context.get("log_excerpt"), str):
                context["log_excerpt"] = client_context["log_excerpt"]

        return context

    @staticmethod
    def _fallback_chat_reply(
        *,
        user_message: str,
        pipeline_id: int,
        context: dict[str, Any],
        retrieved_chunks: list[RetrievedChunk] | None = None,
    ) -> ChatLLMOutput:
        """Deterministic, context-aware fallback when LLM is unavailable or fails."""
        q = user_message.lower()
        repo = context.get("repository") or "your repository"
        workflow = context.get("workflow_name") or "CI workflow"
        analysis = context.get("analysis") if isinstance(context.get("analysis"), dict) else {}
        chunks = retrieved_chunks or []

        category = analysis.get("error_category") or "Pipeline Issue"
        root_cause = analysis.get("root_cause") or context.get("error_summary")
        component = analysis.get("affected_component") or "the failing workflow step"
        explanation = analysis.get("explanation")
        raw_fixes = analysis.get("suggested_fixes") or []
        prevention_tips = analysis.get("prevention_tips") or []

        suggestions: list[str] = []
        for fix in raw_fixes[:2]:
            if isinstance(fix, dict) and fix.get("title"):
                suggestions.append(str(fix["title"]))
        for tip in prevention_tips[:2]:
            if isinstance(tip, str) and tip not in suggestions:
                suggestions.append(tip)

        source_note = ""
        if chunks:
            sources = ", ".join(dict.fromkeys(c.source_type for c in chunks[:3]))
            source_note = f" (Retrieved context sources: {sources})"

        if not root_cause and not chunks:
            return ChatLLMOutput(
                message=(
                    f"I don't have stored failure logs, an AI diagnosis, or matching knowledge base "
                    f"chunks for pipeline Run #{pipeline_id} yet. "
                    f"Run an analysis on {repo} first so I can inspect the logs and suggest verified fixes."
                ),
                suggestions=[
                    "Trigger POST /api/analysis/{owner}/{repo}/{run_id} to extract logs and root cause.",
                    "Check the GitHub Actions run page if logs have expired.",
                ],
            )

        if not root_cause and chunks:
            top_chunk = chunks[0]
            return ChatLLMOutput(
                message=(
                    f"Confirmed pipeline logs for Run #{pipeline_id} are not available yet, "
                    f"but based on retrieved {top_chunk.source_type} context: {top_chunk.content}"
                ),
                suggestions=suggestions
                or ["Run pipeline analysis to confirm the exact failing step in this run."],
            )

        if "prevent" in q or "future" in q or "avoid" in q:
            msg = (
                f"To prevent this {category} in {repo} ({workflow}, Run #{pipeline_id}), "
                f"add automated checks around {component} before pushing changes."
            )
            if prevention_tips:
                msg += f" Specifically: {prevention_tips[0]}"
            msg += source_note
        elif "fix" in q or "solve" in q or "resolve" in q:
            first_fix = raw_fixes[0] if raw_fixes and isinstance(raw_fixes[0], dict) else None
            if first_fix:
                steps = "; ".join(first_fix.get("steps") or [])
                msg = (
                    f"Recommended fix for Run #{pipeline_id} ({category} in {component}): "
                    f"{first_fix.get('title')}. {first_fix.get('description', '')}"
                )
                if steps:
                    msg += f" Steps: {steps}"
            else:
                msg = f"Review {component} based on the confirmed root cause: {root_cause}"
            msg += source_note
        elif "simple" in q or "explain" in q:
            msg = (
                f"In simple terms, {workflow} (Run #{pipeline_id}) failed due to a {category} in {component}. "
                + (explanation or root_cause)
                + source_note
            )
        else:
            msg = (
                f"Confirmed finding for {workflow} (Run #{pipeline_id}) in {repo}: "
                f"it failed with a {category} affecting {component}. Probable root cause: {root_cause}"
                + source_note
            )

        if not suggestions:
            suggestions = [
                f"Inspect {component} and reproduce the failure locally.",
                "Verify dependencies and CI environment variables before re-running.",
            ]

        return ChatLLMOutput(message=msg, suggestions=suggestions[:4])

    async def send_message(
        self,
        *,
        request: ChatRequest,
        user_id: str,
    ) -> ChatResponse:
        """Process a user debugging message, call LLM with context, and persist both turns."""
        pipeline_context = await self._load_pipeline_context(
            request.pipeline_id, request.context
        )

        conversation: ChatConversation | None = None
        prior_messages: list[dict[str, str]] = []

        if request.conversation_id is not None:
            conv_stmt = select(ChatConversation).where(
                ChatConversation.id == request.conversation_id
            )
            conversation = (await self._db.execute(conv_stmt)).scalar_one_or_none()
            if conversation is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Conversation '{request.conversation_id}' was not found.",
                )
            if conversation.user_id != user_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You are not authorized to access this conversation.",
                )
            if conversation.pipeline_id != request.pipeline_id:
                raise HTTPException(
                    status_code=422,
                    detail="conversation_id does not belong to the specified pipeline_id.",
                )

            msg_stmt = (
                select(ChatMessage)
                .where(ChatMessage.conversation_id == conversation.id)
                .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
            )
            existing_msgs = (await self._db.execute(msg_stmt)).scalars().all()
            prior_messages = [{"role": m.role, "content": m.content} for m in existing_msgs]
        else:
            if isinstance(request.history, list):
                prior_messages = [
                    {
                        "role": str(m.get("role", "user")),
                        "content": str(m.get("content", "")),
                    }
                    for m in request.history[-6:]
                    if m.get("content")
                ]

            repo_name = pipeline_context.get("repository")
            title = sanitize_untrusted_log_text(request.message, max_chars=80).splitlines()[0]
            conversation = ChatConversation(
                id=str(uuid.uuid4()),
                user_id=user_id,
                pipeline_id=request.pipeline_id,
                repository_full_name=str(repo_name)[:201] if repo_name else None,
                title=title or f"Pipeline #{request.pipeline_id} Debugging",
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )
            self._db.add(conversation)
            await self._db.flush()

        # RAG: ingest current pipeline context & retrieve relevant chunks (permission-filtered)
        retrieved_chunks: list[RetrievedChunk] = []
        if self._rag is not None:
            await self._rag.ingest_pipeline_context(
                user_id=user_id,
                pipeline_id=request.pipeline_id,
                pipeline_context=pipeline_context,
            )
            analysis_dict = (
                pipeline_context.get("analysis")
                if isinstance(pipeline_context.get("analysis"), dict)
                else {}
            )
            retrieved_chunks = await self._rag.retrieve_relevant_context(
                query=request.message,
                user_id=user_id,
                pipeline_id=request.pipeline_id,
                repository_full_name=pipeline_context.get("repository"),
                error_type=analysis_dict.get("error_category"),
            )

        # Generate AI reply (or graceful fallback)
        analysis_source = "rule_based_fallback"
        provider = "rule_based"
        model = "deterministic-v1"
        reply_output: ChatLLMOutput | None = None

        if self._llm_client is not None:
            user_prompt = build_chat_user_prompt(
                pipeline_id=request.pipeline_id,
                user_message=request.message,
                pipeline_context=pipeline_context,
                conversation_history=prior_messages,
                retrieved_chunks=retrieved_chunks,
                max_log_chars=self._settings.max_ai_log_chars,
            )
            try:
                raw_json = await self._llm_client.generate_json(CHAT_SYSTEM_PROMPT, user_prompt)
                reply_output = ChatLLMOutput.model_validate(raw_json)
                analysis_source = "ai"
                provider = self._llm_client.provider_name
                model = self._llm_client.model_name
            except (LLMClientError, ValidationError) as exc:
                logger.warning(
                    "LLM chat failed (%s); using context-aware fallback: %s",
                    type(exc).__name__,
                    exc,
                )

        if reply_output is None:
            reply_output = self._fallback_chat_reply(
                user_message=request.message,
                pipeline_id=request.pipeline_id,
                context=pipeline_context,
                retrieved_chunks=retrieved_chunks,
            )

        now = datetime.now(timezone.utc)
        user_msg_row = ChatMessage(
            conversation_id=conversation.id,
            role="user",
            content=request.message,
            suggestions_json=None,
            created_at=now,
        )
        assistant_msg_row = ChatMessage(
            conversation_id=conversation.id,
            role="assistant",
            content=reply_output.message,
            suggestions_json=reply_output.suggestions,
            created_at=now,
        )
        conversation.updated_at = now
        self._db.add(user_msg_row)
        self._db.add(assistant_msg_row)
        await self._db.commit()

        return ChatResponse(
            conversation_id=conversation.id,
            pipeline_id=request.pipeline_id,
            message=reply_output.message,
            role="assistant",
            suggestions=reply_output.suggestions,
            analysis_source=analysis_source,  # type: ignore[arg-type]
            provider=provider,
            model=model,
            human_approval_required=True,
            created_at=now,
        )

    async def get_conversation(
        self,
        *,
        conversation_id: str,
        user_id: str,
    ) -> ConversationDetailResponse:
        """Return a conversation and its messages in chronological order."""
        conv_stmt = select(ChatConversation).where(ChatConversation.id == conversation_id)
        conversation = (await self._db.execute(conv_stmt)).scalar_one_or_none()
        if conversation is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Conversation '{conversation_id}' was not found.",
            )
        if conversation.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to access this conversation.",
            )

        msg_stmt = (
            select(ChatMessage)
            .where(ChatMessage.conversation_id == conversation.id)
            .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
        )
        rows = (await self._db.execute(msg_stmt)).scalars().all()

        return ConversationDetailResponse(
            conversation_id=conversation.id,
            pipeline_id=conversation.pipeline_id,
            repository_full_name=conversation.repository_full_name,
            title=conversation.title,
            created_at=conversation.created_at,
            updated_at=conversation.updated_at,
            messages=[
                ChatMessageItem(
                    id=m.id,
                    role=m.role,  # type: ignore[arg-type]
                    content=m.content,
                    suggestions=m.suggestions_json or [],
                    created_at=m.created_at,
                )
                for m in rows
            ],
        )

    async def list_conversations(
        self,
        *,
        pipeline_id: int,
        user_id: str,
    ) -> ConversationListResponse:
        """List all conversations for a pipeline owned by the current user."""
        stmt = (
            select(ChatConversation, func.count(ChatMessage.id))
            .outerjoin(ChatMessage, ChatMessage.conversation_id == ChatConversation.id)
            .where(
                ChatConversation.pipeline_id == pipeline_id,
                ChatConversation.user_id == user_id,
            )
            .group_by(ChatConversation.id)
            .order_by(ChatConversation.updated_at.desc())
        )
        rows = (await self._db.execute(stmt)).all()
        items = [
            ConversationSummary(
                conversation_id=conv.id,
                pipeline_id=conv.pipeline_id,
                repository_full_name=conv.repository_full_name,
                title=conv.title,
                message_count=int(msg_count),
                created_at=conv.created_at,
                updated_at=conv.updated_at,
            )
            for conv, msg_count in rows
        ]
        return ConversationListResponse(items=items, total_count=len(items))
