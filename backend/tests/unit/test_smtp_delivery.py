"""Unit tests for the SMTP email token delivery adapter."""

from __future__ import annotations

from datetime import UTC, datetime
from email.message import EmailMessage

import pytest

from app.core.config import Settings
from app.models.enums import AuthTokenType
from app.services.token_delivery import (
    SmtpTokenDelivery,
    build_auth_email,
    build_token_delivery,
)


def test_build_auth_email_generates_expected_links() -> None:
    expires = datetime(2027, 1, 1, 12, 0, tzinfo=UTC)
    verify_msg = build_auth_email(
        to_email="student@example.com",
        from_email="no-reply@projectscout.example",
        app_public_url="https://app.projectscout.example/",
        token_type=AuthTokenType.EMAIL_VERIFICATION,
        token="tok+123",
        expires_at=expires,
    )
    assert "Verify" in str(verify_msg["Subject"])
    assert (
        "https://app.projectscout.example/verify-email?token=tok%2B123" in verify_msg.get_content()
    )

    reset_msg = build_auth_email(
        to_email="student@example.com",
        from_email="no-reply@projectscout.example",
        app_public_url="https://app.projectscout.example",
        token_type=AuthTokenType.PASSWORD_RESET,
        token="rst-456",
        expires_at=expires,
    )
    assert "Reset" in str(reset_msg["Subject"])
    assert (
        "https://app.projectscout.example/reset-password?token=rst-456" in reset_msg.get_content()
    )


@pytest.mark.asyncio
async def test_smtp_delivery_uses_injected_sender_and_factory() -> None:
    sent: list[EmailMessage] = []
    settings = Settings(
        auth_dev_log_tokens=False,
        email_provider="smtp",
        smtp_host="smtp.example.com",
        smtp_port=587,
        smtp_from_email="no-reply@projectscout.example",
        app_public_url="https://app.projectscout.example",
    )
    assert isinstance(build_token_delivery(settings), SmtpTokenDelivery)

    delivery = SmtpTokenDelivery(settings, sender=sent.append)
    await delivery.deliver(
        email="student@example.com",
        token_type=AuthTokenType.EMAIL_VERIFICATION,
        token="secret-token",
        expires_at=datetime(2027, 1, 1, 12, 0, tzinfo=UTC),
    )
    assert len(sent) == 1
    assert sent[0]["To"] == "student@example.com"


def test_smtp_provider_requires_host() -> None:
    with pytest.raises(ValueError, match="SMTP_HOST"):
        Settings(email_provider="smtp", smtp_host=None)
