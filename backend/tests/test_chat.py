"""Tests for the AI Debugging Chatbot endpoints, persistence, context, and security."""

from datetime import datetime, timezone
import json

import httpx
import pytest

from app.ai.llm_client import GeminiLLMClient
from app.api.dependencies import get_llm_client
from app.core.config import Settings
from app.database.connection import get_db_session
from app.models.analysis import FailureAnalysis
from app.models.chat import ChatConversation, ChatMessage
from app.models.repository import Repository
from app.models.workflow import WorkflowRun


def _test_settings() -> Settings:
    return Settings(
        environment="test",
        github_token="ghp_testtoken12345678901234567890",
        llm_provider="gemini",
        gemini_api_key="AIzaTestKey12345678901234567890123456",
        llm_max_retries=0,
    )


class _Result:
    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        return self._value

    def first(self):
        return self._value

    def scalars(self):
        return self

    def all(self):
        return self._value


class InMemoryChatDb:
    """In-memory async SQLAlchemy session double supporting chat, workflow, and analysis queries."""

    def __init__(self, *, seed_analysis: bool = True) -> None:
        now = datetime.now(timezone.utc)
        self.repositories: list[Repository] = []
        self.workflow_runs: list[WorkflowRun] = []
        self.analyses: list[FailureAnalysis] = []
        self.conversations: list[ChatConversation] = []
        self.messages: list[ChatMessage] = []
        self._msg_seq = 0
        self._pending: list[object] = []

        if seed_analysis:
            repo = Repository(
                id=1,
                github_repo_id=202,
                owner="octocat",
                name="hello-world",
                full_name="octocat/hello-world",
                default_branch="main",
                html_url="https://github.com/octocat/hello-world",
                is_private=False,
                created_at=now,
                updated_at=now,
            )
            wf_run = WorkflowRun(
                id=1,
                repository_id=1,
                github_run_id=123,
                workflow_name="Backend CI",
                run_number=10,
                branch="backend",
                commit_sha="abc1234",
                status="completed",
                conclusion="failure",
                outcome_category="failed",
                html_url="https://github.com/octocat/hello-world/actions/runs/123",
                created_at=now,
                updated_at=now,
            )
            analysis = FailureAnalysis(
                id=1,
                repository_id=1,
                workflow_run_id=1,
                github_run_id=123,
                error_category="Dependency Error",
                root_cause="Missing Python package 'httpx' in requirements.txt.",
                severity="high",
                confidence=0.92,
                affected_component="requirements.txt",
                error_summary="ModuleNotFoundError: No module named 'httpx'",
                analysis_source="ai",
                provider="gemini",
                model="gemini-2.0-flash",
                evidence_sufficient=True,
                human_approval_required=True,
                ai_result_json={
                    "error_category": "Dependency Error",
                    "root_cause": "Missing Python package 'httpx' in requirements.txt.",
                    "severity": "high",
                    "confidence": 0.92,
                    "affected_component": "requirements.txt",
                    "explanation": "Pytest failed during import because httpx is not installed.",
                    "suggested_fixes": [
                        {
                            "title": "Add httpx to requirements.txt",
                            "description": "Declare httpx>=0.27.2 in requirements.txt",
                            "steps": ["Add httpx to requirements.txt", "Re-run CI"],
                            "risk_level": "low",
                        }
                    ],
                    "prevention_tips": ["Run pip check in CI"],
                },
                created_at=now,
            )
            self.repositories.append(repo)
            self.workflow_runs.append(wf_run)
            self.analyses.append(analysis)

    def add(self, obj: object) -> None:
        self._pending.append(obj)

    async def flush(self) -> None:
        for obj in self._pending:
            if isinstance(obj, ChatConversation):
                if obj not in self.conversations:
                    self.conversations.append(obj)
            elif isinstance(obj, ChatMessage):
                if obj.id is None:
                    self._msg_seq += 1
                    obj.id = self._msg_seq
                if obj not in self.messages:
                    self.messages.append(obj)
        self._pending.clear()

    async def commit(self) -> None:
        await self.flush()

    async def execute(self, stmt):
        sql = str(stmt)
        compiled = stmt.compile()
        params = list(compiled.params.values())

        if "FROM workflow_runs" in sql and "JOIN repositories" in sql:
            target_run_id = params[0] if params else None
            for wf in self.workflow_runs:
                if wf.github_run_id == target_run_id:
                    repo = next(r for r in self.repositories if r.id == wf.repository_id)
                    return _Result((wf, repo))
            return _Result(None)

        if "FROM failure_analyses" in sql:
            target_run_id = params[0] if params else None
            matches = [a for a in self.analyses if a.github_run_id == target_run_id]
            return _Result(matches[-1] if matches else None)

        if "FROM chat_conversations" in sql and "LEFT OUTER JOIN chat_messages" in sql:
            target_pipeline, target_user = params[0], params[1]
            rows = []
            for conv in self.conversations:
                if conv.pipeline_id == target_pipeline and conv.user_id == target_user:
                    count = sum(1 for m in self.messages if m.conversation_id == conv.id)
                    rows.append((conv, count))
            return _Result(rows)

        if "FROM chat_conversations" in sql:
            target_id = params[0] if params else None
            match = next((c for c in self.conversations if c.id == target_id), None)
            return _Result(match)

        if "FROM chat_messages" in sql:
            target_conv_id = params[0] if params else None
            msgs = [m for m in self.messages if m.conversation_id == target_conv_id]
            return _Result(msgs)

        return _Result(None)


@pytest.mark.asyncio
async def test_create_conversation_follow_up_and_history(app, client):
    """Test creating a conversation, follow-up context, history retrieval, and listing."""
    db = InMemoryChatDb(seed_analysis=True)
    captured_prompts: list[str] = []

    def gemini_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        user_text = body["contents"][0]["parts"][0]["text"]
        captured_prompts.append(user_text)

        if len(captured_prompts) == 1:
            reply_obj = {
                "message": "Your pipeline failed because a required Python dependency (httpx) was missing.",
                "suggestions": [
                    "Add httpx to requirements.txt.",
                    "Ensure dependencies are installed in GitHub Actions.",
                ],
            }
        else:
            reply_obj = {
                "message": "To prevent this in the future, run pip check in CI before tests.",
                "suggestions": ["Add a dependency check step in your workflow."],
            }

        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": json.dumps(reply_obj)}]}}]},
        )

    llm_http = httpx.AsyncClient(transport=httpx.MockTransport(gemini_handler))
    gemini_client = GeminiLLMClient(settings=_test_settings(), http_client=llm_http)

    async def override_db():
        yield db

    app.dependency_overrides[get_db_session] = override_db
    app.dependency_overrides[get_llm_client] = lambda: gemini_client

    # 1. Create new conversation
    res1 = await client.post(
        "/api/ai/chat",
        json={"pipeline_id": 123, "message": "Why did my pipeline fail?", "conversation_id": None},
    )
    assert res1.status_code == 200
    data1 = res1.json()
    conv_id = data1["conversation_id"]
    assert conv_id
    assert data1["role"] == "assistant"
    assert data1["analysis_source"] == "ai"
    assert "httpx" in data1["message"]
    assert len(data1["suggestions"]) == 2

    # Verify DB analysis context was injected into prompt
    assert "Missing Python package 'httpx'" in captured_prompts[0]
    assert "octocat/hello-world" in captured_prompts[0]

    # 2. Follow-up question using conversation_id
    res2 = await client.post(
        "/api/ai/chat",
        json={
            "pipeline_id": 123,
            "message": "How can I prevent this in the future?",
            "conversation_id": conv_id,
        },
    )
    await llm_http.aclose()
    assert res2.status_code == 200
    data2 = res2.json()
    assert data2["conversation_id"] == conv_id
    # Follow-up prompt must include previous conversation turns
    assert "Developer: Why did my pipeline fail?" in captured_prompts[1]

    # 3. Retrieve chronological history
    hist_res = await client.get(f"/api/ai/chat/{conv_id}")
    assert hist_res.status_code == 200
    hist = hist_res.json()
    assert hist["conversation_id"] == conv_id
    assert len(hist["messages"]) == 4
    assert [m["role"] for m in hist["messages"]] == ["user", "assistant", "user", "assistant"]

    # 4. List conversations for pipeline
    list_res = await client.get("/api/ai/chat/conversations?pipeline_id=123")
    assert list_res.status_code == 200
    listed = list_res.json()
    assert listed["total_count"] == 1
    assert listed["items"][0]["conversation_id"] == conv_id
    assert listed["items"][0]["message_count"] == 4


@pytest.mark.asyncio
async def test_chat_validation_and_error_cases(app, client):
    """Test empty messages, invalid pipeline_id, missing conversation_id, and unauthorized access."""
    db = InMemoryChatDb(seed_analysis=True)

    async def override_db():
        yield db

    app.dependency_overrides[get_db_session] = override_db
    app.dependency_overrides[get_llm_client] = lambda: None

    # Empty message -> 422
    empty_res = await client.post("/api/ai/chat", json={"pipeline_id": 123, "message": "   "})
    assert empty_res.status_code == 422

    # Invalid pipeline_id -> 422
    bad_pipe_res = await client.post(
        "/api/ai/chat", json={"pipeline_id": 0, "message": "Why did it fail?"}
    )
    assert bad_pipe_res.status_code == 422

    # Nonexistent conversation_id -> 404
    missing_conv = await client.post(
        "/api/ai/chat",
        json={"pipeline_id": 123, "message": "Follow up", "conversation_id": "nonexistent-id"},
    )
    assert missing_conv.status_code == 404

    missing_hist = await client.get("/api/ai/chat/nonexistent-id")
    assert missing_hist.status_code == 404

    # Create conversation as user-a, then attempt access as user-b -> 403
    create_res = await client.post(
        "/api/ai/chat",
        headers={"X-User-Id": "user-a"},
        json={"pipeline_id": 123, "message": "Why did it fail?"},
    )
    assert create_res.status_code == 200
    conv_id = create_res.json()["conversation_id"]

    unauth_hist = await client.get(
        f"/api/ai/chat/{conv_id}",
        headers={"X-User-Id": "user-b"},
    )
    assert unauth_hist.status_code == 403

    unauth_post = await client.post(
        "/api/ai/chat",
        headers={"X-User-Id": "user-b"},
        json={"pipeline_id": 123, "message": "Follow up", "conversation_id": conv_id},
    )
    assert unauth_post.status_code == 403


@pytest.mark.asyncio
async def test_chat_llm_failure_and_missing_context_graceful_fallback(app, client):
    """LLM errors and missing pipeline context degrade gracefully without crashing."""
    db = InMemoryChatDb(seed_analysis=False)

    def failing_gemini_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": "Service Unavailable"})

    llm_http = httpx.AsyncClient(transport=httpx.MockTransport(failing_gemini_handler))
    gemini_client = GeminiLLMClient(settings=_test_settings(), http_client=llm_http)

    async def override_db():
        yield db

    app.dependency_overrides[get_db_session] = override_db
    app.dependency_overrides[get_llm_client] = lambda: gemini_client

    res = await client.post(
        "/api/ai/chat",
        json={"pipeline_id": 99999, "message": "Why did my pipeline fail?"},
    )
    await llm_http.aclose()

    assert res.status_code == 200
    body = res.json()
    assert body["analysis_source"] == "rule_based_fallback"
    assert body["provider"] == "rule_based"
    assert "99999" in body["message"]
    assert len(body["suggestions"]) > 0
