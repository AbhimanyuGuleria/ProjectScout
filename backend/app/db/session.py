from dataclasses import dataclass
from functools import lru_cache

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings, get_settings

logger = structlog.get_logger(__name__)

_PGVECTOR_VERSION_SQL = text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")


@dataclass(frozen=True, slots=True)
class DatabaseReadiness:
    database: bool
    pgvector: bool
    pgvector_version: str | None = None
    error: str | None = None


def create_engine_from_settings(settings: Settings) -> AsyncEngine:
    return create_async_engine(settings.database_url, pool_pre_ping=True)


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)


@lru_cache
def get_engine() -> AsyncEngine:
    """Process-wide engine for CLI and worker entrypoints."""
    return create_engine_from_settings(get_settings())


async def dispose_engine() -> None:
    """Dispose of the cached engine if it was created in this process."""
    if get_engine.cache_info().currsize == 0:
        return
    engine = get_engine()
    await engine.dispose()
    get_engine.cache_clear()


async def check_database_ready(engine: AsyncEngine | None = None) -> DatabaseReadiness:
    """Check database connectivity and confirm the pgvector extension is installed."""
    active_engine = engine or get_engine()
    try:
        async with active_engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
            version = (await connection.execute(_PGVECTOR_VERSION_SQL)).scalar_one_or_none()
    except Exception as exc:
        logger.warning("database.readiness_failed", error_type=type(exc).__name__)
        return DatabaseReadiness(
            database=False,
            pgvector=False,
            error="database_unavailable",
        )

    if version is None:
        return DatabaseReadiness(
            database=True,
            pgvector=False,
            error="pgvector_missing",
        )

    return DatabaseReadiness(
        database=True,
        pgvector=True,
        pgvector_version=str(version),
    )
