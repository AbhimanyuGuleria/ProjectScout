import os
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.db.session import check_database_ready

pytestmark = pytest.mark.integration


@pytest.fixture
async def db_engine() -> AsyncIterator[AsyncEngine]:
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")

    engine = create_async_engine(url, pool_pre_ping=True)
    try:
        async with engine.begin() as connection:
            await connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        yield engine
    finally:
        await engine.dispose()


async def test_check_database_ready_reports_pgvector(db_engine: AsyncEngine) -> None:
    readiness = await check_database_ready(db_engine)

    assert readiness.database is True
    assert readiness.pgvector is True
    assert readiness.pgvector_version
    assert readiness.error is None


async def test_pgvector_cosine_distance_query(db_engine: AsyncEngine) -> None:
    async with db_engine.connect() as connection, connection.begin():
        await connection.execute(
            text(
                "CREATE TEMP TABLE vector_probe ("
                "id integer PRIMARY KEY, "
                "embedding vector(3) NOT NULL"
                ") ON COMMIT DROP"
            )
        )
        await connection.execute(
            text(
                "INSERT INTO vector_probe (id, embedding) VALUES "
                "(1, '[1,0,0]'), (2, '[0,1,0]'), (3, '[0.8,0.2,0]')"
            )
        )
        nearest = (
            await connection.execute(
                text(
                    "SELECT id FROM vector_probe "
                    "ORDER BY embedding <=> CAST(:query AS vector) LIMIT 1"
                ),
                {"query": "[0.9,0.1,0]"},
            )
        ).scalar_one()

    assert nearest == 1
