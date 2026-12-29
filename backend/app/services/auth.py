"""Authentication business logic: accounts, sessions, and single-use tokens."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

import structlog
from argon2 import PasswordHasher
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import (
    generate_token,
    hash_identifier,
    hash_password,
    hash_token,
    verify_password,
)
from app.models.enums import AuthTokenType, UserStatus
from app.models.identity import AuthSession, AuthToken, User
from app.services.rate_limit import (
    RateLimitRule,
    account_rate_rule,
    consume_rate_limits,
    ip_rate_rule,
)
from app.services.token_delivery import AuthTokenDelivery

logger = structlog.get_logger(__name__)

INVALID_CREDENTIALS_MESSAGE = "Invalid email or password."
INVALID_TOKEN_MESSAGE = "This token is invalid or has expired."
RATE_LIMIT_MESSAGE = "Too many requests. Please try again later."


@dataclass(slots=True)
class AuthContext:
    user: User
    auth_session: AuthSession


@dataclass(slots=True)
class IssuedSession:
    user: User
    auth_session: AuthSession
    session_token: str
    csrf_token: str


def utc_now() -> datetime:
    return datetime.now(UTC)


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def _window(settings: Settings) -> int:
    return settings.auth_rate_limit_window_seconds


async def _apply_rate_limits(
    db: AsyncSession,
    settings: Settings,
    rules: list[RateLimitRule],
) -> None:
    if not settings.rate_limit_enabled or not rules:
        return
    await consume_rate_limits(db, rules)


async def _deliver_token(
    delivery: AuthTokenDelivery,
    *,
    email: str,
    token_type: AuthTokenType,
    token: str,
    expires_at: datetime,
) -> None:
    try:
        await delivery.deliver(
            email=email,
            token_type=token_type,
            token=token,
            expires_at=expires_at,
        )
    except Exception as exc:  # pragma: no cover - defensive around delivery adapters
        logger.warning(
            "auth.token_delivery_failed",
            token_type=token_type.value,
            error_type=type(exc).__name__,
        )


async def register_user(
    db: AsyncSession,
    *,
    email: str,
    password: str,
    settings: Settings,
    client_ip: str,
    hasher: PasswordHasher,
    delivery: AuthTokenDelivery,
) -> bool:
    """Create an account when the email is available.

    Returns ``True`` when a new account was created. Duplicate registrations
    intentionally behave like success at the API boundary so callers cannot use
    signup to discover whether an email is registered. The password is hashed
    before the insert attempt so the duplicate path performs comparable work.
    """
    normalized = _normalize_email(email)
    await _apply_rate_limits(
        db,
        settings,
        [
            ip_rate_rule(
                scope="auth.register",
                client_ip=client_ip,
                limit=settings.register_rate_limit_ip,
                window_seconds=_window(settings),
            )
        ],
    )

    now = utc_now()
    raw_token = generate_token()
    token_expires_at = now + timedelta(seconds=settings.email_verification_ttl_seconds)
    user = User(
        email=normalized,
        password_hash=hash_password(hasher, password),
        status=UserStatus.ACTIVE,
    )
    db.add(user)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        logger.info("auth.registration_existing_email")
        return False

    db.add(
        AuthToken(
            user_id=user.id,
            token_type=AuthTokenType.EMAIL_VERIFICATION,
            token_hash=hash_token(raw_token),
            expires_at=token_expires_at,
            created_at=now,
        )
    )
    await db.commit()
    await _deliver_token(
        delivery,
        email=user.email,
        token_type=AuthTokenType.EMAIL_VERIFICATION,
        token=raw_token,
        expires_at=token_expires_at,
    )
    logger.info("auth.registered", user_id=str(user.id))
    return True


def _build_session_record(
    *,
    user_id: UUID,
    settings: Settings,
    now: datetime,
    client_ip: str,
    user_agent: str | None,
) -> tuple[AuthSession, str, str]:
    session_token = generate_token()
    csrf_token = generate_token()
    absolute_expires_at = now + timedelta(seconds=settings.session_absolute_ttl_seconds)
    idle_expires_at = now + timedelta(seconds=settings.session_idle_ttl_seconds)
    record = AuthSession(
        user_id=user_id,
        token_hash=hash_token(session_token),
        csrf_token_hash=hash_token(csrf_token),
        user_agent=user_agent[:255] if user_agent else None,
        ip_hash=hash_identifier(client_ip),
        created_at=now,
        last_seen_at=now,
        expires_at=min(idle_expires_at, absolute_expires_at),
        absolute_expires_at=absolute_expires_at,
    )
    return record, session_token, csrf_token


async def login_user(
    db: AsyncSession,
    *,
    email: str,
    password: str,
    settings: Settings,
    client_ip: str,
    user_agent: str | None,
    hasher: PasswordHasher,
    dummy_password_hash: str,
) -> IssuedSession:
    normalized = _normalize_email(email)
    await _apply_rate_limits(
        db,
        settings,
        [
            ip_rate_rule(
                scope="auth.login",
                client_ip=client_ip,
                limit=settings.login_rate_limit_ip,
                window_seconds=_window(settings),
            ),
            account_rate_rule(
                scope="auth.login",
                email=normalized,
                limit=settings.login_rate_limit_account,
                window_seconds=_window(settings),
            ),
        ],
    )

    now = utc_now()
    user = await db.scalar(select(User).where(User.email == normalized))
    candidate_hash = user.password_hash if user is not None else dummy_password_hash
    password_valid = verify_password(hasher, candidate_hash, password)
    if user is None or not password_valid or user.status is not UserStatus.ACTIVE:
        logger.info("auth.login_failed", reason="invalid_credentials")
        raise AppError(
            code="UNAUTHENTICATED",
            message=INVALID_CREDENTIALS_MESSAGE,
            status_code=401,
        )

    if hasher.check_needs_rehash(user.password_hash):
        user.password_hash = hash_password(hasher, password)
    user.last_login_at = now

    record, session_token, csrf_token = _build_session_record(
        user_id=user.id,
        settings=settings,
        now=now,
        client_ip=client_ip,
        user_agent=user_agent,
    )
    db.add(record)
    await db.commit()
    logger.info("auth.login_succeeded", user_id=str(user.id))
    return IssuedSession(
        user=user,
        auth_session=record,
        session_token=session_token,
        csrf_token=csrf_token,
    )


async def revoke_session(db: AsyncSession, auth_session: AuthSession) -> None:
    auth_session.revoked_at = utc_now()
    await db.commit()


async def verify_email_token(
    db: AsyncSession,
    *,
    token: str,
    settings: Settings,
    client_ip: str,
) -> datetime:
    await _apply_rate_limits(
        db,
        settings,
        [
            ip_rate_rule(
                scope="auth.verify_email",
                client_ip=client_ip,
                limit=settings.verify_email_rate_limit_ip,
                window_seconds=_window(settings),
            )
        ],
    )

    now = utc_now()
    auth_token = await db.scalar(
        select(AuthToken)
        .where(
            AuthToken.token_hash == hash_token(token),
            AuthToken.token_type == AuthTokenType.EMAIL_VERIFICATION,
        )
        .with_for_update()
    )
    if auth_token is None or auth_token.consumed_at is not None or auth_token.expires_at <= now:
        raise AppError(code="INVALID_TOKEN", message=INVALID_TOKEN_MESSAGE, status_code=400)

    user = await db.get(User, auth_token.user_id)
    if user is None or user.status is not UserStatus.ACTIVE:
        raise AppError(code="INVALID_TOKEN", message=INVALID_TOKEN_MESSAGE, status_code=400)

    auth_token.consumed_at = now
    await db.execute(
        update(AuthToken)
        .where(
            AuthToken.user_id == user.id,
            AuthToken.token_type == AuthTokenType.EMAIL_VERIFICATION,
            AuthToken.consumed_at.is_(None),
            AuthToken.id != auth_token.id,
        )
        .values(consumed_at=now)
    )
    verified_at = user.email_verified_at or now
    if user.email_verified_at is None:
        user.email_verified_at = verified_at
    await db.commit()
    logger.info("auth.email_verified", user_id=str(user.id))
    return verified_at


async def request_password_reset(
    db: AsyncSession,
    *,
    email: str,
    settings: Settings,
    client_ip: str,
    delivery: AuthTokenDelivery,
) -> None:
    normalized = _normalize_email(email)
    await _apply_rate_limits(
        db,
        settings,
        [
            ip_rate_rule(
                scope="auth.password_reset",
                client_ip=client_ip,
                limit=settings.password_reset_rate_limit_ip,
                window_seconds=_window(settings),
            ),
            account_rate_rule(
                scope="auth.password_reset",
                email=normalized,
                limit=settings.password_reset_rate_limit_account,
                window_seconds=_window(settings),
            ),
        ],
    )

    user = await db.scalar(select(User).where(User.email == normalized))
    if user is None or user.status is not UserStatus.ACTIVE:
        return

    now = utc_now()
    await db.execute(
        update(AuthToken)
        .where(
            AuthToken.user_id == user.id,
            AuthToken.token_type == AuthTokenType.PASSWORD_RESET,
            AuthToken.consumed_at.is_(None),
        )
        .values(consumed_at=now)
    )
    raw_token = generate_token()
    expires_at = now + timedelta(seconds=settings.password_reset_ttl_seconds)
    db.add(
        AuthToken(
            user_id=user.id,
            token_type=AuthTokenType.PASSWORD_RESET,
            token_hash=hash_token(raw_token),
            expires_at=expires_at,
            created_at=now,
        )
    )
    await db.commit()
    logger.info("auth.password_reset_requested", user_id=str(user.id))
    await _deliver_token(
        delivery,
        email=user.email,
        token_type=AuthTokenType.PASSWORD_RESET,
        token=raw_token,
        expires_at=expires_at,
    )


async def confirm_password_reset(
    db: AsyncSession,
    *,
    token: str,
    new_password: str,
    settings: Settings,
    client_ip: str,
    hasher: PasswordHasher,
) -> None:
    await _apply_rate_limits(
        db,
        settings,
        [
            ip_rate_rule(
                scope="auth.password_reset_confirm",
                client_ip=client_ip,
                limit=settings.password_reset_confirm_rate_limit_ip,
                window_seconds=_window(settings),
            )
        ],
    )

    now = utc_now()
    auth_token = await db.scalar(
        select(AuthToken)
        .where(
            AuthToken.token_hash == hash_token(token),
            AuthToken.token_type == AuthTokenType.PASSWORD_RESET,
        )
        .with_for_update()
    )
    if auth_token is None or auth_token.consumed_at is not None or auth_token.expires_at <= now:
        raise AppError(code="INVALID_TOKEN", message=INVALID_TOKEN_MESSAGE, status_code=400)

    user = await db.get(User, auth_token.user_id)
    if user is None or user.status is not UserStatus.ACTIVE:
        raise AppError(code="INVALID_TOKEN", message=INVALID_TOKEN_MESSAGE, status_code=400)

    user.password_hash = hash_password(hasher, new_password)
    auth_token.consumed_at = now
    await db.execute(
        update(AuthToken)
        .where(
            AuthToken.user_id == user.id,
            AuthToken.token_type == AuthTokenType.PASSWORD_RESET,
            AuthToken.consumed_at.is_(None),
            AuthToken.id != auth_token.id,
        )
        .values(consumed_at=now)
    )
    await db.execute(
        update(AuthSession)
        .where(
            AuthSession.user_id == user.id,
            AuthSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    await db.commit()
    logger.info("auth.password_reset_completed", user_id=str(user.id))
