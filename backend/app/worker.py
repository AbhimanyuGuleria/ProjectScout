"""Background worker: claims durable jobs with leases, dispatches handlers, records outcomes."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import os
import socket
import time
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import structlog
from sqlalchemy import and_, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.connectors.base import ConnectorError, ConnectorHttpClient
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.logging import configure_logging
from app.db.session import (
    check_database_ready,
    create_session_factory,
    dispose_engine,
    get_engine,
)
from app.models.enums import JobStatus
from app.models.operations import Job
from app.services import connectors as connector_service
from app.services import embeddings as embedding_service
from app.services import enrichment as enrichment_service
from app.services.embeddings import EmbeddingError, get_embedding_provider
from app.services.jobs import enqueue_job

logger = structlog.get_logger("projectscout.worker")

SUPPORTED_JOB_TYPES = frozenset(
    {
        "github_fetch",
        "github_search",
        "arxiv_fetch",
        "arxiv_search",
        "huggingface_fetch",
        "huggingface_search",
        "embed_project",
        "embedding_backfill",
        "enrich_project",
        "enrichment_backfill",
    }
)


def resolve_worker_id(settings: Settings) -> str:
    if settings.worker_id:
        return settings.worker_id[:100]
    host = socket.gethostname().split(".")[0]
    generated = f"{host}-{os.getpid()}-{uuid4().hex[:8]}"
    return generated[:100]


def retry_delay_seconds(
    attempt: int,
    *,
    base_seconds: int,
    max_backoff_seconds: int,
    retry_after_seconds: int | None = None,
) -> int:
    exponent = max(0, attempt - 1)
    exponential = base_seconds * (2**exponent)
    delay = max(exponential, retry_after_seconds or 0)
    return max(0, min(delay, max_backoff_seconds))


def _job_payload_error(message: str) -> ConnectorError:
    return ConnectorError("JOB_INVALID_PAYLOAD", message, retryable=False)


def _validate_payload_keys(
    payload: object,
    *,
    required: set[str],
    optional: set[str] | None = None,
) -> dict[str, Any]:
    if not isinstance(payload, Mapping):
        raise _job_payload_error("Job payload must be a JSON object.")
    allowed = required | (optional or set())
    received = set(payload.keys())
    unknown = sorted(received - allowed)
    if unknown:
        raise _job_payload_error(f"Unexpected job payload field(s): {', '.join(unknown)}.")
    missing = sorted(required - received)
    if missing:
        raise _job_payload_error(f"Missing job payload field(s): {', '.join(missing)}.")
    return dict(payload)


def _payload_uuid(value: object, *, field: str) -> UUID:
    if not isinstance(value, str):
        raise _job_payload_error(f"Job payload field '{field}' must be a UUID string.")
    try:
        return UUID(value)
    except ValueError:
        raise _job_payload_error(f"Job payload field '{field}' must be a valid UUID.") from None


def _payload_bool(value: object, *, field: str) -> bool:
    if not isinstance(value, bool):
        raise _job_payload_error(f"Job payload field '{field}' must be a boolean.")
    return value


async def dispatch_job(
    session: AsyncSession,
    settings: Settings,
    http: ConnectorHttpClient,
    job_type: str,
    payload: object,
) -> dict[str, Any]:
    if job_type == "enrich_project":
        fields = _validate_payload_keys(
            payload,
            required={"project_id"},
            optional={"force"},
        )
        project_id = _payload_uuid(fields["project_id"], field="project_id")
        force = _payload_bool(fields.get("force", False), field="force")
        enrich_summary = await enrichment_service.enrich_projects(
            session,
            project_ids=[project_id],
            force=force,
        )
        return enrich_summary.to_dict()
    if job_type == "enrichment_backfill":
        fields = _validate_payload_keys(
            payload,
            required=set(),
            optional={"project_ids", "limit", "force"},
        )
        enrich_project_ids: list[UUID] | None = None
        if "project_ids" in fields:
            raw_ids = fields["project_ids"]
            if not isinstance(raw_ids, list):
                raise _job_payload_error(
                    "Job payload field 'project_ids' must be a list of UUID strings."
                )
            enrich_project_ids = [_payload_uuid(item, field="project_ids") for item in raw_ids]
        raw_limit = fields.get("limit", 100)
        if (
            isinstance(raw_limit, bool)
            or not isinstance(raw_limit, int)
            or not 1 <= raw_limit <= 500
        ):
            raise _job_payload_error(
                "Job payload field 'limit' must be an integer between 1 and 500."
            )
        force = _payload_bool(fields.get("force", False), field="force")
        enrich_summary = await enrichment_service.enrich_projects(
            session,
            project_ids=enrich_project_ids,
            limit=raw_limit,
            force=force,
        )
        return enrich_summary.to_dict()
    if job_type == "embed_project":
        fields = _validate_payload_keys(
            payload,
            required={"project_id"},
            optional={"force"},
        )
        project_id = _payload_uuid(fields["project_id"], field="project_id")
        force = _payload_bool(fields.get("force", False), field="force")
        provider = get_embedding_provider(settings)
        embedded = await embedding_service.embed_project(
            session,
            settings,
            provider,
            project_id,
            force=force,
        )
        return embedded.as_dict()
    if job_type == "embedding_backfill":
        fields = _validate_payload_keys(
            payload,
            required=set(),
            optional={"project_ids", "limit", "force"},
        )
        project_ids: list[UUID] | None = None
        if "project_ids" in fields:
            raw_ids = fields["project_ids"]
            if not isinstance(raw_ids, list):
                raise _job_payload_error(
                    "Job payload field 'project_ids' must be a list of UUID strings."
                )
            project_ids = [_payload_uuid(item, field="project_ids") for item in raw_ids]
        raw_limit = fields.get("limit", 100)
        if (
            isinstance(raw_limit, bool)
            or not isinstance(raw_limit, int)
            or not 1 <= raw_limit <= 500
        ):
            raise _job_payload_error(
                "Job payload field 'limit' must be an integer between 1 and 500."
            )
        force = _payload_bool(fields.get("force", False), field="force")
        provider = get_embedding_provider(settings)
        summary = await embedding_service.backfill_project_embeddings(
            session,
            settings,
            provider,
            project_ids=project_ids,
            limit=raw_limit,
            force=force,
        )
        return summary.as_dict()
    if job_type == "github_fetch":
        fields = _validate_payload_keys(payload, required={"owner", "repo"})
        outcome = await connector_service.fetch_github_repository(
            session,
            settings,
            http,
            fields["owner"],
            fields["repo"],
        )
    elif job_type == "github_search":
        fields = _validate_payload_keys(payload, required={"query"}, optional={"limit"})
        outcome = await connector_service.search_github_repositories(
            session,
            settings,
            http,
            fields["query"],
            limit=fields.get("limit", 10),
        )
    elif job_type == "arxiv_fetch":
        fields = _validate_payload_keys(payload, required={"ids"})
        outcome = await connector_service.fetch_arxiv_papers(
            session,
            settings,
            http,
            fields["ids"],
        )
    elif job_type == "arxiv_search":
        fields = _validate_payload_keys(payload, required={"query"}, optional={"limit"})
        outcome = await connector_service.search_arxiv_papers(
            session,
            settings,
            http,
            fields["query"],
            limit=fields.get("limit", 10),
        )
    elif job_type == "huggingface_fetch":
        fields = _validate_payload_keys(payload, required={"resource", "repo_id"})
        outcome = await connector_service.fetch_huggingface_resource(
            session,
            settings,
            http,
            fields["resource"],
            fields["repo_id"],
        )
    elif job_type == "huggingface_search":
        fields = _validate_payload_keys(
            payload,
            required={"query"},
            optional={"resource", "limit"},
        )
        outcome = await connector_service.search_huggingface_resources(
            session,
            settings,
            http,
            fields.get("resource", "model"),
            fields["query"],
            limit=fields.get("limit", 10),
        )
    else:
        raise ConnectorError(
            "JOB_TYPE_UNSUPPORTED",
            f"Unsupported job type: {job_type}.",
            retryable=False,
        )
    result = outcome.as_dict()
    if job_type in _SEARCH_JOB_TYPES:
        await _postprocess_discovered_projects(session, settings, result, outcome.records)
    return result


_SEARCH_JOB_TYPES = frozenset({"github_search", "arxiv_search", "huggingface_search"})


async def _postprocess_discovered_projects(
    session: AsyncSession,
    settings: Settings,
    result: dict[str, Any],
    records: tuple[Any, ...],
) -> None:
    """Tag, estimate difficulty/time, and embed projects returned by live searches."""
    project_ids = list(dict.fromkeys(record.project_id for record in records))
    if not project_ids:
        return
    try:
        enrichment = await enrichment_service.enrich_projects(
            session, project_ids=project_ids, force=True
        )
        result["enrichment"] = {
            "enriched": enrichment.enriched,
            "skipped": enrichment.skipped,
        }
    except Exception:
        await session.rollback()
        logger.exception("worker.discovery_enrichment_failed")
        result["enrichment"] = {"error": "ENRICHMENT_FAILED"}
    try:
        sorted_ids = sorted(str(pid) for pid in project_ids)
        digest = hashlib.sha256(",".join(sorted_ids).encode("utf-8")).hexdigest()[:16]
        embed_job, created = await enqueue_job(
            session,
            "embedding_backfill",
            {"project_ids": sorted_ids, "limit": len(sorted_ids), "force": False},
            idempotency_key=f"embed-discover:{digest}",
            priority=-10,
        )
        result["embeddings"] = {
            "queued_job_id": str(embed_job.id),
            "queued": created,
            "count": len(sorted_ids),
        }
    except EmbeddingError as exc:
        await session.rollback()
        logger.warning(
            "worker.discovery_embedding_unavailable",
            error_code=exc.code,
        )
        result["embeddings"] = {"error": exc.code}
    except Exception:
        await session.rollback()
        logger.exception("worker.discovery_embedding_failed")
        result["embeddings"] = {"error": "EMBEDDING_FAILED"}


async def claim_next_job(
    db: AsyncSession,
    *,
    worker_id: str,
    lease_seconds: int,
    now: datetime | None = None,
) -> Job | None:
    """Recover expired leases and claim one eligible job with FOR UPDATE SKIP LOCKED."""
    current = now or datetime.now(UTC)
    if current.tzinfo is None:
        raise ValueError("now must be timezone-aware.")
    if not worker_id.strip():
        raise ValueError("worker_id must be non-empty.")

    await db.execute(
        update(Job)
        .where(
            Job.status == JobStatus.RUNNING,
            Job.lease_expires_at.is_not(None),
            Job.lease_expires_at <= current,
            Job.attempts >= Job.max_attempts,
        )
        .values(
            status=JobStatus.FAILED,
            error_code="WORKER_LEASE_EXPIRED",
            error_message="Job lease expired after maximum attempts.",
            finished_at=current,
            lease_expires_at=None,
        )
    )
    eligible = or_(
        and_(Job.status == JobStatus.QUEUED, Job.run_at <= current),
        and_(
            Job.status == JobStatus.RUNNING,
            Job.lease_expires_at.is_not(None),
            Job.lease_expires_at <= current,
            Job.attempts < Job.max_attempts,
        ),
    )
    statement = (
        select(Job)
        .where(eligible)
        .order_by(Job.priority.desc(), Job.run_at.asc(), Job.created_at.asc())
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    job = (await db.execute(statement)).scalar_one_or_none()
    if job is None:
        await db.commit()
        return None

    job.status = JobStatus.RUNNING
    job.attempts += 1
    job.locked_by = worker_id
    job.locked_at = current
    job.lease_expires_at = current + timedelta(seconds=lease_seconds)
    job.result = None
    job.error_code = None
    job.error_message = None
    job.finished_at = None
    await db.commit()
    return job


async def complete_job(
    db: AsyncSession,
    *,
    job_id: UUID,
    worker_id: str,
    result: dict[str, Any],
    now: datetime | None = None,
) -> bool:
    current = now or datetime.now(UTC)
    outcome = await db.execute(
        update(Job)
        .where(
            Job.id == job_id,
            Job.status == JobStatus.RUNNING,
            Job.locked_by == worker_id,
        )
        .values(
            status=JobStatus.SUCCEEDED,
            result=result,
            error_code=None,
            error_message=None,
            finished_at=current,
            lease_expires_at=None,
        )
        .returning(Job.id)
    )
    updated = outcome.scalar_one_or_none() is not None
    await db.commit()
    return updated


async def fail_job(
    db: AsyncSession,
    *,
    job_id: UUID,
    worker_id: str,
    error: ConnectorError,
    settings: Settings,
    now: datetime | None = None,
) -> JobStatus | None:
    """Record a failed attempt, re-queueing retryable work while attempts remain."""
    current = now or datetime.now(UTC)
    job = (
        await db.execute(
            select(Job)
            .where(
                Job.id == job_id,
                Job.status == JobStatus.RUNNING,
                Job.locked_by == worker_id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if job is None:
        await db.rollback()
        return None

    error_code = error.code[:64]
    error_message = error.message[:2000]
    if error.retryable and job.attempts < job.max_attempts:
        delay = retry_delay_seconds(
            job.attempts,
            base_seconds=settings.worker_retry_backoff_seconds,
            max_backoff_seconds=settings.worker_retry_max_backoff_seconds,
            retry_after_seconds=error.retry_after_seconds,
        )
        job.status = JobStatus.QUEUED
        job.run_at = current + timedelta(seconds=delay)
        job.locked_at = None
        job.locked_by = None
        job.lease_expires_at = None
        job.error_code = error_code
        job.error_message = error_message
        job.finished_at = None
        new_status = JobStatus.QUEUED
    else:
        job.status = JobStatus.FAILED
        job.lease_expires_at = None
        job.error_code = error_code
        job.error_message = error_message
        job.finished_at = current
        new_status = JobStatus.FAILED
    await db.commit()
    return new_status


def _connector_error_from_exception(exc: Exception) -> ConnectorError:
    if isinstance(exc, ConnectorError):
        return exc
    if isinstance(exc, EmbeddingError):
        return ConnectorError(exc.code, exc.message, retryable=exc.retryable)
    if isinstance(exc, AppError):
        retry_after: int | None = None
        if isinstance(exc.details, Mapping):
            raw = exc.details.get("retry_after_seconds")
            if isinstance(raw, int):
                retry_after = raw
        return ConnectorError(
            exc.code,
            exc.message,
            retryable=exc.code == "RATE_LIMITED",
            retry_after_seconds=retry_after,
        )
    logger.exception("worker.handler_error", error_type=type(exc).__name__)
    return ConnectorError(
        "JOB_HANDLER_ERROR",
        f"Unexpected worker error: {type(exc).__name__}.",
        retryable=False,
    )


async def execute_claimed_job(
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    http: ConnectorHttpClient,
    job: Job,
    *,
    worker_id: str,
    now: datetime | None = None,
) -> JobStatus | None:
    try:
        async with session_factory() as session:
            result = await dispatch_job(session, settings, http, job.job_type, job.payload)
    except Exception as exc:
        error = _connector_error_from_exception(exc)
        async with session_factory() as session:
            new_status = await fail_job(
                session,
                job_id=job.id,
                worker_id=worker_id,
                error=error,
                settings=settings,
                now=now,
            )
        if new_status is JobStatus.QUEUED:
            logger.info(
                "worker.job_retry_scheduled",
                job_id=str(job.id),
                job_type=job.job_type,
                attempts=job.attempts,
                max_attempts=job.max_attempts,
                error_code=error.code,
            )
        elif new_status is JobStatus.FAILED:
            logger.warning(
                "worker.job_failed",
                job_id=str(job.id),
                job_type=job.job_type,
                attempts=job.attempts,
                error_code=error.code,
            )
        else:
            logger.warning("worker.job_lease_lost", job_id=str(job.id))
        return new_status

    async with session_factory() as session:
        completed = await complete_job(
            session,
            job_id=job.id,
            worker_id=worker_id,
            result=result,
            now=now,
        )
    if not completed:
        logger.warning("worker.job_lease_lost", job_id=str(job.id))
        return None
    logger.info(
        "worker.job_succeeded",
        job_id=str(job.id),
        job_type=job.job_type,
        attempts=job.attempts,
    )
    return JobStatus.SUCCEEDED


async def run_worker_once(
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    http: ConnectorHttpClient,
    *,
    worker_id: str,
    now: datetime | None = None,
) -> bool:
    async with session_factory() as session:
        job = await claim_next_job(
            session,
            worker_id=worker_id,
            lease_seconds=settings.worker_lease_seconds,
            now=now,
        )
    if job is None:
        return False
    logger.info(
        "worker.job_claimed",
        job_id=str(job.id),
        job_type=job.job_type,
        attempt=job.attempts,
    )
    await execute_claimed_job(
        session_factory,
        settings,
        http,
        job,
        worker_id=worker_id,
        now=now,
    )
    return True


def select_auto_refresh_topic(
    topics: list[str],
    *,
    interval_hours: float,
    now: datetime,
) -> tuple[str, str]:
    """Deterministically pick the next topic and time bucket for periodic refreshes."""
    if not topics:
        raise ValueError("catalog_auto_refresh_topics must not be empty.")
    interval_seconds = max(60, int(interval_hours * 3600))
    slot = int(now.timestamp()) // interval_seconds
    topic = topics[slot % len(topics)].strip()
    return topic, str(slot)


async def enqueue_auto_refresh_batch(
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    *,
    now: datetime | None = None,
) -> int:
    """Enqueue one low-priority, idempotent refresh batch across sources."""
    if not settings.catalog_auto_refresh_enabled or not settings.catalog_auto_refresh_topics:
        return 0
    current = now or datetime.now(UTC)
    topic, bucket = select_auto_refresh_topic(
        settings.catalog_auto_refresh_topics,
        interval_hours=settings.catalog_auto_refresh_interval_hours,
        now=current,
    )
    digest = hashlib.sha256(topic.casefold().encode("utf-8")).hexdigest()[:12]
    specs: tuple[tuple[str, str, dict[str, Any]], ...] = (
        ("github", "github_search", {"query": topic, "limit": settings.catalog_auto_refresh_limit}),
        ("arxiv", "arxiv_search", {"query": topic, "limit": settings.catalog_auto_refresh_limit}),
        (
            "hf_space",
            "huggingface_search",
            {"resource": "space", "query": topic, "limit": settings.catalog_auto_refresh_limit},
        ),
    )
    created_count = 0
    async with session_factory() as session:
        for label, job_type, payload in specs:
            key = f"auto-refresh:{label}:{digest}:{bucket}"
            _, created = await enqueue_job(
                session,
                job_type,
                payload,
                idempotency_key=key,
                priority=-20,
                now=current,
            )
            if created:
                created_count += 1
    if created_count:
        logger.info(
            "worker.catalog_refresh_enqueued",
            topic=topic,
            bucket=bucket,
            jobs_created=created_count,
        )
    return created_count


async def _prewarm_worker_embeddings(settings: Settings) -> None:
    started = time.monotonic()
    try:
        provider = get_embedding_provider(settings)
        await asyncio.to_thread(provider.embed_query, "project scout warmup")
        logger.info(
            "worker.embedding_prewarmed",
            model=provider.config_key,
            duration_ms=round((time.monotonic() - started) * 1000, 1),
        )
    except Exception as exc:
        logger.warning(
            "worker.embedding_prewarm_failed",
            error_type=type(exc).__name__,
        )


async def run_worker(
    *,
    settings: Settings | None = None,
    stop_event: asyncio.Event | None = None,
) -> None:
    active_settings = settings or get_settings()
    configure_logging(active_settings)
    worker_id = resolve_worker_id(active_settings)
    engine = get_engine()
    session_factory = create_session_factory(engine)
    http = ConnectorHttpClient.from_settings(active_settings)
    last_heartbeat = 0.0
    last_refresh_check = 0.0
    refresh_check_interval = max(
        60.0,
        min(active_settings.catalog_auto_refresh_interval_hours * 3600.0, 900.0),
    )
    logger.info(
        "worker.started",
        environment=active_settings.app_env,
        worker_id=worker_id,
        auto_refresh=active_settings.catalog_auto_refresh_enabled,
    )
    prewarm_task = asyncio.create_task(_prewarm_worker_embeddings(active_settings))
    try:
        while stop_event is None or not stop_event.is_set():
            monotonic_before = time.monotonic()
            if (
                active_settings.catalog_auto_refresh_enabled
                and monotonic_before - last_refresh_check >= refresh_check_interval
            ):
                last_refresh_check = monotonic_before
                try:
                    await enqueue_auto_refresh_batch(session_factory, active_settings)
                except Exception as exc:
                    logger.warning(
                        "worker.catalog_refresh_error",
                        error_type=type(exc).__name__,
                    )
            worked = False
            try:
                worked = await run_worker_once(
                    session_factory,
                    active_settings,
                    http,
                    worker_id=worker_id,
                )
            except Exception as exc:
                logger.exception(
                    "worker.loop_error",
                    error_type=type(exc).__name__,
                )

            monotonic_now = time.monotonic()
            if monotonic_now - last_heartbeat >= active_settings.worker_heartbeat_seconds:
                readiness = await check_database_ready(engine)
                if readiness.database and readiness.pgvector:
                    logger.info(
                        "worker.heartbeat",
                        worker_id=worker_id,
                        database="ok",
                        pgvector_version=readiness.pgvector_version,
                    )
                else:
                    logger.warning(
                        "worker.heartbeat_degraded",
                        worker_id=worker_id,
                        database="ok" if readiness.database else "unavailable",
                        pgvector="ok" if readiness.pgvector else "unavailable",
                        error=readiness.error,
                    )
                last_heartbeat = monotonic_now

            if not worked:
                await asyncio.sleep(active_settings.worker_poll_interval_seconds)
    finally:
        if not prewarm_task.done():
            prewarm_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await prewarm_task
        await http.aclose()
        await dispose_engine()


def main() -> None:
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(run_worker())


if __name__ == "__main__":
    main()
