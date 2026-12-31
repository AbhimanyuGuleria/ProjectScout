"""PostgreSQL integration tests for Phase 8 workspace dashboard summary."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.enums import SourceName
from app.models.projects import Project, ProjectSource
from app.services.jobs import enqueue_job
from tests.integration.support import csrf_headers, register_and_login

pytestmark = pytest.mark.integration


async def test_dashboard_counts_and_owner_isolation(
    client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    assert (await client.get("/api/v1/me/dashboard")).status_code == 401

    now = datetime.now(UTC)
    async with session_factory() as session:
        p1 = Project(title="Dashboard Demo A", summary="First project")
        p2 = Project(title="Dashboard Demo B", summary="Second project")
        session.add_all([p1, p2])
        await session.flush()
        for p in (p1, p2):
            session.add(
                ProjectSource(
                    project_id=p.id,
                    source=SourceName.GITHUB,
                    external_id=f"org/{uuid4().hex[:8]}",
                    source_url=f"https://github.com/org/{uuid4().hex[:8]}",
                    attribution={"owner": "org"},
                    raw_payload={"fixture": True},
                    retrieved_at=now,
                )
            )
        await session.commit()
        p1_id, p2_id = p1.id, p2.id

    await register_and_login(client, email="dash-a@example.com")
    empty = (await client.get("/api/v1/me/dashboard")).json()
    assert empty["counts"]["saved_projects"] == 0
    assert empty["recent_views"] == []

    # Generate real activity across saved, views, comparison, report, roadmap
    await client.post(
        "/api/v1/saved-projects",
        json={"project_id": str(p1_id)},
        headers=csrf_headers(client),
    )
    await client.post(f"/api/v1/projects/{p1_id}/views", headers=csrf_headers(client))
    await client.post(
        "/api/v1/comparisons",
        json={"project_ids": [str(p1_id), str(p2_id)]},
        headers=csrf_headers(client),
    )
    await client.post(
        "/api/v1/analysis-reports",
        json={"project_id": str(p1_id)},
        headers=csrf_headers(client),
    )
    await client.post(
        "/api/v1/roadmaps",
        json={"project_id": str(p1_id)},
        headers=csrf_headers(client),
    )

    dash = (await client.get("/api/v1/me/dashboard")).json()
    assert dash["counts"]["saved_projects"] == 1
    assert dash["counts"]["project_views"] == 1
    assert dash["counts"]["comparisons"] == 1
    assert dash["counts"]["analysis_reports"] == 1
    assert dash["counts"]["roadmaps"] == 1
    assert dash["recent_views"][0]["project_id"] == str(p1_id)

    # Second user sees zero counts
    await register_and_login(client, email="dash-b@example.com")
    other = (await client.get("/api/v1/me/dashboard")).json()
    assert other["counts"]["saved_projects"] == 0
    assert other["counts"]["comparisons"] == 0
    assert other["counts"]["roadmaps"] == 0


async def test_job_polling_is_authenticated_and_owner_scoped(
    client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    login_body = await register_and_login(client, email="job-owner@example.com")
    owner_id = UUID(login_body["user"]["id"])
    async with session_factory() as session:
        owned_job, _ = await enqueue_job(
            session,
            "embedding_backfill",
            {"limit": 1},
            idempotency_key="owned-job",
            user_id=owner_id,
        )
        system_job, _ = await enqueue_job(
            session,
            "embedding_backfill",
            {"limit": 1},
            idempotency_key="system-job",
        )
        owned_job_id = owned_job.id
        system_job_id = system_job.id

    fetched = await client.get(f"/api/v1/jobs/{owned_job_id}")
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["id"] == str(owned_job_id)

    await register_and_login(client, email="job-other@example.com")
    assert (await client.get(f"/api/v1/jobs/{owned_job_id}")).status_code == 404
    assert (await client.get(f"/api/v1/jobs/{system_job_id}")).status_code == 404
    assert (await client.get(f"/api/v1/jobs/{uuid4()}")).status_code == 404

    client.cookies.clear()
    assert (await client.get(f"/api/v1/jobs/{owned_job_id}")).status_code == 401
