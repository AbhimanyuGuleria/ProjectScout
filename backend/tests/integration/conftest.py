import asyncio
import os
from collections.abc import AsyncIterator, Callable
from typing import Any

import pytest
from argon2 import PasswordHasher
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.config import Settings
from app.core.security import build_password_hasher
from app.db.session import create_session_factory
from app.main import create_app
from tests.conftest import build_test_settings
from tests.integration.support import (
    CapturingDelivery,
    clear_dynamic_tables,
    prepare_database,
)


@pytest.fixture(scope="session")
def database_url() -> str:
    """Migrated and seeded database used by integration tests."""
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    asyncio.run(prepare_database(url))
    return url


@pytest.fixture
def fast_password_hasher() -> PasswordHasher:
    """Low-cost Argon2 parameters so tests stay fast."""
    return build_password_hasher(time_cost=1, memory_cost=1024)


@pytest.fixture
def delivery() -> CapturingDelivery:
    return CapturingDelivery()


@pytest.fixture
def test_settings(database_url: str) -> Settings:
    return build_test_settings(database_url=database_url, cookie_secure=False)


@pytest.fixture
async def db_engine(database_url: str) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(database_url, poolclass=NullPool)
    yield engine
    await engine.dispose()


@pytest.fixture
def session_factory(
    db_engine: AsyncEngine,
) -> async_sessionmaker[AsyncSession]:
    return create_session_factory(db_engine)


@pytest.fixture(autouse=True)
async def clean_database(db_engine: AsyncEngine) -> None:
    await clear_dynamic_tables(db_engine)


@pytest.fixture
async def app(
    test_settings: Settings,
    fast_password_hasher: PasswordHasher,
    delivery: CapturingDelivery,
) -> AsyncIterator[FastAPI]:
    application = create_app(
        test_settings,
        password_hasher=fast_password_hasher,
        token_delivery=delivery,
    )
    yield application
    await application.state.engine.dispose()


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as http_client:
        yield http_client


@pytest.fixture
async def client_factory(
    database_url: str,
    fast_password_hasher: PasswordHasher,
    delivery: CapturingDelivery,
) -> AsyncIterator[Callable[..., Any]]:
    """Build extra clients backed by the same database with custom settings."""
    opened: list[tuple[AsyncClient, FastAPI]] = []

    async def _make(**overrides: object) -> AsyncClient:
        settings = build_test_settings(
            database_url=database_url,
            cookie_secure=False,
            **overrides,
        )
        application = create_app(
            settings,
            password_hasher=fast_password_hasher,
            token_delivery=delivery,
        )
        transport = ASGITransport(app=application)
        http_client = AsyncClient(transport=transport, base_url="http://testserver")
        await http_client.__aenter__()
        opened.append((http_client, application))
        return http_client

    yield _make
    for http_client, application in opened:
        await http_client.__aexit__(None, None, None)
        await application.state.engine.dispose()
