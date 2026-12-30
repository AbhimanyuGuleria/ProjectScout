"""PostgreSQL integration tests for durable jobs, leases, retries, and worker handlers."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.connectors.base import ConnectorError
from app.models.enums import JobStatus
from app.models.operations import Job
from app.models.projects import Project
from app.services.jobs import enqueue_job
from app.worker import (
    claim_next_job,
    complete_job,
    fail_job,
    run_worker_once,
)
from tests.conftest import build_test_settings
from tests.connector_fixtures import fixture_response, mock_connector_http

pytestmark = pytest.mark.integration


def _worker_settings(database_url: str, **overrides: object):
    values: dict[str, object] = {
        "database_url": database_url,
        "cookie_secure": False,
        "worker_lease_seconds": 120,
        "worker_retry_backoff_seconds": 30,
        "worker_retry_max_backoff_seconds": 3600,
        "worker_poll_interval_seconds": 0.1,
    }
    values.update(overrides)
    return build_test_settings(**values)


async def test_enqueue_idempotency_and_worker_success(
    session_factory: async_sessionmaker[AsyncSession],
    test_settings,
) -> None:
    now = datetime(2026, 3, 5, 10, 0, tzinfo=UTC)
    async with session_factory() as session:
        first_job, first_created = await enqueue_job(
            session,
            "github_fetch",
            {"owner": "example-org", "repo": "quantum-notes"},
            idempotency_key="github:example-org/quantum-notes",
            now=now,
        )
        duplicate_job, duplicate_created = await enqueue_job(
            session,
            "github_fetch",
            {"owner": "example-org", "repo": "different-payload-is-ignored"},
            idempotency_key="github:example-org/quantum-notes",
            now=now + timedelta(seconds=5),
        )
        assert first_created is True
        assert duplicate_created is False
        assert duplicate_job.id == first_job.id
        assert first_job.status is JobStatus.QUEUED
        assert first_job.attempts == 0
        first_id = first_job.id

    requests = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal requests
        requests += 1
        return fixture_response("github_repository.json")

    worker_settings = _worker_settings(test_settings.database_url)
    async with mock_connector_http(handler) as (http, sleeps):
        processed = await run_worker_once(
            session_factory,
            worker_settings,
            http,
            worker_id="worker-success",
            now=now,
        )
        assert processed is True
        assert requests == 1
        assert sleeps == []
        assert (
            await run_worker_once(
                session_factory,
                worker_settings,
                http,
                worker_id="worker-success",
                now=now,
            )
            is False
        )

    async with session_factory() as session:
        job = await session.get(Job, first_id)
        assert job is not None
        projects = (await session.execute(select(Project))).scalars().all()
        assert len(projects) == 1
        assert job.status is JobStatus.SUCCEEDED
        assert job.attempts == 1
        assert job.max_attempts == 3
        assert job.locked_by == "worker-success"
        assert job.locked_at == now
        assert job.lease_expires_at is None
        assert job.finished_at == now
        assert job.error_code is None
        assert job.error_message is None
        result = job.result
        assert result is not None
        assert result["source"] == "github"
        assert result["resource"] == "repositories.get"
        assert result["count"] == 1
        assert result["from_cache"] is False
        assert result["records"][0]["created"] is True
        assert result["records"][0]["project_id"] == str(projects[0].id)


async def test_claim_uses_priority_and_skips_locked_rows(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    now = datetime(2026, 3, 5, 11, 0, tzinfo=UTC)
    async with session_factory() as session:
        locked_job, _ = await enqueue_job(
            session,
            "github_fetch",
            {"owner": "a", "repo": "b"},
            priority=10,
            run_at=now - timedelta(seconds=1),
            idempotency_key="locked-job",
            now=now,
        )
        low_job, _ = await enqueue_job(
            session,
            "github_fetch",
            {"owner": "a", "repo": "b"},
            priority=0,
            run_at=now,
            idempotency_key="low-job",
            now=now,
        )
        future_job, _ = await enqueue_job(
            session,
            "github_fetch",
            {"owner": "a", "repo": "b"},
            priority=50,
            run_at=now + timedelta(seconds=100),
            idempotency_key="future-job",
            now=now,
        )
        locked_id = locked_job.id
        low_id = low_job.id
        future_id = future_job.id

    async with session_factory() as holder:
        held = (
            await holder.execute(select(Job).where(Job.id == locked_id).with_for_update())
        ).scalar_one()
        assert held.id == locked_id

        async with session_factory() as claimer:
            claimed_low = await claim_next_job(
                claimer,
                worker_id="worker-b",
                lease_seconds=60,
                now=now,
            )
            assert claimed_low is not None
            assert claimed_low.id == low_id
            assert claimed_low.status is JobStatus.RUNNING
            assert claimed_low.attempts == 1
            assert claimed_low.locked_by == "worker-b"
            assert claimed_low.locked_at == now
            assert claimed_low.lease_expires_at == now + timedelta(seconds=60)
        await holder.rollback()

    async with session_factory() as session:
        claimed_priority = await claim_next_job(
            session,
            worker_id="worker-c",
            lease_seconds=60,
            now=now,
        )
        assert claimed_priority is not None
        assert claimed_priority.id == locked_id
        assert claimed_priority.locked_by == "worker-c"

    async with session_factory() as session:
        no_more = await claim_next_job(
            session,
            worker_id="worker-d",
            lease_seconds=60,
            now=now,
        )
        assert no_more is None
        future = await session.get(Job, future_id)
        assert future is not None
        assert future.status is JobStatus.QUEUED
        assert future.attempts == 0


async def test_expired_leases_are_reclaimed_or_failed_at_max_attempts(
    session_factory: async_sessionmaker[AsyncSession],
    test_settings,
) -> None:
    now = datetime(2026, 3, 5, 12, 0, tzinfo=UTC)
    async with session_factory() as session:
        reclaimable, _ = await enqueue_job(
            session,
            "github_fetch",
            {"owner": "a", "repo": "b"},
            idempotency_key="reclaimable",
            max_attempts=3,
            now=now,
        )
        exhausted, _ = await enqueue_job(
            session,
            "github_fetch",
            {"owner": "a", "repo": "b"},
            idempotency_key="exhausted",
            max_attempts=2,
            now=now,
        )
        reclaimable_id = reclaimable.id
        exhausted_id = exhausted.id
    async with session_factory() as session:
        reclaim_row = await session.get(Job, reclaimable_id)
        exhausted_row = await session.get(Job, exhausted_id)
        assert reclaim_row is not None and exhausted_row is not None
        reclaim_row.status = JobStatus.RUNNING
        reclaim_row.attempts = 1
        reclaim_row.locked_by = "dead-worker"
        reclaim_row.locked_at = now - timedelta(minutes=5)
        reclaim_row.lease_expires_at = now - timedelta(seconds=10)
        exhausted_row.status = JobStatus.RUNNING
        exhausted_row.attempts = 2
        exhausted_row.locked_by = "dead-worker"
        exhausted_row.locked_at = now - timedelta(minutes=5)
        exhausted_row.lease_expires_at = now - timedelta(seconds=10)
        await session.commit()

    async with session_factory() as session:
        claimed = await claim_next_job(
            session,
            worker_id="worker-new",
            lease_seconds=120,
            now=now,
        )
        assert claimed is not None
        assert claimed.id == reclaimable_id
        assert claimed.status is JobStatus.RUNNING
        assert claimed.attempts == 2
        assert claimed.locked_by == "worker-new"
        assert claimed.locked_at == now
        assert claimed.lease_expires_at == now + timedelta(seconds=120)
        assert claimed.error_code is None
        assert claimed.finished_at is None

    async with session_factory() as session:
        exhausted_row = await session.get(Job, exhausted_id)
        assert exhausted_row is not None
        assert exhausted_row.status is JobStatus.FAILED
        assert exhausted_row.attempts == 2
        assert exhausted_row.error_code == "WORKER_LEASE_EXPIRED"
        assert exhausted_row.error_message == "Job lease expired after maximum attempts."
        assert exhausted_row.finished_at == now
        assert exhausted_row.lease_expires_at is None

        wrong_complete = await complete_job(
            session,
            job_id=reclaimable_id,
            worker_id="other-worker",
            result={"ok": True},
            now=now,
        )
        assert wrong_complete is False
        wrong_fail = await fail_job(
            session,
            job_id=reclaimable_id,
            worker_id="other-worker",
            error=ConnectorError("X", "x"),
            settings=test_settings,
            now=now,
        )
        assert wrong_fail is None
        still_running = await session.get(Job, reclaimable_id)
        assert still_running is not None
        assert still_running.status is JobStatus.RUNNING
        assert still_running.locked_by == "worker-new"


async def test_retryable_failure_requeues_then_succeeds(
    session_factory: async_sessionmaker[AsyncSession],
    test_settings,
) -> None:
    now = datetime(2026, 3, 5, 13, 0, tzinfo=UTC)
    async with session_factory() as session:
        job, _ = await enqueue_job(
            session,
            "github_fetch",
            {"owner": "example-org", "repo": "quantum-notes"},
            idempotency_key="retry-job",
            max_attempts=3,
            now=now,
        )
        job_id = job.id

    calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(503, json={"message": "temporarily unavailable"})
        return fixture_response("github_repository.json")

    worker_settings = _worker_settings(test_settings.database_url)
    async with mock_connector_http(handler, connector_http_max_retries=0) as (http, sleeps):
        assert (
            await run_worker_once(
                session_factory,
                worker_settings,
                http,
                worker_id="worker-retry",
                now=now,
            )
            is True
        )
        assert calls == 1

        async with session_factory() as session:
            job = await session.get(Job, job_id)
            assert job is not None
            assert job.status is JobStatus.QUEUED
            assert job.attempts == 1
            assert job.run_at == now + timedelta(seconds=30)
            assert job.locked_by is None
            assert job.locked_at is None
            assert job.lease_expires_at is None
            assert job.finished_at is None
            assert job.result is None
            assert job.error_code == "CONNECTOR_HTTP_ERROR"
            assert job.error_message is not None
            assert "503" in job.error_message

        assert (
            await run_worker_once(
                session_factory,
                worker_settings,
                http,
                worker_id="worker-retry",
                now=now + timedelta(seconds=29),
            )
            is False
        )
        assert calls == 1

        retry_time = now + timedelta(seconds=30)
        assert (
            await run_worker_once(
                session_factory,
                worker_settings,
                http,
                worker_id="worker-retry",
                now=retry_time,
            )
            is True
        )
        assert calls == 2
        assert sleeps == []

        async with session_factory() as session:
            job = await session.get(Job, job_id)
            assert job is not None
            assert job.status is JobStatus.SUCCEEDED
            assert job.attempts == 2
            assert job.run_at == now + timedelta(seconds=30)
            assert job.locked_by == "worker-retry"
            assert job.locked_at == retry_time
            assert job.lease_expires_at is None
            assert job.finished_at == retry_time
            assert job.error_code is None
            assert job.error_message is None
            result = job.result
            assert result is not None
            assert result["count"] == 1
            assert result["records"][0]["created"] is True

        assert (
            await run_worker_once(
                session_factory,
                worker_settings,
                http,
                worker_id="worker-retry",
                now=retry_time,
            )
            is False
        )

    async with session_factory() as session:
        project_count = (
            await session.execute(select(func.count()).select_from(Project))
        ).scalar_one()
        assert project_count == 1


async def test_non_retryable_error_and_max_attempts_fail_terminally(
    session_factory: async_sessionmaker[AsyncSession],
    test_settings,
) -> None:
    now = datetime(2026, 3, 5, 14, 0, tzinfo=UTC)
    async with session_factory() as session:
        invalid_job, _ = await enqueue_job(
            session,
            "github_fetch",
            {"owner": "example-org"},
            idempotency_key="invalid-job",
            priority=2,
            max_attempts=3,
            now=now,
        )
        unsupported_job, _ = await enqueue_job(
            session,
            "unknown_future_job",
            {},
            idempotency_key="unsupported-job",
            priority=1,
            max_attempts=3,
            now=now,
        )
        max_attempts_job, _ = await enqueue_job(
            session,
            "github_fetch",
            {"owner": "example-org", "repo": "quantum-notes"},
            idempotency_key="max-attempts-job",
            priority=0,
            max_attempts=1,
            now=now,
        )
        invalid_id = invalid_job.id
        unsupported_id = unsupported_job.id
        max_attempts_id = max_attempts_job.id

    network_calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal network_calls
        network_calls += 1
        return httpx.Response(503, json={"message": "unavailable"})

    worker_settings = _worker_settings(test_settings.database_url)
    async with mock_connector_http(handler, connector_http_max_retries=0) as (http, _sleeps):
        for job_id, expected_code in (
            (invalid_id, "JOB_INVALID_PAYLOAD"),
            (unsupported_id, "JOB_TYPE_UNSUPPORTED"),
            (max_attempts_id, "CONNECTOR_HTTP_ERROR"),
        ):
            assert (
                await run_worker_once(
                    session_factory,
                    worker_settings,
                    http,
                    worker_id="worker-terminal",
                    now=now,
                )
                is True
            )
            async with session_factory() as session:
                job = await session.get(Job, job_id)
                assert job is not None
                assert job.status is JobStatus.FAILED
                assert job.attempts == 1
                assert job.error_code == expected_code
                assert job.finished_at == now
                assert job.lease_expires_at is None
                assert job.locked_by == "worker-terminal"
        assert (
            await run_worker_once(
                session_factory,
                worker_settings,
                http,
                worker_id="worker-terminal",
                now=now,
            )
            is False
        )
    assert network_calls == 1

    async with session_factory() as session:
        project_count = (
            await session.execute(select(func.count()).select_from(Project))
        ).scalar_one()
        assert project_count == 0
