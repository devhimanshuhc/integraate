from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.health import DatabaseStatus
from config import logger

PGVECTOR_VERSION_QUERY = text(
    "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
)


async def get_database_status(session: AsyncSession) -> DatabaseStatus:
    try:
        result = await session.execute(PGVECTOR_VERSION_QUERY)
    except (SQLAlchemyError, OSError) as error:
        logger.warning("Database health check failed: %s", error)
        return DatabaseStatus(connected=False)

    return DatabaseStatus(connected=True, pgvector_version=result.scalar_one_or_none())
