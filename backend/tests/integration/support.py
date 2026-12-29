"""Helpers shared by integration tests (real PostgreSQL + pgvector)."""

import asyncio
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from alembic import command
from alembic.config import Config
from httpx import AsyncClient, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.security import CSRF_COOKIE_NAME, SESSION_COOKIE_NAME
from app.db.seed import seed_taxonomy
from app.db.session import create_session_factory
from app.models.enums import AuthTokenType

BACKEND_DIR = Path(__file__).resolve().parents[2]
alembic_ini_path = str(BACKEND_DIR / "alembic.ini")

DEFAULT_PASSWORD = "correct horse battery staple"


@dataclass(slots=True)
class DeliveredToken:
    email: str
    token_type: AuthTokenType
    token: str
    expires_at: datetime


class CapturingDelivery:
    """Test adapter that captures the raw single-use tokens handed to delivery."""

    def __init__(self) -> None:
        self.events: list[DeliveredToken] = []

    async def deliver(
        self,
        *,
        email: str,
        token_type: AuthTokenType,
        token: str,
        expires_at: datetime,
    ) -> None:
        self.events.append(
            DeliveredToken(
                email=email,
                token_type=token_type,
                token=token,
                expires_at=expires_at,
            )
        )


def alembic_config(database_url: str) -> Config:
    config = Config(alembic_ini_path)
    config.attributes["database_url"] = database_url
    return config


async def run_alembic(
    database_url: str,
    action: Literal["upgrade", "downgrade", "check"],
    revision: str = "head",
) -> None:
    config = alembic_config(database_url)
    if action == "upgrade":
        await asyncio.to_thread(command.upgrade, config, revision)
    elif action == "downgrade":
        await asyncio.to_thread(command.downgrade, config, revision)
    else:
        await asyncio.to_thread(command.check, config)


async def ensure_vector_extension(database_url: str) -> None:
    engine = create_async_engine(database_url, poolclass=NullPool)
    try:
        async with engine.begin() as connection:
            await connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    finally:
        await engine.dispose()


async def prepare_database(database_url: str) -> None:
    """Bring the test database to the latest migration and seed taxonomy."""
    await ensure_vector_extension(database_url)
    await run_alembic(database_url, "upgrade", "head")
    engine = create_async_engine(database_url, poolclass=NullPool)
    try:
        session_factory = create_session_factory(engine)
        async with session_factory() as session:
            await seed_taxonomy(session)
    finally:
        await engine.dispose()


async def clear_dynamic_tables(engine: AsyncEngine) -> None:
    """Clear per-test data while leaving the canonical taxonomy in place.

    Uses DELETEs (which cascade through the schema) instead of TRUNCATE: on the
    Windows test PostgreSQL instance TRUNCATE takes seconds per table set while
    these cascading deletes complete in milliseconds.
    """
    async with engine.begin() as connection:
        for statement in (
            "DELETE FROM projects",
            "DELETE FROM users",
            "DELETE FROM jobs",
            "DELETE FROM connector_cache",
            "DELETE FROM rate_limit_counters",
        ):
            await connection.execute(text(statement))


async def register(
    client: AsyncClient,
    email: str,
    password: str = DEFAULT_PASSWORD,
    *,
    headers: dict[str, str] | None = None,
) -> Response:
    return await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password},
        headers=headers,
    )


async def login(
    client: AsyncClient,
    email: str,
    password: str = DEFAULT_PASSWORD,
    *,
    headers: dict[str, str] | None = None,
) -> Response:
    return await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
        headers=headers,
    )


def csrf_headers(client: AsyncClient) -> dict[str, str]:
    token = client.cookies.get(CSRF_COOKIE_NAME)
    assert token, "CSRF cookie was not set"
    return {"X-CSRF-Token": token}


def session_cookie(client: AsyncClient) -> str:
    token = client.cookies.get(SESSION_COOKIE_NAME)
    assert token, "Session cookie was not set"
    return token


async def register_and_login(
    client: AsyncClient,
    email: str = "student@example.com",
    password: str = DEFAULT_PASSWORD,
) -> dict[str, Any]:
    register_response = await register(client, email, password)
    assert register_response.status_code == 202, register_response.text
    login_response = await login(client, email, password)
    assert login_response.status_code == 200, login_response.text
    body: dict[str, Any] = login_response.json()
    return body


async def fetch_taxonomy(client: AsyncClient) -> dict[str, Any]:
    response = await client.get("/api/v1/taxonomies")
    assert response.status_code == 200, response.text
    payload: dict[str, Any] = response.json()
    return payload


def find_term(terms: list[dict[str, Any]], slug: str) -> dict[str, Any]:
    return next(term for term in terms if term["slug"] == slug)


def find_branch(taxonomy: dict[str, Any], slug: str) -> dict[str, Any]:
    return find_term(taxonomy["branches"], slug)
