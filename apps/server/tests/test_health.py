from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.db.session import get_db_session
from app.main import app


def override_session(session: AsyncMock):
    async def _get_session():
        yield session

    app.dependency_overrides[get_db_session] = _get_session


def test_health_reports_pgvector_version(client: TestClient):
    result = MagicMock()
    result.scalar_one_or_none.return_value = "0.8.0"
    override_session(AsyncMock(execute=AsyncMock(return_value=result)))

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "database": {"connected": True, "pgvector_version": "0.8.0"},
    }


def test_health_reports_database_down(client: TestClient):
    failure = OperationalError("SELECT 1", {}, Exception("down"))
    override_session(AsyncMock(execute=AsyncMock(side_effect=failure)))

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["database"] == {
        "connected": False,
        "pgvector_version": None,
    }
