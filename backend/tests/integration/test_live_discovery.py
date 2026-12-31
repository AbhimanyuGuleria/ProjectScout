"""End-to-end tests for live discovery, worker post-processing, and source dedup."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Iterator
from datetime import UTC, datetime
from uuid import UUID

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cli import main
from app.connectors.base import ConnectorHttpClient, NormalizedSourceRecord
from app.core.config import get_settings
from app.db.session import get_engine
from app.models.enums import JobStatus, SourceName
from app.models.operations import Job
from app.models.projects import Project, ProjectEmbedding, ProjectSource
from app.services import connectors as connector_service
from app.worker import run_worker_once
from tests.connector_fixtures import fixture_response, mock_connector_http
from tests.integration.support import csrf_headers, register_and_login

pytestmark = pytest.mark.integration


def _connector_handler(request: httpx.Request) -> httpx.Response:
    if request.url.host == "api.github.com" and request.url.path == "/search/repositories":
        return fixture_response("github_search.json")
    if request.url.host == "export.arxiv.org":
        return fixture_response("arxiv_feed.xml")
    if request.url.host == "huggingface.co" and request.url.path in {
        "/api/models",
        "/api/datasets",
    }:
        return fixture_response("huggingface_search.json")
    raise AssertionError(f"Unexpected request: {request.url}")


@pytest.fixture
def configured_cli(database_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    get_settings.cache_clear()
    get_engine.cache_clear()
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("EMBEDDING_PROVIDER", "hashing")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    get_settings.cache_clear()
    try:
        yield
    finally:
        get_engine.cache_clear()
        get_settings.cache_clear()


async def test_live_discovery_search_flow_returns_enriched_ranked_projects(
    client: httpx.AsyncClient,
    client_factory,
    session_factory: async_sessionmaker[AsyncSession],
    test_settings,
) -> None:
    # Authentication and CSRF are required before queueing live discovery.
    unauthenticated = await client.post(
        "/api/v1/search/discover", json={"query": "quantum computing", "limit": 3}
    )
    assert unauthenticated.status_code == 401

    await register_and_login(client, email="discover-flow@example.com")
    no_csrf = await client.post(
        "/api/v1/search/discover", json={"query": "quantum computing", "limit": 3}
    )
    assert no_csrf.status_code == 403

    discover = await client.post(
        "/api/v1/search/discover",
        json={"query": "quantum computing", "limit": 3},
        headers=csrf_headers(client),
    )
    assert discover.status_code == 202
    payload = discover.json()
    assert payload["query"] == "quantum computing"
    assert [job["source"] for job in payload["jobs"]] == ["github", "arxiv", "huggingface"]
    assert {job["job_type"] for job in payload["jobs"]} == {
        "github_search",
        "arxiv_search",
        "huggingface_search",
    }
    job_ids = [UUID(job["id"]) for job in payload["jobs"]]

    # Repeating the same search inside the hour reuses the queued jobs.
    repeat = await client.post(
        "/api/v1/search/discover",
        json={"query": "quantum computing", "limit": 3},
        headers=csrf_headers(client),
    )
    assert repeat.status_code == 202
    assert [job["id"] for job in repeat.json()["jobs"]] == [str(job_id) for job_id in job_ids]
    async with session_factory() as session:
        assert (await session.execute(select(func.count(Job.id)))).scalar_one() == 3

    # Jobs are owner-scoped.
    other = await client_factory()
    await register_and_login(other, email="discover-other@example.com")
    assert (await other.get(f"/api/v1/jobs/{job_ids[0]}")).status_code == 404

    # The existing worker processes each queued search, enriches, and embeds results.
    async with mock_connector_http(_connector_handler) as (http, _sleeps):
        for index in range(3):
            did_work = await run_worker_once(
                session_factory,
                test_settings,
                http,
                worker_id=f"discovery-worker-{index}",
            )
            assert did_work is True
        assert (
            await run_worker_once(
                session_factory,
                test_settings,
                http,
                worker_id="discovery-worker-extra",
            )
            is False
        )

    # Owner can poll each job and see completed metadata with existing result keys.
    for job_id in job_ids:
        job_res = await client.get(f"/api/v1/jobs/{job_id}")
        assert job_res.status_code == 200
        job = job_res.json()
        assert job["status"] == "succeeded"
        assert job["result"]["count"] >= 1
        assert "records" in job["result"]
        assert job["result"]["enrichment"]["enriched"] >= 1
        assert job["result"]["embeddings"]["embedded"] >= 1

    async with session_factory() as session:
        projects = (await session.execute(select(Project))).scalars().all()
        assert len(projects) == 4
        assert all(project.difficulty_level is not None for project in projects)
        assert all(project.estimated_duration is not None for project in projects)
        assert all(project.hardware_level is not None for project in projects)
        embeddings = (await session.execute(select(ProjectEmbedding))).scalars().all()
        assert len(embeddings) == 4
        succeeded = (
            await session.execute(select(Job).where(Job.status == JobStatus.SUCCEEDED))
        ).scalars().all()
        assert len(succeeded) == 3

    # Searching now returns ranked, explained results from the freshly discovered projects.
    search = await client.post(
        "/api/v1/search",
        json={"query": "quantum computing", "limit": 10},
        headers=csrf_headers(client),
    )
    assert search.status_code == 200
    results = search.json()["results"]
    assert results
    titles = [result["project"]["title"] for result in results]
    assert "example-org/quantum-notes" in titles
    top = results[0]
    assert top["match_reasons"]
    assert top["project"]["enrichment"]["difficulty_level"] is not None
    assert top["project"]["enrichment"]["estimated_duration"] is not None


async def test_cross_source_dedup_merges_matching_titles_without_overwriting_facts(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    now = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)
    github_record = NormalizedSourceRecord(
        source=SourceName.GITHUB,
        external_id="424242",
        source_url="https://github.com/example-org/quantum-notes-toolkit",
        title="example-org/quantum-notes-toolkit",
        summary="GitHub toolkit summary.",
        primary_language="Python",
        stars_count=420,
        attribution={"owner": "example-org"},
        raw_payload={"id": 424242},
    )
    arxiv_record = NormalizedSourceRecord(
        source=SourceName.ARXIV,
        external_id="2603.00001",
        source_url="https://arxiv.org/abs/2603.00001",
        title="Quantum Notes Toolkits",
        summary="Paper summary for the toolkit.",
        attribution={"authors": ["A. Researcher"]},
        raw_payload={"id": "2603.00001"},
    )
    same_source_duplicate = NormalizedSourceRecord(
        source=SourceName.GITHUB,
        external_id="999999",
        source_url="https://github.com/another-org/quantum-notes-toolkit",
        title="another-org/quantum-notes-toolkit",
        summary="A different GitHub repository.",
        primary_language="JavaScript",
        stars_count=5,
        raw_payload={"id": 999999},
    )

    async with session_factory() as session:
        first = await connector_service.ingest_records(
            session, [github_record], retrieved_at=now
        )
        second = await connector_service.ingest_records(
            session, [arxiv_record, same_source_duplicate], retrieved_at=now
        )

    assert len(first) == 1 and first[0].created is True
    assert len(second) == 2
    merged, separate = second
    assert merged.created is False
    assert merged.project_id == first[0].project_id
    assert merged.external_id == "2603.00001"
    assert separate.created is True
    assert separate.project_id != first[0].project_id

    async with session_factory() as session:
        assert (await session.execute(select(func.count(Project.id)))).scalar_one() == 2
        project = await session.get(Project, first[0].project_id)
        assert project is not None
        assert project.title == "example-org/quantum-notes-toolkit"
        assert project.summary == "GitHub toolkit summary."
        assert project.primary_language == "Python"
        assert project.stars_count == 420
        sources = (
            await session.execute(
                select(ProjectSource)
                .where(ProjectSource.project_id == first[0].project_id)
                .order_by(ProjectSource.source)
            )
        ).scalars().all()
        assert [source.source for source in sources] == [SourceName.ARXIV, SourceName.GITHUB]
        assert {source.source_url for source in sources} == {
            "https://arxiv.org/abs/2603.00001",
            "https://github.com/example-org/quantum-notes-toolkit",
        }


async def test_cli_prefill_searches_sources_then_enriches_and_embeds(
    configured_cli: None,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    del configured_cli
    original_from_settings = ConnectorHttpClient.from_settings

    def fake_from_settings(
        cls: type[ConnectorHttpClient],
        settings,
        *,
        client: httpx.AsyncClient | None = None,
        sleep=None,
    ) -> ConnectorHttpClient:
        if client is None:
            client = httpx.AsyncClient(transport=httpx.MockTransport(_connector_handler))
        if sleep is None:
            return original_from_settings(settings, client=client)
        return original_from_settings(settings, client=client, sleep=sleep)

    monkeypatch.setattr(ConnectorHttpClient, "from_settings", classmethod(fake_from_settings))

    exit_code = await asyncio.to_thread(
        main, ["prefill", "--query", "quantum", "--limit", "1"]
    )
    lines = capsys.readouterr().out.strip().splitlines()
    assert lines
    payload = json.loads(lines[-1])
    assert exit_code == 0
    assert payload["queries"] == ["quantum"]
    search_sources = [item["source"] for item in payload["searches"]]
    assert search_sources == ["github", "arxiv", "huggingface:model", "huggingface:dataset"]
    assert payload["errors"] == []
    assert payload["projects_found"] == 4
    assert payload["enrichment"]["enriched"] == 4
    assert payload["embeddings"]["embedded"] == 4

    async with session_factory() as session:
        assert (await session.execute(select(func.count(Project.id)))).scalar_one() == 4
        assert (await session.execute(select(func.count(ProjectEmbedding.id)))).scalar_one() == 4
        projects = (await session.execute(select(Project))).scalars().all()
        assert all(project.difficulty_level is not None for project in projects)
