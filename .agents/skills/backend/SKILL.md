---
name: backend
description: Backend conventions for apps/server — FastAPI project layout, routers, services, Pydantic schemas, async SQLAlchemy + Alembic on Postgres/pgvector, settings, and pytest. Use when writing any FastAPI backend code, adding endpoints, services, models, migrations, LLM or agent logic in apps/server.
---

# Backend Conventions (FastAPI + uv)

## Layout

```
apps/server/
├── config.py               # Settings (pydantic-settings) — every env var lives here
├── app/
│   ├── main.py             # FastAPI app, CORS, lifespan, mounts api_router
│   ├── routers/
│   │   ├── __init__.py     # api_router (prefix /api) — register every router here
│   │   └── health.py
│   ├── services/           # Business logic, LLM calls, agent orchestration
│   ├── schemas/            # Pydantic request/response models
│   ├── models/             # SQLAlchemy ORM models (extend app.db.base.Base)
│   └── db/
│       ├── base.py         # DeclarativeBase
│       └── session.py      # async engine + get_db_session dependency
├── alembic/                # Migrations (async env.py)
└── tests/                  # pytest, `client` fixture in conftest.py
```

One feature = one router file + one service file + its schemas (+ models if it persists data). Name them after the feature: `routers/agents.py`, `services/agent_service.py`, `schemas/agent.py`, `models/agent_run.py`.

## Adding an Endpoint

```python
# app/schemas/agent.py
class AgentRunRequest(BaseModel):
    prompt: str = Field(min_length=1)


class AgentRunResponse(BaseModel):
    id: UUID
    output: str
```

```python
# app/routers/agents.py
router = APIRouter(prefix="/agents", tags=["agents"])


@router.post("/run", response_model=AgentRunResponse)
async def run_agent(
    payload: AgentRunRequest,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AgentRunResponse:
    return await agent_service.run(session, payload)
```

```python
# app/routers/__init__.py
api_router.include_router(agents.router)
```

Rules:
- Routers only parse input, call a service, and return a schema. No queries or LLM calls in routers.
- Always set `response_model`. Never return ORM objects or untyped dicts.
- Use `Annotated[..., Depends(...)]` for dependencies.
- Raise `HTTPException(status_code=..., detail="...")` for client errors. The web `ApiClient` shows `detail` to the user.

## Services

- Plain async functions (or a small class when state is shared). Keep each under ~20 lines; extract helpers.
- Services take the `AsyncSession` and plain data as arguments, which keeps them testable.
- LLM providers, agent frameworks (LangChain / LangGraph / CrewAI / AutoGen) and tools are wrapped behind a service so routers never import them directly.
- Northwind consolidation logic (loaders, FX, journals, eliminations, statements) also follows the `consolidation` skill: `Decimal` money, string account codes, source-row provenance, no LLM on the figure path. Routers only expose its results.

## Settings

```python
# config.py
class Settings(BaseSettings):
    OPENAI_API_KEY: str = Field(default="")
```

- Add every new env var to `Settings` **and** `apps/server/.env.example`.
- Import with `from config import config`. Never read `os.environ` directly. Never commit `.env`.

## Database

- Local Postgres 17 + pgvector: `pnpm db:up` (root `docker-compose.yml`).
- Models extend `Base` and are exported from `app/models/__init__.py` so Alembic autogenerate sees them.
- Vector columns: `from pgvector.sqlalchemy import Vector` → `embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM))`.
- Migrations:

```bash
pnpm --filter server db:revision "add agent runs"   # autogenerate, then review the file
pnpm db:migrate                                     # alembic upgrade head
```

Never edit a migration that has been applied; add a new one.

## Testing

- `tests/conftest.py` provides `client` (a `TestClient`) and clears `app.dependency_overrides` after each test.
- Override `get_db_session` or service functions instead of hitting the real DB or a real LLM.
- Run: `pnpm --filter server test` (or `uv run pytest` inside `apps/server`).

## Commands (from repo root)

| Command | What it does |
|---|---|
| `pnpm --filter server dev` | uvicorn with reload on :8000 |
| `pnpm --filter server lint:fix` | ruff fix + format |
| `pnpm --filter server typecheck` | mypy |
| `pnpm --filter server test` | pytest with coverage |
| `cd apps/server && uv add <pkg>` | add a dependency (never pip) |
