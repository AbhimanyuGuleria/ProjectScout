"""Shared FastAPI dependencies: settings, database sessions, auth, CSRF."""

import ipaddress
import secrets
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Annotated

from argon2 import PasswordHasher
from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import (
    CSRF_COOKIE_NAME,
    CSRF_HEADER_NAME,
    SESSION_COOKIE_NAME,
    hash_token,
)
from app.models.enums import UserStatus
from app.models.identity import AuthSession, User
from app.services.auth import AuthContext
from app.services.token_delivery import AuthTokenDelivery

UNAUTHENTICATED_MESSAGE = "Authentication required."
CSRF_ERROR_MESSAGE = "CSRF validation failed."
ORIGIN_ERROR_MESSAGE = "Origin is not allowed."


def get_app_settings(request: Request) -> Settings:
    settings = request.app.state.settings
    if not isinstance(settings, Settings):
        raise RuntimeError("Application settings are not configured")
    return settings


SettingsDep = Annotated[Settings, Depends(get_app_settings)]


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    session_factory: async_sessionmaker[AsyncSession] = request.app.state.session_factory
    async with session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


DbSessionDep = Annotated[AsyncSession, Depends(get_db_session)]


def get_password_hasher(request: Request) -> PasswordHasher:
    hasher: PasswordHasher = request.app.state.password_hasher
    return hasher


PasswordHasherDep = Annotated[PasswordHasher, Depends(get_password_hasher)]


def get_token_delivery(request: Request) -> AuthTokenDelivery:
    delivery: AuthTokenDelivery = request.app.state.token_delivery
    return delivery


TokenDeliveryDep = Annotated[AuthTokenDelivery, Depends(get_token_delivery)]


def _dummy_password_hash(request: Request) -> str:
    value: str = request.app.state.dummy_password_hash
    return value


DummyHashDep = Annotated[str, Depends(_dummy_password_hash)]


def get_client_ip(request: Request, settings: SettingsDep) -> str:
    """Resolve the client IP, trusting X-Forwarded-For only for configured hops."""
    peer_ip = request.client.host if request.client is not None else "unknown"
    if settings.trusted_proxy_hops == 0:
        return peer_ip

    forwarded = request.headers.get("x-forwarded-for", "")
    entries = [entry.strip() for entry in forwarded.split(",") if entry.strip()]
    if len(entries) < settings.trusted_proxy_hops:
        return peer_ip

    candidate = entries[-settings.trusted_proxy_hops]
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return peer_ip


ClientIpDep = Annotated[str, Depends(get_client_ip)]


def _is_allowed_origin(origin: str, request: Request, settings: Settings) -> bool:
    if origin in settings.cors_origins:
        return True
    request_origin = str(request.base_url).rstrip("/")
    return origin == request_origin


async def enforce_allowed_origin(request: Request, settings: SettingsDep) -> None:
    """Reject unsafe requests from origins outside the configured allowlist."""
    origin = request.headers.get("origin")
    if origin is not None and not _is_allowed_origin(origin, request, settings):
        raise AppError(code="FORBIDDEN", message=ORIGIN_ERROR_MESSAGE, status_code=403)
    if request.headers.get("sec-fetch-site", "").lower() == "cross-site":
        raise AppError(code="FORBIDDEN", message=ORIGIN_ERROR_MESSAGE, status_code=403)


async def get_current_auth(
    request: Request,
    db: DbSessionDep,
    settings: SettingsDep,
) -> AuthContext:
    """Validate the session cookie and apply sliding idle expiry."""
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_token:
        raise AppError(
            code="UNAUTHENTICATED",
            message=UNAUTHENTICATED_MESSAGE,
            status_code=401,
        )

    auth_session = await db.scalar(
        select(AuthSession).where(AuthSession.token_hash == hash_token(raw_token))
    )
    now = datetime.now(UTC)
    if (
        auth_session is None
        or auth_session.revoked_at is not None
        or auth_session.expires_at <= now
        or auth_session.absolute_expires_at <= now
    ):
        raise AppError(
            code="UNAUTHENTICATED",
            message=UNAUTHENTICATED_MESSAGE,
            status_code=401,
        )

    user = await db.get(User, auth_session.user_id)
    if user is None or user.status is not UserStatus.ACTIVE:
        raise AppError(
            code="UNAUTHENTICATED",
            message=UNAUTHENTICATED_MESSAGE,
            status_code=401,
        )

    idle_expiry = now + timedelta(seconds=settings.session_idle_ttl_seconds)
    auth_session.last_seen_at = now
    auth_session.expires_at = min(idle_expiry, auth_session.absolute_expires_at)
    await db.commit()
    return AuthContext(user=user, auth_session=auth_session)


CurrentAuthDep = Annotated[AuthContext, Depends(get_current_auth)]


async def require_csrf(
    request: Request,
    auth: CurrentAuthDep,
    settings: SettingsDep,
) -> AuthContext:
    """Require a valid CSRF token bound to the active session for mutations."""
    await enforce_allowed_origin(request, settings)
    header_token = request.headers.get(CSRF_HEADER_NAME, "")
    cookie_token = request.cookies.get(CSRF_COOKIE_NAME, "")
    header_matches_cookie = (
        bool(header_token)
        and bool(cookie_token)
        and secrets.compare_digest(header_token.encode("utf-8"), cookie_token.encode("utf-8"))
    )
    session_matches = bool(header_token) and secrets.compare_digest(
        hash_token(header_token).encode("ascii"),
        auth.auth_session.csrf_token_hash.encode("ascii"),
    )
    if not header_matches_cookie or not session_matches:
        raise AppError(code="FORBIDDEN", message=CSRF_ERROR_MESSAGE, status_code=403)
    return auth


CsrfAuthDep = Annotated[AuthContext, Depends(require_csrf)]
