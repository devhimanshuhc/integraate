from typing import Literal

from pydantic import BaseModel


class DatabaseStatus(BaseModel):
    connected: bool
    pgvector_version: str | None = None


class HealthResponse(BaseModel):
    status: Literal["ok"]
    database: DatabaseStatus
