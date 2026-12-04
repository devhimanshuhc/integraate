# Server — FastAPI

Backend for the Integraate Innovations AI agent assignment. See the [root README](../../README.md) for the full setup.

```bash
uv sync                       # install deps (Python 3.12 via uv)
cp .env.example .env
uv run alembic upgrade head   # needs Postgres: `pnpm db:up` from the repo root
uv run uvicorn app.main:app --reload --port 8000
```

- Swagger: http://localhost:8000/docs
- Health: http://localhost:8000/api/health

```bash
uv run pytest                 # tests + coverage
uv run ruff check --fix . && uv run ruff format .
uv run mypy app config.py
uv run alembic revision --autogenerate -m "<message>"
```

Conventions: [`.agents/skills/backend/SKILL.md`](../../.agents/skills/backend/SKILL.md).
