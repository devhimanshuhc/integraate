from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db_session
from app.schemas.health import HealthResponse
from app.services.health_service import get_database_status

router = APIRouter(prefix="/health", tags=["health"])


@router.get("", response_model=HealthResponse)
async def health(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> HealthResponse:
    database = await get_database_status(session)
    return HealthResponse(status="ok", database=database)
