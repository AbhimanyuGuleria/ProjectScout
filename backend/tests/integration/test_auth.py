"""End-to-end authentication, session, verification, and reset flows."""

from datetime import UTC, datetime, timedelta

import pytest
from argon2 import PasswordHasher
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.api.v1.endpoints.auth import GENERIC_REGISTER_MESSAGE, GENERIC_RESET_MESSAGE
from app.core.security import (
    CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    build_password_hasher,
    hash_identifier,
    hash_password,
    hash_token,
    verify_password,
)
from app.models.enums import AuthTokenType
from app.services.auth import INVALID_CREDENTIALS_MESSAGE, INVALID_TOKEN_MESSAGE
from tests.integration.support import (
    DEFAULT_PASSWORD,
    CapturingDelivery,
    login,
    register,
    register_and_login,
    session_cookie,
)

pytestmark = pytest.mark.integration


def _error_without_request_id(response_text: dict[str, object]) -> dict[str, object]:
    error = dict(response_text["error"])  # type: ignore[arg-type]
    error.pop("request_id", None)
    return error


async def test_register_is_generic_and_stores_hashed_verification_token(
    client: AsyncClient,
    delivery: CapturingDelivery,
    db_engine: AsyncEngine,
) -> None:
    response = await register(client, "Student@Example.COM")

    assert response.status_code == 202
    assert response.json() == {"message": GENERIC_REGISTER_MESSAGE}
    assert "student@example.com" not in response.text.lower()
    assert "set-cookie" not in response.headers
    assert SESSION_COOKIE_NAME not in client.cookies
    assert CSRF_COOKIE_NAME not in client.cookies

    assert len(delivery.events) == 1
    event = delivery.events[0]
    assert event.email == "student@example.com"
    assert event.token_type is AuthTokenType.EMAIL_VERIFICATION
    assert event.token not in response.text

    async with db_engine.connect() as connection:
        user_row = (
            (
                await connection.execute(
                    text(
                        "SELECT id, email, status, email_verified_at, last_login_at, "
                        "password_hash FROM users"
                    )
                )
            )
            .mappings()
            .one()
        )
        token_row = (
            (
                await connection.execute(
                    text(
                        "SELECT user_id, token_type, token_hash, consumed_at, expires_at "
                        "FROM auth_tokens"
                    )
                )
            )
            .mappings()
            .one()
        )
        session_count = (
            await connection.execute(text("SELECT count(*) FROM auth_sessions"))
        ).scalar_one()

    assert user_row["email"] == "student@example.com"
    assert user_row["status"] == "active"
    assert user_row["email_verified_at"] is None
    assert user_row["last_login_at"] is None
    assert user_row["password_hash"].startswith("$argon2id$")
    assert user_row["password_hash"] != DEFAULT_PASSWORD
    assert verify_password(build_password_hasher(), user_row["password_hash"], DEFAULT_PASSWORD)

    assert token_row["user_id"] == user_row["id"]
    assert token_row["token_type"] == "email_verification"
    assert token_row["token_hash"] == hash_token(event.token)
    assert token_row["token_hash"] != event.token
    assert token_row["consumed_at"] is None
    assert token_row["expires_at"] == event.expires_at
    assert session_count == 0


async def test_duplicate_registration_is_indistinguishable_and_issues_no_token(
    client: AsyncClient,
    delivery: CapturingDelivery,
    db_engine: AsyncEngine,
) -> None:
    first = await register(client, "student@example.com")
    second = await register(client, "STUDENT@EXAMPLE.COM", "another valid passphrase")

    assert first.status_code == second.status_code == 202
    assert first.json() == second.json() == {"message": GENERIC_REGISTER_MESSAGE}
    assert len(delivery.events) == 1

    async with db_engine.connect() as connection:
        password_hashes = (
            (await connection.execute(text("SELECT password_hash FROM users"))).scalars().all()
        )
        token_count = (
            await connection.execute(text("SELECT count(*) FROM auth_tokens"))
        ).scalar_one()

    assert len(password_hashes) == 1
    assert token_count == 1
    hasher = build_password_hasher()
    assert verify_password(hasher, password_hashes[0], DEFAULT_PASSWORD) is True
    assert verify_password(hasher, password_hashes[0], "another valid passphrase") is False


async def test_login_allows_unverified_email_and_sets_hardened_session_cookies(
    client: AsyncClient,
    delivery: CapturingDelivery,
    db_engine: AsyncEngine,
) -> None:
    await register(client, "student@example.com")

    response = await login(
        client,
        "STUDENT@example.com",
        headers={
            "User-Agent": "ProjectScoutTests/1.0",
            "X-Forwarded-For": "198.51.100.10",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"user", "session"}
    assert body["user"]["email"] == "student@example.com"
    assert body["user"]["email_verified_at"] is None
    assert body["session"]["absolute_expires_at"] > body["session"]["expires_at"]

    raw_session = session_cookie(client)
    raw_csrf = client.cookies.get(CSRF_COOKIE_NAME)
    assert raw_csrf
    assert raw_session not in response.text
    assert raw_csrf not in response.text

    set_cookies = response.headers.get_list("set-cookie")
    session_header = next(
        header for header in set_cookies if header.startswith(f"{SESSION_COOKIE_NAME}=")
    )
    csrf_header = next(
        header for header in set_cookies if header.startswith(f"{CSRF_COOKIE_NAME}=")
    )
    assert "HttpOnly" in session_header
    assert "SameSite=lax" in session_header
    assert "Path=/" in session_header
    assert "Max-Age=2592000" in session_header
    assert "HttpOnly" not in csrf_header
    assert "SameSite=lax" in csrf_header
    # cookie_secure=False for the HTTP test client.
    assert "Secure" not in session_header

    async with db_engine.connect() as connection:
        session_row = (
            (
                await connection.execute(
                    text(
                        "SELECT token_hash, csrf_token_hash, ip_hash, user_agent, "
                        "revoked_at FROM auth_sessions"
                    )
                )
            )
            .mappings()
            .one()
        )
        user_row = (
            (await connection.execute(text("SELECT last_login_at, email_verified_at FROM users")))
            .mappings()
            .one()
        )

    assert session_row["token_hash"] == hash_token(raw_session)
    assert session_row["token_hash"] != raw_session
    assert session_row["csrf_token_hash"] == hash_token(raw_csrf)
    assert session_row["csrf_token_hash"] != raw_csrf
    # trusted_proxy_hops defaults to 0, so the peer address is used and hashed.
    assert session_row["ip_hash"] == hash_identifier("127.0.0.1")
    assert session_row["ip_hash"] != "127.0.0.1"
    assert session_row["user_agent"] == "ProjectScoutTests/1.0"
    assert session_row["revoked_at"] is None
    assert user_row["last_login_at"] is not None
    assert user_row["email_verified_at"] is None

    session_response = await client.get("/api/v1/auth/session")
    assert session_response.status_code == 200
    assert session_response.json()["user"]["id"] == body["user"]["id"]
    assert (
        session_response.json()["session"]["absolute_expires_at"]
        == (body["session"]["absolute_expires_at"])
    )


@pytest.mark.parametrize(
    ("email", "password"),
    [
        ("student@example.com", "wrong password value"),
        ("nobody@example.com", "wrong password value"),
    ],
)
async def test_login_failures_are_generic(
    client: AsyncClient,
    db_engine: AsyncEngine,
    email: str,
    password: str,
) -> None:
    await register(client, "student@example.com")

    failed = await login(client, email, password)

    assert failed.status_code == 401
    assert _error_without_request_id(failed.json()) == {
        "code": "UNAUTHENTICATED",
        "message": INVALID_CREDENTIALS_MESSAGE,
    }
    assert "set-cookie" not in failed.headers
    assert SESSION_COOKIE_NAME not in client.cookies
    async with db_engine.connect() as connection:
        session_count = (
            await connection.execute(text("SELECT count(*) FROM auth_sessions"))
        ).scalar_one()
    assert session_count == 0


async def test_login_rehashes_outdated_password_hash(
    client: AsyncClient,
    fast_password_hasher: PasswordHasher,
    db_engine: AsyncEngine,
) -> None:
    await register(client, "student@example.com")
    outdated_hash = hash_password(build_password_hasher(), DEFAULT_PASSWORD)
    async with db_engine.begin() as connection:
        await connection.execute(
            text("UPDATE users SET password_hash = :password_hash"),
            {"password_hash": outdated_hash},
        )

    response = await login(client, "student@example.com")

    assert response.status_code == 200
    async with db_engine.connect() as connection:
        stored_hash = (
            await connection.execute(text("SELECT password_hash FROM users"))
        ).scalar_one()
    assert stored_hash != outdated_hash
    assert stored_hash.startswith("$argon2id$")
    assert fast_password_hasher.check_needs_rehash(stored_hash) is False
    assert verify_password(fast_password_hasher, stored_hash, DEFAULT_PASSWORD)


async def test_logout_revokes_session_and_clears_cookies(
    client: AsyncClient,
    db_engine: AsyncEngine,
) -> None:
    await register_and_login(client)
    old_session = session_cookie(client)
    old_csrf = client.cookies.get(CSRF_COOKIE_NAME)
    assert old_csrf

    response = await client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": old_csrf})

    assert response.status_code == 204
    assert response.content == b""
    set_cookies = response.headers.get_list("set-cookie")
    assert any(
        header.startswith(f"{SESSION_COOKIE_NAME}=") and "Max-Age=0" in header
        for header in set_cookies
    )
    assert any(
        header.startswith(f"{CSRF_COOKIE_NAME}=") and "Max-Age=0" in header
        for header in set_cookies
    )
    assert SESSION_COOKIE_NAME not in client.cookies
    assert CSRF_COOKIE_NAME not in client.cookies

    async with db_engine.connect() as connection:
        revoked_at = (
            await connection.execute(text("SELECT revoked_at FROM auth_sessions"))
        ).scalar_one()
    assert revoked_at is not None

    # Replaying the revoked cookie must fail even if the browser kept it.
    replay = await client.get(
        "/api/v1/auth/session",
        headers={"Cookie": f"{SESSION_COOKIE_NAME}={old_session}"},
    )
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "UNAUTHENTICATED"


async def test_verify_email_consumes_token_once(
    client: AsyncClient,
    delivery: CapturingDelivery,
    db_engine: AsyncEngine,
) -> None:
    await register(client, "student@example.com")
    event = delivery.events[0]

    response = await client.post("/api/v1/auth/verify-email", json={"token": event.token})

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "verified"
    verified_at = datetime.fromisoformat(body["verified_at"])

    async with db_engine.connect() as connection:
        user_row = (
            (await connection.execute(text("SELECT email_verified_at FROM users"))).mappings().one()
        )
        token_row = (
            (await connection.execute(text("SELECT consumed_at FROM auth_tokens"))).mappings().one()
        )
    assert user_row["email_verified_at"] is not None
    assert token_row["consumed_at"] is not None
    assert abs((user_row["email_verified_at"] - verified_at).total_seconds()) < 0.001

    reuse = await client.post("/api/v1/auth/verify-email", json={"token": event.token})
    assert reuse.status_code == 400
    assert _error_without_request_id(reuse.json()) == {
        "code": "INVALID_TOKEN",
        "message": INVALID_TOKEN_MESSAGE,
    }

    unknown = await client.post("/api/v1/auth/verify-email", json={"token": "x" * 43})
    assert unknown.status_code == 400
    assert _error_without_request_id(unknown.json()) == {
        "code": "INVALID_TOKEN",
        "message": INVALID_TOKEN_MESSAGE,
    }


async def test_verify_email_rejects_expired_and_wrong_type_tokens(
    client: AsyncClient,
    delivery: CapturingDelivery,
    db_engine: AsyncEngine,
) -> None:
    await register(client, "student@example.com")
    verify_event = delivery.events[0]
    await client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "student@example.com"},
    )
    reset_event = delivery.events[-1]
    assert reset_event.token_type is AuthTokenType.PASSWORD_RESET

    wrong_type = await client.post("/api/v1/auth/verify-email", json={"token": reset_event.token})
    assert wrong_type.status_code == 400
    assert wrong_type.json()["error"]["code"] == "INVALID_TOKEN"

    async with db_engine.begin() as connection:
        await connection.execute(
            text("UPDATE auth_tokens SET expires_at = :expires_at WHERE token_hash = :token_hash"),
            {
                "expires_at": datetime.now(UTC) - timedelta(seconds=1),
                "token_hash": hash_token(verify_event.token),
            },
        )
    expired = await client.post("/api/v1/auth/verify-email", json={"token": verify_event.token})
    assert expired.status_code == 400
    assert expired.json()["error"]["code"] == "INVALID_TOKEN"

    async with db_engine.connect() as connection:
        verified_at = (
            await connection.execute(text("SELECT email_verified_at FROM users"))
        ).scalar_one()
    assert verified_at is None


async def test_verify_email_invalidates_other_pending_tokens_for_user(
    client: AsyncClient,
    delivery: CapturingDelivery,
    db_engine: AsyncEngine,
) -> None:
    await register(client, "student@example.com")
    event = delivery.events[0]
    extra_token = "extra-verification-token-" + "x" * 20
    async with db_engine.begin() as connection:
        user_id = (await connection.execute(text("SELECT id FROM users"))).scalar_one()
        await connection.execute(
            text(
                "INSERT INTO auth_tokens (user_id, token_type, token_hash, expires_at) "
                "VALUES (:user_id, 'email_verification', :token_hash, :expires_at)"
            ),
            {
                "user_id": user_id,
                "token_hash": hash_token(extra_token),
                "expires_at": datetime.now(UTC) + timedelta(hours=1),
            },
        )

    verified = await client.post("/api/v1/auth/verify-email", json={"token": event.token})
    assert verified.status_code == 200
    # Any other pending verification token for the account is consumed too.
    stale = await client.post("/api/v1/auth/verify-email", json={"token": extra_token})
    assert stale.status_code == 400

    async with db_engine.connect() as connection:
        consumed = (
            (
                await connection.execute(
                    text("SELECT consumed_at FROM auth_tokens WHERE token_hash = :token_hash"),
                    {"token_hash": hash_token(event.token)},
                )
            )
            .mappings()
            .one()
        )
    assert consumed["consumed_at"] is not None


async def test_password_reset_request_is_generic_and_confirm_revokes_sessions(
    client: AsyncClient,
    delivery: CapturingDelivery,
    db_engine: AsyncEngine,
) -> None:
    await register(client, "student@example.com")
    login_response = await login(client, "student@example.com")
    assert login_response.status_code == 200
    old_session = session_cookie(client)

    unknown_response = await client.post(
        "/api/v1/auth/password-reset/request", json={"email": "nobody@example.com"}
    )
    first_response = await client.post(
        "/api/v1/auth/password-reset/request", json={"email": "STUDENT@example.com"}
    )
    assert unknown_response.status_code == first_response.status_code == 202
    assert unknown_response.json() == first_response.json() == {"message": GENERIC_RESET_MESSAGE}
    # Only registration and the reset for the existing account were delivered.
    assert len(delivery.events) == 2
    first_reset = delivery.events[-1]
    assert first_reset.token_type is AuthTokenType.PASSWORD_RESET
    assert first_reset.email == "student@example.com"

    second_response = await client.post(
        "/api/v1/auth/password-reset/request", json={"email": "student@example.com"}
    )
    assert second_response.status_code == 202
    second_reset = delivery.events[-1]
    assert second_reset.token_type is AuthTokenType.PASSWORD_RESET
    assert second_reset.token != first_reset.token

    # Issuing a new reset token invalidates the previous pending one.
    new_password = "a brand new passphrase for 2026"
    first_attempt = await client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": first_reset.token, "new_password": new_password},
    )
    assert first_attempt.status_code == 400
    assert first_attempt.json()["error"]["code"] == "INVALID_TOKEN"

    # A weak password is rejected without echoing or consuming the token.
    weak = await client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": second_reset.token, "new_password": "short"},
    )
    assert weak.status_code == 422
    assert "short" not in weak.text
    assert second_reset.token not in weak.text

    confirm = await client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": second_reset.token, "new_password": new_password},
    )
    assert confirm.status_code == 200
    assert confirm.json() == {"status": "password_reset"}

    reuse = await client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": second_reset.token, "new_password": "yet another passphrase"},
    )
    assert reuse.status_code == 400

    replay = await client.get(
        "/api/v1/auth/session",
        headers={"Cookie": f"{SESSION_COOKIE_NAME}={old_session}"},
    )
    assert replay.status_code == 401
    async with db_engine.connect() as connection:
        active_sessions = (
            await connection.execute(
                text("SELECT count(*) FROM auth_sessions WHERE revoked_at IS NULL")
            )
        ).scalar_one()
    assert active_sessions == 0

    old_login = await login(client, "student@example.com", DEFAULT_PASSWORD)
    assert old_login.status_code == 401
    new_login = await login(client, "student@example.com", new_password)
    assert new_login.status_code == 200
    assert new_login.json()["user"]["email"] == "student@example.com"


async def test_session_expiry_idle_sliding_and_absolute_cap(
    client: AsyncClient,
    db_engine: AsyncEngine,
) -> None:
    await register_and_login(client)

    async with db_engine.begin() as connection:
        await connection.execute(
            text("UPDATE auth_sessions SET expires_at = :past"),
            {"past": datetime.now(UTC) - timedelta(seconds=1)},
        )
    expired = await client.get("/api/v1/auth/session")
    assert expired.status_code == 401

    second_login = await login(client, "student@example.com")
    assert second_login.status_code == 200
    async with db_engine.begin() as connection:
        await connection.execute(
            text(
                "UPDATE auth_sessions SET expires_at = :soon, last_seen_at = :earlier "
                "WHERE revoked_at IS NULL"
            ),
            {
                "soon": datetime.now(UTC) + timedelta(seconds=30),
                "earlier": datetime.now(UTC) - timedelta(days=1),
            },
        )

    active = await client.get("/api/v1/auth/session")
    assert active.status_code == 200
    session_info = active.json()["session"]
    assert datetime.fromisoformat(session_info["expires_at"]) > datetime.now(UTC) + timedelta(
        days=6, hours=23
    )
    assert datetime.fromisoformat(session_info["last_seen_at"]) > datetime.now(UTC) - timedelta(
        minutes=1
    )

    # Sliding expiry never extends past the absolute session lifetime.
    absolute_cap = datetime.now(UTC) + timedelta(minutes=10)
    async with db_engine.begin() as connection:
        await connection.execute(
            text(
                "UPDATE auth_sessions SET absolute_expires_at = :cap, expires_at = :cap "
                "WHERE revoked_at IS NULL"
            ),
            {"cap": absolute_cap},
        )
    capped = await client.get("/api/v1/auth/session")
    assert capped.status_code == 200
    capped_expiry = datetime.fromisoformat(capped.json()["session"]["expires_at"])
    assert abs((capped_expiry - absolute_cap).total_seconds()) < 0.01

    async with db_engine.begin() as connection:
        await connection.execute(
            text("UPDATE auth_sessions SET absolute_expires_at = :past"),
            {"past": datetime.now(UTC) - timedelta(seconds=1)},
        )
    rejected = await client.get("/api/v1/auth/session")
    assert rejected.status_code == 401


async def test_disabled_user_sessions_and_logins_are_rejected(
    client: AsyncClient,
    db_engine: AsyncEngine,
) -> None:
    await register_and_login(client)
    async with db_engine.begin() as connection:
        await connection.execute(text("UPDATE users SET status = 'disabled'"))

    assert (await client.get("/api/v1/auth/session")).status_code == 401

    client.cookies.clear()
    denied = await login(client, "student@example.com")
    assert denied.status_code == 401
    assert denied.json()["error"]["message"] == INVALID_CREDENTIALS_MESSAGE

    register_response = await client.post(
        "/api/v1/auth/register",
        json={"email": "new@example.com", "password": DEFAULT_PASSWORD},
    )
    assert register_response.status_code == 202


async def test_authenticated_profile_and_logout_require_valid_credentials(
    client: AsyncClient,
) -> None:
    unauthenticated = await client.get("/api/v1/me/profile")
    assert unauthenticated.status_code == 401
    assert unauthenticated.json()["error"]["code"] == "UNAUTHENTICATED"

    bogus = await client.get(
        "/api/v1/auth/session",
        headers={"Cookie": f"{SESSION_COOKIE_NAME}=not-a-real-session-token"},
    )
    assert bogus.status_code == 401

    for path, payload in (
        ("/api/v1/me/profile", {"weekly_hours": 5}),
        ("/api/v1/me/skills", {"skills": []}),
        ("/api/v1/me/domains", {"domain_ids": []}),
    ):
        response = await client.put(path, json=payload)
        assert response.status_code == 401, path
        assert response.json()["error"]["code"] == "UNAUTHENTICATED"

    logout = await client.post("/api/v1/auth/logout")
    assert logout.status_code == 401
