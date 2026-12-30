"""Database-backed fixed-window rate limiting.

Counters live in PostgreSQL (``rate_limit_counters``) so limits are shared
across API replicas without adding Redis. Identifiers such as emails and IP
addresses are hashed before being used in bucket keys.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import hash_identifier
from app.models.operations import RateLimitCounter


@dataclass(frozen=True, slots=True)
class RateLimitRule:
    bucket_key: str
    limit: int
    window_seconds: int


def ip_rate_rule(*, scope: str, client_ip: str, limit: int, window_seconds: int) -> RateLimitRule:
    digest = hash_identifier(client_ip)[:32]
    return RateLimitRule(
        bucket_key=f"{scope}:ip:{digest}",
        limit=limit,
        window_seconds=window_seconds,
    )


def account_rate_rule(*, scope: str, email: str, limit: int, window_seconds: int) -> RateLimitRule:
    digest = hash_identifier(email.strip().lower())[:32]
    return RateLimitRule(
        bucket_key=f"{scope}:account:{digest}",
        limit=limit,
        window_seconds=window_seconds,
    )


def user_rate_rule(*, scope: str, user_id: UUID, limit: int, window_seconds: int) -> RateLimitRule:
    digest = hash_identifier(str(user_id))[:32]
    return RateLimitRule(
        bucket_key=f"{scope}:user:{digest}",
        limit=limit,
        window_seconds=window_seconds,
    )


async def consume_rate_limits(
    db: AsyncSession,
    rules: Sequence[RateLimitRule],
    *,
    now: datetime | None = None,
) -> None:
    """Atomically increment each rule's counter and raise HTTP 429 if any is exceeded.

    Successful increments are committed even when a limit is exceeded so blocked
    attempts remain rate-limited.
    """
    if not rules:
        return

    current = now or datetime.now(UTC)
    blocked_retry_after: list[int] = []

    for rule in rules:
        window_start_epoch = (int(current.timestamp()) // rule.window_seconds) * rule.window_seconds
        window_start = datetime.fromtimestamp(window_start_epoch, tz=UTC)
        reset_at = window_start + timedelta(seconds=rule.window_seconds)

        upsert = (
            pg_insert(RateLimitCounter)
            .values(
                bucket_key=rule.bucket_key,
                window_start=window_start,
                window_seconds=rule.window_seconds,
                count=1,
                expires_at=reset_at,
            )
            .on_conflict_do_update(
                index_elements=[
                    RateLimitCounter.bucket_key,
                    RateLimitCounter.window_start,
                    RateLimitCounter.window_seconds,
                ],
                set_={
                    "count": RateLimitCounter.count + 1,
                    "updated_at": current,
                },
            )
            .returning(RateLimitCounter.count)
        )
        count = (await db.execute(upsert)).scalar_one()
        if count > rule.limit:
            retry_after = max(1, math.ceil((reset_at - current).total_seconds()))
            blocked_retry_after.append(retry_after)

    await db.commit()

    if blocked_retry_after:
        retry_after = max(blocked_retry_after)
        raise AppError(
            code="RATE_LIMITED",
            message="Too many requests. Please try again later.",
            status_code=429,
            details={"retry_after_seconds": retry_after},
            headers={"Retry-After": str(retry_after)},
        )
