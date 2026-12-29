import hashlib
import re

from fastapi import Response

from app.core.security import (
    CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    build_password_hasher,
    clear_auth_cookies,
    generate_token,
    hash_identifier,
    hash_password,
    hash_token,
    set_auth_cookies,
    verify_password,
)
from app.services.rate_limit import account_rate_rule, ip_rate_rule
from tests.conftest import build_test_settings


def test_generate_token_is_high_entropy_and_url_safe() -> None:
    tokens = {generate_token() for _ in range(50)}

    assert len(tokens) == 50
    for token in tokens:
        assert re.fullmatch(r"[A-Za-z0-9_-]{43}", token)


def test_hash_token_and_identifier_are_sha256() -> None:
    assert hash_token("opaque-token") == hashlib.sha256(b"opaque-token").hexdigest()
    assert hash_identifier("203.0.113.5") == hashlib.sha256(b"203.0.113.5").hexdigest()
    assert hash_token("a") != hash_token("b")


def test_password_hashing_round_trip_with_unique_salts() -> None:
    hasher = build_password_hasher(time_cost=1, memory_cost=1024)
    first = hash_password(hasher, "correct horse battery staple")
    second = hash_password(hasher, "correct horse battery staple")

    assert first != second
    assert first.startswith("$argon2id$")
    assert verify_password(hasher, first, "correct horse battery staple") is True
    assert verify_password(hasher, first, "wrong password") is False
    assert verify_password(hasher, "not-a-valid-hash", "correct horse battery staple") is False


def test_password_hasher_detects_parameter_upgrade() -> None:
    strong = build_password_hasher()
    weak = build_password_hasher(time_cost=1, memory_cost=1024)
    hashed = hash_password(strong, "correct horse battery staple")

    assert strong.check_needs_rehash(hashed) is False
    assert weak.check_needs_rehash(hashed) is True
    assert verify_password(weak, hashed, "correct horse battery staple") is True


def test_set_auth_cookies_hardens_cookies() -> None:
    settings = build_test_settings(cookie_secure=True)
    response = Response()
    set_auth_cookies(
        response,
        settings=settings,
        session_token="session-value",
        csrf_token="csrf-value",
    )
    headers = response.headers.getlist("set-cookie")
    session_header = next(
        header for header in headers if header.startswith(f"{SESSION_COOKIE_NAME}=")
    )
    csrf_header = next(header for header in headers if header.startswith(f"{CSRF_COOKIE_NAME}="))

    assert "HttpOnly" in session_header
    assert "Secure" in session_header
    assert "SameSite=lax" in session_header
    assert "Path=/" in session_header
    assert f"Max-Age={settings.session_absolute_ttl_seconds}" in session_header
    assert "HttpOnly" not in csrf_header
    assert "Secure" in csrf_header
    assert "SameSite=lax" in csrf_header


def test_clear_auth_cookies_expires_both_cookies() -> None:
    settings = build_test_settings(cookie_secure=False)
    response = Response()
    clear_auth_cookies(response, settings=settings)
    headers = response.headers.getlist("set-cookie")

    session_header = next(
        header for header in headers if header.startswith(f"{SESSION_COOKIE_NAME}=")
    )
    csrf_header = next(header for header in headers if header.startswith(f"{CSRF_COOKIE_NAME}="))
    assert "Max-Age=0" in session_header
    assert "Max-Age=0" in csrf_header
    assert "HttpOnly" in session_header
    assert "HttpOnly" not in csrf_header
    assert "Secure" not in session_header


def test_rate_limit_rules_pseudonymize_identifiers() -> None:
    ip_rule = ip_rate_rule(
        scope="auth.login",
        client_ip="203.0.113.10",
        limit=5,
        window_seconds=900,
    )
    assert ip_rule.bucket_key.startswith("auth.login:ip:")
    assert "203.0.113.10" not in ip_rule.bucket_key
    assert len(ip_rule.bucket_key.rsplit(":", 1)[1]) == 32
    assert ip_rule.limit == 5
    assert ip_rule.window_seconds == 900
    assert ip_rule == ip_rate_rule(
        scope="auth.login", client_ip="203.0.113.10", limit=5, window_seconds=900
    )
    assert ip_rule != ip_rate_rule(
        scope="auth.login", client_ip="203.0.113.11", limit=5, window_seconds=900
    )

    email_rule = account_rate_rule(
        scope="auth.login",
        email="Student@Example.COM",
        limit=10,
        window_seconds=900,
    )
    assert email_rule.bucket_key.startswith("auth.login:account:")
    assert "student@example.com" not in email_rule.bucket_key
    assert email_rule == account_rate_rule(
        scope="auth.login",
        email="  student@example.com ",
        limit=10,
        window_seconds=900,
    )
