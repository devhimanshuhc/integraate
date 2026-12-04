# Integraate AI Agents

Assignment for the **AI Agentic Engineer** role at **Integraate Innovations** (Dehradun).

A full-stack starter for building AI agents: a **Next.js** frontend talking to a **Python FastAPI** backend, backed by **PostgreSQL + pgvector** for persistence and retrieval (RAG).

## What the role asks for, and where it lives

| JD requirement | In this repo |
|---|---|
| Python APIs and backend services | `apps/server` — FastAPI, async, typed with Pydantic + mypy |
| LLM integrations (OpenAI, Anthropic, open-source) | `apps/server/app/services/` — provider clients wrapped behind services |
| Agent frameworks (LangChain / CrewAI / AutoGen) | `apps/server/app/services/` — add with `uv add <framework>` |
| Databases (PostgreSQL) | Postgres 17 via Docker, async SQLAlchemy 2 + Alembic migrations |
| RAG systems | `pgvector` extension enabled by the first migration |
| Docker and CI/CD | `docker-compose.yml`, per-app `Dockerfile`s, `.github/workflows/ci.yml` |
| Testing and evaluation | `pytest` (server), `vitest` (web), run together with `pnpm test` |

## Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 16 (App Router), React 19, TanStack Query, Tailwind CSS 4, shadcn-based `@repo/ui` |
| Backend | FastAPI, Pydantic v2, SQLAlchemy 2 (async, asyncpg), Alembic, uv |
| Database | PostgreSQL 17 + pgvector (Docker) |
| Tooling | pnpm workspaces, Turborepo, Biome (TS), Ruff + mypy (Python), lefthook, gitleaks |

## Repository layout

```
.
├── apps/
│   ├── server/                # FastAPI backend (Python, uv)
│   │   ├── app/
│   │   │   ├── main.py        # App, CORS, lifespan, /api router
│   │   │   ├── routers/       # HTTP layer — one file per feature
│   │   │   ├── services/      # Business logic, LLM + agent orchestration
│   │   │   ├── schemas/       # Pydantic request/response models
│   │   │   ├── models/        # SQLAlchemy ORM models
│   │   │   └── db/            # Engine, session dependency, Base
│   │   ├── alembic/           # Migrations
│   │   ├── tests/             # pytest
│   │   └── config.py          # Settings from env
│   └── web/                   # Next.js frontend
│       └── src/
│           ├── app/           # Routes: (main) app pages, (docs) guide
│           ├── components/    # Feature components
│           ├── queries/       # TanStack Query hooks
│           ├── services/      # API calls via ApiClient
│           └── lib/api-client.ts
├── packages/
│   ├── shared/                # @repo/shared — TS utils and types
│   ├── ui/                    # @repo/ui — component library
│   └── typescript-config/
├── docs/                      # Markdown rendered at /docs in the web app
└── docker-compose.yml         # Postgres + pgvector (and optional app containers)
```

Request flow: **Component → TanStack Query hook → Service → `ApiClient` → FastAPI router → service → database / LLM**.

## Prerequisites

- Node.js 22+ and pnpm 11 (`corepack enable`)
- [uv](https://docs.astral.sh/uv/) (installs Python 3.12 for you)
- Docker Desktop
- [Entire CLI](https://entire.com) (`brew install --cask entireio/tap/entire`)

## Getting started

```bash
# 1. Install JS + Python dependencies and build shared packages
pnpm bootstrap

# 2. Environment files
cp apps/server/.env.example apps/server/.env
cp apps/web/.env.example apps/web/.env.local

# 3. Start Postgres (pgvector) and run migrations
pnpm db:up
pnpm db:migrate

# 4. Run web + server
pnpm dev
```

| Service | URL |
|---|---|
| Web app | http://localhost:3000 |
| API | http://localhost:8000 |
| API docs (Swagger) | http://localhost:8000/docs |
| Health check | http://localhost:8000/api/health |
| Postgres | `postgresql://integraate:integraate@localhost:5432/integraate` |

The dashboard at http://localhost:3000 calls `/api/health` and shows whether the API, database and pgvector are up.

### Run everything in Docker

```bash
docker compose --profile app up --build
```

This builds the `server` and `web` images and runs them alongside Postgres. The server container applies migrations on start.

## Environment variables

**`apps/server/.env`**

| Variable | Default | Purpose |
|---|---|---|
| `APP_NAME` | `Integraate AI Agents API` | Title shown in Swagger |
| `DEBUG` | `false` | FastAPI debug mode |
| `LOG_LEVEL` | `INFO` | Logger level |
| `DATABASE_URL` | `postgresql+asyncpg://integraate:integraate@localhost:5432/integraate` | Async SQLAlchemy URL |
| `CORS_ORIGINS` | `["http://localhost:3000"]` | Allowed browser origins (JSON list) |

Add LLM keys (for example `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`) to `config.py` and `.env.example` when you add those integrations.

**`apps/web/.env.local`**

| Variable | Default | Purpose |
|---|---|---|
| `NEXT_PUBLIC_APP_URL` | `http://localhost:3000` | Public URL of the web app |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | FastAPI base URL |

**Docker Compose** reads `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` and `POSTGRES_PORT` from your shell or a root `.env`. Each defaults to `integraate` (port `5432`).

## Commands

Run from the repo root.

| Command | What it does |
|---|---|
| `pnpm bootstrap` | `pnpm install`, build shared packages, `uv sync` for the server |
| `pnpm dev` | Start web (:3000) and server (:8000) with hot reload |
| `pnpm db:up` / `pnpm db:down` | Start or stop the Postgres container |
| `pnpm db:migrate` | Apply Alembic migrations |
| `pnpm --filter server db:revision "<message>"` | Autogenerate a migration from model changes |
| `pnpm test` | Vitest (web) + pytest (server) |
| `pnpm typecheck` | `tsc` for TS packages, `mypy` for the server |
| `pnpm lint` | Biome check (TS/JSON/CSS) |
| `pnpm ready` | Biome fix + typecheck + Ruff fix/format. Run this before every commit |
| `pnpm build` | Production build |

## Adding a backend feature

1. Schema: `apps/server/app/schemas/<feature>.py` (Pydantic request/response).
2. Model (if it persists data): `apps/server/app/models/<feature>.py`, export it from `app/models/__init__.py`, then `pnpm --filter server db:revision "<message>"` and `pnpm db:migrate`.
3. Service: `apps/server/app/services/<feature>_service.py`, where the logic and LLM/agent calls go.
4. Router: `apps/server/app/routers/<feature>.py`, registered on `api_router` in `app/routers/__init__.py`.
5. Test: `apps/server/tests/test_<feature>.py`.
6. Frontend: type in `src/types`, service in `src/services`, query hook in `src/queries`, then the component.

Python dependencies: `cd apps/server && uv add <package>` (never pip).

## Agent session capture (Entire)

[Entire](https://entire.com) records every Claude Code session as a checkpoint linked to the commit it produced (`Entire-Checkpoint` trailer). Checkpoints are stored as `refs/entire/checkpoints/*` and pushed with `git push`, so the reasoning behind each commit travels with the code. Settings live in `.entire/settings.json` and the Claude Code hooks in `.claude/settings.json`.

```bash
entire enable --agent claude-code   # once per clone
entire status                       # active sessions
entire checkpoint list              # checkpoints on this branch
entire checkpoint explain <id>      # prompt, transcript and files behind a checkpoint
```

Checkpoints contain agent transcripts, so keep the remote private. If Lefthook reinstalls hooks over Entire's, run `entire enable` again.

## AI agent instructions

Coding-agent rules live in [`AGENTS.md`](AGENTS.md) (mirrored to `CLAUDE.md` and `.cursor/rules/project-rules.mdc`), with focused skills under `.agents/skills/`:

| Skill | Use for |
|---|---|
| `backend` | FastAPI routers, services, schemas, models, migrations |
| `frontend` | Next.js components, hooks, services, queries |
| `react-query` | Data-fetching and mutation hooks |
| `forms` | react-hook-form + Zod forms |
| `frontend-testing` | Vitest tests and coverage |
