"""Delivery adapters for single-use email verification and password-reset tokens.

Supports:
- ``NoopTokenDelivery`` (default when disabled)
- ``LoggingTokenDelivery`` (local development only; refused in production)
- ``SmtpTokenDelivery`` (production SMTP via stdlib ``smtplib`` in a worker thread)
"""

from __future__ import annotations

import asyncio
import smtplib
from collections.abc import Callable
from datetime import datetime
from email.message import EmailMessage
from typing import Protocol
from urllib.parse import quote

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


def build_auth_email(
    *,
    to_email: str,
    from_email: str,
    app_public_url: str,
    token_type: AuthTokenType,
    token: str,
    expires_at: datetime,
) -> EmailMessage:
    base = app_public_url.rstrip("/")
    encoded = quote(token, safe="")
    if token_type == AuthTokenType.EMAIL_VERIFICATION:
        subject = "Verify your ProjectScout email address"
        link = f"{base}/verify-email?token={encoded}"
        action = "verify your email address"
    else:
        subject = "Reset your ProjectScout password"
        link = f"{base}/reset-password?token={encoded}"
        action = "reset your password"

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = from_email
    message["To"] = to_email
    message.set_content(
        f"Hello,\n\n"
        f"Use the link below to {action}:\n\n"
        f"{link}\n\n"
        f"This link expires at {expires_at.isoformat()}.\n"
        f"If you did not request this, you can safely ignore this email.\n"
    )
    return message


class SmtpTokenDelivery:
    """SMTP delivery adapter using STARTTLS when configured."""

    def __init__(
        self,
        settings: Settings,
        *,
        sender: Callable[[EmailMessage], None] | None = None,
    ) -> None:
        if not settings.smtp_host:
            raise ValueError("SMTP_HOST is required for SmtpTokenDelivery.")
        self._host = settings.smtp_host
        self._port = settings.smtp_port
        self._username = settings.smtp_username
        self._password = (
            settings.smtp_password.get_secret_value()
            if settings.smtp_password is not None
            else None
        )
        self._from_email = settings.smtp_from_email
        self._app_public_url = settings.app_public_url
        self._use_tls = settings.smtp_use_tls
        self._sender = sender
        self._logger = structlog.get_logger("projectscout.auth.delivery")

    def _send_sync(self, message: EmailMessage) -> None:
        if self._sender is not None:
            self._sender(message)
            return
        with smtplib.SMTP(self._host, self._port, timeout=15) as smtp:
            if self._use_tls:
                smtp.starttls()
            if self._username and self._password:
                smtp.login(self._username, self._password)
            smtp.send_message(message)

    async def deliver(
        self,
        *,
        email: str,
        token_type: AuthTokenType,
        token: str,
        expires_at: datetime,
    ) -> None:
        message = build_auth_email(
            to_email=email,
            from_email=self._from_email,
            app_public_url=self._app_public_url,
            token_type=token_type,
            token=token,
            expires_at=expires_at,
        )
        await asyncio.to_thread(self._send_sync, message)
        # Never log raw tokens or links.
        self._logger.info("auth.email_sent", token_type=token_type.value)


def build_token_delivery(settings: Settings) -> AuthTokenDelivery:
    if settings.auth_dev_log_tokens:
        return LoggingTokenDelivery()
    if settings.email_provider == "smtp":
        return SmtpTokenDelivery(settings)
    return NoopTokenDelivery()
