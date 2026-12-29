"""Password hashing, opaque-token helpers, and auth cookie utilities."""

import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Response

from app.core.config import Settings

SESSION_COOKIE_NAME = "projectscout_session"
CSRF_COOKIE_NAME = "projectscout_csrf"
CSRF_HEADER_NAME = "X-CSRF-Token"


def generate_token() -> str:
    """Return a high-entropy, URL-safe opaque token (256 bits)."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Hash an opaque token for at-rest storage."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_identifier(value: str) -> str:
    """Pseudonymize a value (for example an IP address or email) for counters."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def build_password_hasher(*, time_cost: int = 3, memory_cost: int = 65536) -> PasswordHasher:
    """Build an Argon2id hasher with production defaults (overridable in tests)."""
    return PasswordHasher(time_cost=time_cost, memory_cost=memory_cost, parallelism=4)


def hash_password(hasher: PasswordHasher, password: str) -> str:
    return hasher.hash(password)


def verify_password(hasher: PasswordHasher, password_hash: str, password: str) -> bool:
    try:
        return hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def set_auth_cookies(
    response: Response,
    *,
    settings: Settings,
    session_token: str,
    csrf_token: str,
) -> None:
    """Set the HttpOnly session cookie and the JS-readable CSRF companion cookie."""
    max_age = settings.session_absolute_ttl_seconds
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
        max_age=max_age,
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
        max_age=max_age,
    )


def clear_auth_cookies(response: Response, *, settings: Settings) -> None:
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
    )
    response.delete_cookie(
        key=CSRF_COOKIE_NAME,
        path="/",
        secure=settings.cookie_secure,
        httponly=False,
        samesite="lax",
    )
