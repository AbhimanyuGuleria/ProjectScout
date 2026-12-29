"""Database-backed fixed-window rate limiting across auth endpoints."""

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.models.enums import AuthTokenType
from tests.integration.support import (
    CapturingDelivery,
    login,
    register,
)

pytestmark = pytest.mark.integration


async def test_login_account_limit_blocks_after_threshold(
    client_factory,
    db_engine: AsyncEngine,
) -> None:
    client: AsyncClient = await client_factory(
        login_rate_limit_account=2,
        login_rate_limit_ip=100,
        auth_rate_limit_window_seconds=900,
    )
    await register(client, "student@example.com")

    for _ in range(2):
        failed = await login(client, "student@example.com", "wrong password value")
        assert failed.status_code == 401

    blocked = await login(client, "student@example.com")

    assert blocked.status_code == 429
    assert "set-cookie" not in blocked.headers
    retry_after = blocked.headers["Retry-After"]
    assert retry_after.isdigit()
    assert 1 <= int(retry_after) <= 900
    error = blocked.json()["error"]
    assert error["code"] == "RATE_LIMITED"
    assert error["message"] == "Too many requests. Please try again later."
    assert error["details"]["retry_after_seconds"] == int(retry_after)

    # Blocked attempts are still counted and committed for other replicas.
    async with db_engine.connect() as connection:
        rows = (
            (
                await connection.execute(
                    text("SELECT bucket_key, count, window_seconds FROM rate_limit_counters")
                )
            )
            .mappings()
            .all()
        )
    account_rows = [row for row in rows if row["bucket_key"].startswith("auth.login:account:")]
    ip_rows = [row for row in rows if row["bucket_key"].startswith("auth.login:ip:")]
    assert len(account_rows) == 1
    assert len(ip_rows) == 1
    assert account_rows[0]["count"] == 3
    assert ip_rows[0]["count"] == 3
    assert account_rows[0]["window_seconds"] == 900
    assert "student@example.com" not in account_rows[0]["bucket_key"]
    assert "127.0.0.1" not in ip_rows[0]["bucket_key"]

    # A different account from the same IP has its own account bucket.
    await register(client, "other@example.com")
    other_login = await login(client, "other@example.com")
    assert other_login.status_code == 200


async def test_register_ip_limit_blocks_new_accounts_with_retry_after(
    client_factory,
    db_engine: AsyncEngine,
) -> None:
    client: AsyncClient = await client_factory(
        register_rate_limit_ip=1,
        auth_rate_limit_window_seconds=60,
    )

    first = await register(client, "first@example.com")
    second = await register(client, "second@example.com")

    assert first.status_code == 202
    assert second.status_code == 429
    retry_after = second.headers["Retry-After"]
    assert retry_after.isdigit()
    assert 1 <= int(retry_after) <= 60
    error = second.json()["error"]
    assert error["code"] == "RATE_LIMITED"
    assert error["details"]["retry_after_seconds"] == int(retry_after)

    async with db_engine.connect() as connection:
        emails = (await connection.execute(text("SELECT email FROM users"))).scalars().all()
        counter = (
            (
                await connection.execute(
                    text(
                        "SELECT bucket_key, count FROM rate_limit_counters "
                        "WHERE bucket_key LIKE 'auth.register:ip:%'"
                    )
                )
            )
            .mappings()
            .one()
        )
    assert emails == ["first@example.com"]
    assert counter["count"] == 2
    assert "127.0.0.1" not in counter["bucket_key"]


async def test_password_reset_limits_are_per_account(
    client_factory,
    delivery: CapturingDelivery,
) -> None:
    client: AsyncClient = await client_factory(
        password_reset_rate_limit_account=1,
        password_reset_rate_limit_ip=100,
    )
    await register(client, "student@example.com")
    await register(client, "other@example.com")

    first = await client.post(
        "/api/v1/auth/password-reset/request", json={"email": "student@example.com"}
    )
    second = await client.post(
        "/api/v1/auth/password-reset/request", json={"email": "Student@Example.com"}
    )
    other = await client.post(
        "/api/v1/auth/password-reset/request", json={"email": "other@example.com"}
    )

    assert first.status_code == 202
    assert second.status_code == 429
    assert other.status_code == 202
    reset_emails = [
        event.email for event in delivery.events if event.token_type is AuthTokenType.PASSWORD_RESET
    ]
    assert reset_emails == ["student@example.com", "other@example.com"]


async def test_verify_email_ip_limit_applies_before_token_validation(client_factory) -> None:
    client: AsyncClient = await client_factory(
        verify_email_rate_limit_ip=1,
        auth_rate_limit_window_seconds=120,
    )

    first = await client.post("/api/v1/auth/verify-email", json={"token": "x" * 43})
    second = await client.post("/api/v1/auth/verify-email", json={"token": "x" * 43})

    assert first.status_code == 400
    assert second.status_code == 429
    assert second.headers["Retry-After"].isdigit()


async def test_rate_limiting_can_be_disabled(client_factory, db_engine: AsyncEngine) -> None:
    client: AsyncClient = await client_factory(
        rate_limit_enabled=False,
        login_rate_limit_account=1,
        register_rate_limit_ip=1,
    )

    for index in range(3):
        response = await register(client, f"student{index}@example.com")
        assert response.status_code == 202
    for _ in range(3):
        failed = await login(client, "student0@example.com", "wrong password value")
        assert failed.status_code == 401

    async with db_engine.connect() as connection:
        counter_count = (
            await connection.execute(text("SELECT count(*) FROM rate_limit_counters"))
        ).scalar_one()
    assert counter_count == 0


async def test_client_ip_uses_forwarded_for_only_with_trusted_proxy_hops(
    client_factory,
) -> None:
    direct: AsyncClient = await client_factory(
        register_rate_limit_ip=1,
        trusted_proxy_hops=0,
    )
    assert (await register(direct, "one@example.com")).status_code == 202
    assert (
        await register(direct, "two@example.com", headers={"X-Forwarded-For": "198.51.100.1"})
    ).status_code == 429

    proxied: AsyncClient = await client_factory(
        register_rate_limit_ip=1,
        trusted_proxy_hops=1,
    )
    first_ip = {"X-Forwarded-For": "198.51.100.1"}
    second_ip = {"X-Forwarded-For": "198.51.100.2"}
    assert (await register(proxied, "three@example.com", headers=first_ip)).status_code == 202
    assert (await register(proxied, "four@example.com", headers=second_ip)).status_code == 202
    assert (await register(proxied, "five@example.com", headers=first_ip)).status_code == 429
