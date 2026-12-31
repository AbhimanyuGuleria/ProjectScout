"""Durable job creation and serialization helpers."""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.enums import JobStatus
from app.models.operations import Job


def _validation_error(message: str, field: str) -> AppError:
    return AppError(
        code="VALIDATION_ERROR",
        message=message,
        status_code=422,
        details={"field": field},
    )


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.astimezone(UTC).isoformat()


def job_to_dict(job: Job) -> dict[str, Any]:
    return {
        "id": str(job.id),
        "job_type": job.job_type,
        "status": job.status.value,
        "payload": job.payload,
        "priority": job.priority,
        "attempts": job.attempts,
        "max_attempts": job.max_attempts,
        "idempotency_key": job.idempotency_key,
        "run_at": _iso(job.run_at),
        "locked_at": _iso(job.locked_at),
        "locked_by": job.locked_by,
        "lease_expires_at": _iso(job.lease_expires_at),
        "result": job.result,
        "error_code": job.error_code,
        "error_message": job.error_message,
        "finished_at": _iso(job.finished_at),
        "created_at": _iso(job.created_at),
        "updated_at": _iso(job.updated_at),
    }


def _validate_payload(payload: object) -> dict[str, Any]:
    if not isinstance(payload, Mapping):
        raise _validation_error("Job payload must be a JSON object.", "payload")
    materialized = dict(payload)
    try:
        json.dumps(materialized, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise _validation_error("Job payload must be JSON-serializable.", "payload") from exc
    return materialized


async def enqueue_job(
    db: AsyncSession,
    job_type: str,
    payload: Mapping[str, Any],
    *,
    idempotency_key: str | None = None,
    priority: int = 0,
    max_attempts: int = 3,
    run_at: datetime | None = None,
    now: datetime | None = None,
    user_id: UUID | None = None,
) -> tuple[Job, bool]:
    """Insert a queued job, returning ``(job, created)``; duplicate keys return the existing job."""
    clean_type = job_type.strip() if isinstance(job_type, str) else ""
    if not clean_type or len(clean_type) > 80:
        raise _validation_error("job_type must be 1-80 characters.", "job_type")
    clean_payload = _validate_payload(payload)
    if isinstance(priority, bool) or not isinstance(priority, int) or not -100 <= priority <= 100:
        raise _validation_error("priority must be an integer between -100 and 100.", "priority")
    if (
        isinstance(max_attempts, bool)
        or not isinstance(max_attempts, int)
        or not 1 <= max_attempts <= 100
    ):
        raise _validation_error(
            "max_attempts must be an integer between 1 and 100.", "max_attempts"
        )

    clean_key: str | None = None
    if idempotency_key is not None:
        if not isinstance(idempotency_key, str):
            raise _validation_error("idempotency_key must be a string.", "idempotency_key")
        stripped_key = idempotency_key.strip()
        if len(stripped_key) > 120:
            raise _validation_error(
                "idempotency_key must be at most 120 characters.",
                "idempotency_key",
            )
        clean_key = stripped_key or None

    current = now or datetime.now(UTC)
    if current.tzinfo is None:
        raise _validation_error("now must be timezone-aware.", "now")
    scheduled_for = run_at or current
    if scheduled_for.tzinfo is None:
        raise _validation_error("run_at must be timezone-aware.", "run_at")

    base_insert = pg_insert(Job).values(
        user_id=user_id,
        job_type=clean_type,
        idempotency_key=clean_key,
        payload=clean_payload,
        status=JobStatus.QUEUED,
        priority=priority,
        attempts=0,
        max_attempts=max_attempts,
        run_at=scheduled_for,
    )
    if clean_key is not None:
        insert_statement = base_insert.on_conflict_do_nothing(
            index_elements=[Job.idempotency_key]
        ).returning(Job.id)
    else:
        insert_statement = base_insert.returning(Job.id)

    result = await db.execute(insert_statement)
    job_id = result.scalar_one_or_none()
    if job_id is None:
        if clean_key is None:
            raise RuntimeError("Job insert did not return an identifier.")
        existing = (
            await db.execute(select(Job).where(Job.idempotency_key == clean_key))
        ).scalar_one()
        await db.commit()
        return existing, False

    await db.commit()
    created_job = await db.get(Job, job_id)
    if created_job is None:
        raise RuntimeError("Inserted job could not be reloaded.")
    return created_job, True
