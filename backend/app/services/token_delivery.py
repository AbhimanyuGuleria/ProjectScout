"""Delivery adapters for single-use email verification and password-reset tokens.

No email provider is wired in Phase 2. The default adapter is a no-op; local
development can explicitly opt in to logging tokens to the API console with
``AUTH_DEV_LOG_TOKENS=true`` (refused when ``APP_ENV=production``). Tests inject
a capturing adapter.
"""

from datetime import datetime
from typing import Protocol

import structlog

from app.core.config import Settings
from app.models.enums import AuthTokenType


class AuthTokenDelivery(Protocol):
    async def deliver(
        self,
        *,
        email: str,
        token_type: AuthTokenType,
        token: str,
        expires_at: datetime,
    ) -> None: ...


class NoopTokenDelivery:
    async def deliver(
        self,
        *,
        email: str,
        token_type: AuthTokenType,
        token: str,
        expires_at: datetime,
    ) -> None:
        return None


class LoggingTokenDelivery:
    """Development-only delivery adapter that prints token events to the API log."""

    def __init__(self) -> None:
        self._logger = structlog.get_logger("projectscout.auth.delivery")

    async def deliver(
        self,
        *,
        email: str,
        token_type: AuthTokenType,
        token: str,
        expires_at: datetime,
    ) -> None:
        self._logger.info(
            "auth.dev_token_issued",
            email=email,
            token_type=token_type.value,
            token=token,
            expires_at=expires_at.isoformat(),
        )


def build_token_delivery(settings: Settings) -> AuthTokenDelivery:
    if settings.auth_dev_log_tokens:
        return LoggingTokenDelivery()
    return NoopTokenDelivery()
