# LaunchLoop Backend

AI-powered CI/CD pipeline failure detection, log analysis, and root cause diagnosis backend built with **FastAPI**, **SQLAlchemy (async)**, **PostgreSQL**, **Alembic**, **HTTPX**, and modular LLM providers (**Gemini** / **OpenAI**) with deterministic rule-based fallback.

---

## 1. Project Architecture

```
backend/
├── app/
│   ├── main.py                 # FastAPI app, lifespan, CORS, Swagger (/docs)
│   ├── core/
│   │   ├── config.py           # Pydantic Settings (.env configuration)
│   │   ├── security.py         # Identifier validation, secret redaction, prompt-injection filtering
│   │   └── logging.py          # Structured logging with automatic secret redaction
│   ├── api/
│   │   ├── dependencies.py     # FastAPI DI providers
│   │   └── routes/
│   │       ├── health.py       # GET /api/health
│   │       ├── github.py       # GitHub repository endpoints
│   │       ├── workflows.py    # Workflow runs & log extraction endpoints
│   │       └── analysis.py     # AI analysis & history endpoints
│   ├── services/
│   │   ├── github_service.py   # GitHub REST API v3 async client
│   │   ├── workflow_service.py # Workflow monitoring, failure & job/step detection
│   │   ├── log_service.py      # Safe ZIP log extraction & error pattern matching
│   │   └── analysis_service.py # Orchestration & PostgreSQL persistence
│   ├── ai/
│   │   ├── llm_client.py       # Modular Gemini & OpenAI REST clients
│   │   ├── prompts.py          # System/user prompts with untrusted-log delimiters
│   │   └── error_analyzer.py   # Pydantic-validated AI diagnosis + rule-based fallback
│   ├── models/                 # SQLAlchemy ORM models (Repository, WorkflowRun, FailureAnalysis)
│   ├── schemas/                # Pydantic request/response schemas
│   └── database/               # Async engine, session factory, DeclarativeBase
├── alembic/                    # Database migrations (0001_initial_schema.py)
├── tests/                      # Pytest suite (mocked GitHub & LLM APIs)
├── .env.example
├── .gitignore
├── requirements.txt
├── Dockerfile
└── docker-compose.yml
```

### Human-in-the-Loop & Security Design
- LaunchLoop **never** autonomously pushes code, merges pull requests, executes shell commands, or deploys changes.
- Every analysis response explicitly sets `human_approval_required: true`.
- GitHub tokens and LLM API keys are read from environment variables via `SecretStr`, never logged, and never stored in PostgreSQL.
- Workflow logs are treated as untrusted input: secrets are redacted and prompt-injection phrases are neutralized before sending excerpts to an LLM.

---

## 2. Prerequisites

- Python **3.11+**
- PostgreSQL **14+** (or Docker + Docker Compose)
- GitHub Personal Access Token (for live GitHub API calls)
- Google Gemini API key or OpenAI API key (optional; falls back to rule-based analysis when omitted)

---

## 3. Installation & Environment Configuration

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and configure:
- `DATABASE_URL` / `DATABASE_SYNC_URL`: PostgreSQL connection strings
- `GITHUB_TOKEN`: GitHub Personal Access Token (`repo`, `actions:read` / `workflow` scope for private repos)
- `LLM_PROVIDER`: `gemini`, `openai`, or `none`
- `GEMINI_API_KEY` (if `LLM_PROVIDER=gemini`) or `OPENAI_API_KEY` (if `LLM_PROVIDER=openai`)

---

## 4. Database Setup & Migrations

Start PostgreSQL (or run `docker compose up -d postgres`), then apply migrations:

```bash
cd backend
alembic upgrade head
```

---

## 5. Running the Backend

```bash
cd backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Interactive Swagger UI is available at: `http://localhost:8000/docs`

Or run the full stack with Docker Compose:

```bash
cd backend
docker compose up --build
```

---

## 6. Running Tests

Unit and API tests mock external GitHub and LLM calls so no live credentials are required:

```bash
cd backend
pytest tests/ -v
```

---

## 7. REST API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Service health, readiness flags, and human-approval policy |
| `GET` | `/api/github/repositories` | List authenticated user's GitHub repositories (paginated) |
| `GET` | `/api/github/repositories/{owner}/{repo}` | Get repository details |
| `GET` | `/api/workflows/{owner}/{repo}` | List GitHub Actions workflow definitions |
| `GET` | `/api/workflows/{owner}/{repo}/runs` | List & classify workflow runs (`failed`, `success`, `cancelled`, `in_progress`) |
| `GET` | `/api/workflows/{owner}/{repo}/runs/{run_id}` | Get workflow run details with failed jobs and steps |
| `GET` | `/api/workflows/{owner}/{repo}/runs/{run_id}/logs` | Download, sanitize, and extract error patterns from run logs |
| `POST` | `/api/analysis/{owner}/{repo}/{run_id}` | Run AI (or rule-based fallback) diagnosis and persist to DB |
| `GET` | `/api/analysis/{analysis_id}` | Retrieve a stored analysis by ID |
| `GET` | `/api/analysis/{owner}/{repo}/history` | Get paginated failure analysis history for a repository |
| `POST` | `/api/ai/chat` | Send a context-aware debugging message and persist the turn |
| `GET` | `/api/ai/chat/conversations` | List conversations for a `pipeline_id` |
| `GET` | `/api/ai/chat/{conversation_id}` | Retrieve chronological messages for a conversation |

### AI Debugging Chatbot Contract

`POST /api/ai/chat`
```json
{
  "pipeline_id": 123,
  "message": "Why did my pipeline fail?",
  "conversation_id": null
}
```
Response:
```json
{
  "conversation_id": "generated-uuid",
  "pipeline_id": 123,
  "message": "Your pipeline failed because a required Python dependency was missing.",
  "role": "assistant",
  "suggestions": [
    "Add the missing dependency to requirements.txt.",
    "Ensure dependencies are installed in GitHub Actions."
  ],
  "analysis_source": "ai",
  "provider": "gemini",
  "model": "gemini-2.0-flash",
  "human_approval_required": true,
  "created_at": "2026-12-28T07:30:00Z"
}
```
