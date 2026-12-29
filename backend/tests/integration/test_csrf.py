"""CSRF, origin allowlist, and CORS behaviour on authenticated mutations."""

import pytest
from httpx import AsyncClient

from app.api.deps import CSRF_ERROR_MESSAGE, ORIGIN_ERROR_MESSAGE
from app.core.security import CSRF_COOKIE_NAME, SESSION_COOKIE_NAME
from tests.integration.support import (
    DEFAULT_PASSWORD,
    csrf_headers,
    register_and_login,
    session_cookie,
)

pytestmark = pytest.mark.integration


async def test_profile_mutations_require_matching_session_bound_csrf(
    client: AsyncClient,
) -> None:
    await register_and_login(client)
    csrf_token = client.cookies.get(CSRF_COOKIE_NAME)
    assert csrf_token
    payload = {"weekly_hours": 10}

    missing = await client.put("/api/v1/me/profile", json=payload)
    assert missing.status_code == 403
    assert missing.json()["error"]["code"] == "FORBIDDEN"
    assert missing.json()["error"]["message"] == CSRF_ERROR_MESSAGE

    mismatched = await client.put(
        "/api/v1/me/profile", json=payload, headers={"X-CSRF-Token": f"{csrf_token}x"}
    )
    assert mismatched.status_code == 403
    assert mismatched.json()["error"]["message"] == CSRF_ERROR_MESSAGE

    # Header and cookie agree with each other, but not with the active session.
    session_token = session_cookie(client)
    forged = await client.put(
        "/api/v1/me/profile",
        json=payload,
        headers={
            "Cookie": (
                f"{SESSION_COOKIE_NAME}={session_token}; "
                f"{CSRF_COOKIE_NAME}=attacker-chosen-csrf-token"
            ),
            "X-CSRF-Token": "attacker-chosen-csrf-token",
        },
    )
    assert forged.status_code == 403
    assert forged.json()["error"]["message"] == CSRF_ERROR_MESSAGE

    untouched = await client.get("/api/v1/me/profile")
    assert untouched.status_code == 200
    assert untouched.json()["profile"] is None

    accepted = await client.put(
        "/api/v1/me/profile", json=payload, headers={"X-CSRF-Token": csrf_token}
    )
    assert accepted.status_code == 200
    assert accepted.json()["profile"]["weekly_hours"] == 10


async def test_skill_and_domain_and_logout_mutations_require_csrf(client: AsyncClient) -> None:
    await register_and_login(client)
    assert (await client.put("/api/v1/me/skills", json={"skills": []})).status_code == 403
    assert (await client.put("/api/v1/me/domains", json={"domain_ids": []})).status_code == 403
    assert (await client.post("/api/v1/auth/logout")).status_code == 403

    still_active = await client.get("/api/v1/auth/session")
    assert still_active.status_code == 200

    logged_out = await client.post("/api/v1/auth/logout", headers=csrf_headers(client))
    assert logged_out.status_code == 204


async def test_untrusted_origins_are_rejected_for_auth_and_profile_mutations(
    client: AsyncClient,
) -> None:
    allowed_origin = "http://localhost:3000"
    blocked_origin = "https://evil.example"
    credentials = {"email": "student@example.com", "password": DEFAULT_PASSWORD}

    registered = await client.post(
        "/api/v1/auth/register", json=credentials, headers={"Origin": allowed_origin}
    )
    assert registered.status_code == 202
    assert registered.headers.get("access-control-allow-origin") == allowed_origin

    blocked_login = await client.post(
        "/api/v1/auth/login", json=credentials, headers={"Origin": blocked_origin}
    )
    assert blocked_login.status_code == 403
    assert blocked_login.json()["error"]["code"] == "FORBIDDEN"
    assert blocked_login.json()["error"]["message"] == ORIGIN_ERROR_MESSAGE
    assert "set-cookie" not in blocked_login.headers
    assert "access-control-allow-origin" not in blocked_login.headers
    assert SESSION_COOKIE_NAME not in client.cookies

    cross_site = await client.post(
        "/api/v1/auth/login",
        json=credentials,
        headers={"Origin": allowed_origin, "Sec-Fetch-Site": "cross-site"},
    )
    assert cross_site.status_code == 403
    assert cross_site.json()["error"]["message"] == ORIGIN_ERROR_MESSAGE

    cross_site_without_origin = await client.post(
        "/api/v1/auth/login",
        json=credentials,
        headers={"Sec-Fetch-Site": "cross-site"},
    )
    assert cross_site_without_origin.status_code == 403

    cross_origin_login = await client.post(
        "/api/v1/auth/login", json=credentials, headers={"Origin": "http://testserver.evil"}
    )
    assert cross_origin_login.status_code == 403

    same_origin_login = await client.post(
        "/api/v1/auth/login", json=credentials, headers={"Origin": "http://testserver"}
    )
    assert same_origin_login.status_code == 200
    allowed_login_origin = await client.post(
        "/api/v1/auth/login", json=credentials, headers={"Origin": allowed_origin}
    )
    assert allowed_login_origin.status_code == 200

    csrf = csrf_headers(client)
    blocked_update = await client.put(
        "/api/v1/me/profile",
        json={"weekly_hours": 5},
        headers={**csrf, "Origin": blocked_origin},
    )
    assert blocked_update.status_code == 403
    assert blocked_update.json()["error"]["message"] == ORIGIN_ERROR_MESSAGE

    allowed_update = await client.put(
        "/api/v1/me/profile",
        json={"weekly_hours": 5},
        headers={**csrf, "Origin": allowed_origin, "Sec-Fetch-Site": "same-origin"},
    )
    assert allowed_update.status_code == 200
    assert allowed_update.json()["profile"]["weekly_hours"] == 5


async def test_cors_preflight_allows_csrf_header_for_configured_origin(
    client: AsyncClient,
) -> None:
    preflight = await client.options(
        "/api/v1/me/profile",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "PUT",
            "Access-Control-Request-Headers": "content-type, x-csrf-token",
        },
    )

    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert preflight.headers["access-control-allow-credentials"] == "true"
    allowed_headers = preflight.headers["access-control-allow-headers"].lower()
    assert "x-csrf-token" in allowed_headers

    rejected = await client.options(
        "/api/v1/me/profile",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "PUT",
        },
    )
    assert rejected.status_code == 400
    assert "access-control-allow-origin" not in rejected.headers
