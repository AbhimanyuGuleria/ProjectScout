from datetime import UTC, datetime, timedelta

import structlog
from structlog.testing import capture_logs

from app.models.enums import AuthTokenType
from app.services.token_delivery import (
    LoggingTokenDelivery,
    NoopTokenDelivery,
    build_token_delivery,
)
from tests.conftest import build_test_settings


def test_build_token_delivery_respects_dev_flag() -> None:
    assert isinstance(build_token_delivery(build_test_settings()), NoopTokenDelivery)
    assert isinstance(
        build_token_delivery(build_test_settings(auth_dev_log_tokens=True)),
        LoggingTokenDelivery,
    )


async def test_noop_delivery_does_nothing() -> None:
    delivery = NoopTokenDelivery()
    assert (
        await delivery.deliver(
            email="student@example.com",
            token_type=AuthTokenType.EMAIL_VERIFICATION,
            token="raw-token",
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
        is None
    )


async def test_logging_delivery_records_structured_event() -> None:
    delivery = LoggingTokenDelivery()
    expires_at = datetime(2027, 1, 1, 12, 0, tzinfo=UTC)
    # App logging may have configured a level filter (WARNING in tests); capture_logs only
    # swaps processors, so temporarily remove the filtering wrapper to observe INFO events.
    previous_wrapper = structlog.get_config()["wrapper_class"]
    structlog.configure(wrapper_class=structlog.BoundLogger)
    try:
        with capture_logs() as logs:
            await delivery.deliver(
                email="student@example.com",
                token_type=AuthTokenType.PASSWORD_RESET,
                token="raw-token",
                expires_at=expires_at,
            )
    finally:
        structlog.configure(wrapper_class=previous_wrapper)

    assert logs == [
        {
            "event": "auth.dev_token_issued",
            "log_level": "info",
            "email": "student@example.com",
            "token_type": "password_reset",
            "token": "raw-token",
            "expires_at": expires_at.isoformat(),
        }
    ]
