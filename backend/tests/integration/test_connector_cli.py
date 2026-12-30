"""Integration tests for CLI source connectors and durable job enqueueing."""

from __future__ import annotations

import asyncio
import json
from collections import Counter

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cli import main
from app.connectors.base import ConnectorHttpClient
from app.core.config import get_settings
from app.db.session import get_engine
from app.models.operations import ConnectorCache, Job
from app.models.projects import Project, ProjectSource
from tests.connector_fixtures import fixture_response

pytestmark = pytest.mark.integration


@pytest.fixture
def configured_cli(database_url: str, monkeypatch: pytest.MonkeyPatch):
    get_settings.cache_clear()
    get_engine.cache_clear()
    monkeypatch.setenv("DATABASE_URL", database_url)
    get_settings.cache_clear()
    try:
        yield
    finally:
        get_engine.cache_clear()
        get_settings.cache_clear()


async def test_cli_enqueue_outputs_json_and_is_idempotent(
    configured_cli: None,
    capsys: pytest.CaptureFixture[str],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async def run_cli(*argv: str) -> tuple[int, dict[str, object]]:
        exit_code = await asyncio.to_thread(main, list(argv))
        lines = capsys.readouterr().out.strip().splitlines()
        assert lines
        return exit_code, json.loads(lines[-1])

    argv = (
        "enqueue",
        "github_fetch",
        "--payload",
        '{"owner": "example-org", "repo": "quantum-notes"}',
        "--idempotency-key",
        "cli-key",
        "--priority",
        "5",
        "--max-attempts",
        "2",
    )
    first_code, first_payload = await run_cli(*argv)
    assert first_code == 0
    assert first_payload["created"] is True
    assert first_payload["status"] == "queued"
    assert first_payload["job_type"] == "github_fetch"
    assert first_payload["priority"] == 5
    assert first_payload["max_attempts"] == 2
    assert first_payload["attempts"] == 0
    assert first_payload["payload"] == {
        "owner": "example-org",
        "repo": "quantum-notes",
    }

    second_code, second_payload = await run_cli(*argv)
    assert second_code == 0
    assert second_payload["created"] is False
    assert second_payload["id"] == first_payload["id"]

    invalid_json_code, invalid_json_payload = await run_cli(
        "enqueue",
        "github_fetch",
        "--payload",
        "not-json",
    )
    assert invalid_json_code == 1
    assert invalid_json_payload["error"]["code"] == "VALIDATION_ERROR"

    array_code, array_payload = await run_cli(
        "enqueue",
        "github_fetch",
        "--payload",
        "[]",
    )
    assert array_code == 1
    assert array_payload["error"]["code"] == "VALIDATION_ERROR"

    priority_code, priority_payload = await run_cli(
        "enqueue",
        "github_fetch",
        "--priority",
        "101",
    )
    assert priority_code == 1
    assert priority_payload["error"]["code"] == "VALIDATION_ERROR"

    async with session_factory() as session:
        jobs = (await session.execute(select(Job))).scalars().all()
        assert len(jobs) == 1
        assert str(jobs[0].id) == first_payload["id"]


async def test_cli_fetch_and_search_use_connectors_cache_and_error_envelopes(
    configured_cli: None,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    request_counts: Counter[tuple[str, str]] = Counter()

    async def handler(request: httpx.Request) -> httpx.Response:
        request_counts[(request.url.host, request.url.path)] += 1
        if request.url.host == "api.github.com":
            if request.url.path == "/search/repositories":
                return fixture_response("github_search.json")
            return fixture_response("github_repository.json")
        if request.url.host == "export.arxiv.org":
            return fixture_response("arxiv_feed.xml")
        if request.url.host == "huggingface.co":
            if request.url.path in {"/api/models", "/api/datasets"}:
                return fixture_response("huggingface_search.json")
            return fixture_response("huggingface_model.json")
        raise AssertionError(f"Unexpected request host: {request.url.host}")

    original_from_settings = ConnectorHttpClient.from_settings

    def fake_from_settings(
        cls: type[ConnectorHttpClient],
        settings,
        *,
        client: httpx.AsyncClient | None = None,
        sleep=None,
    ) -> ConnectorHttpClient:
        if client is None:
            client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        if sleep is None:
            return original_from_settings(settings, client=client)
        return original_from_settings(settings, client=client, sleep=sleep)

    monkeypatch.setattr(
        ConnectorHttpClient,
        "from_settings",
        classmethod(fake_from_settings),
    )

    async def run_cli(*argv: str) -> tuple[int, dict[str, object]]:
        exit_code = await asyncio.to_thread(main, list(argv))
        lines = capsys.readouterr().out.strip().splitlines()
        assert lines
        return exit_code, json.loads(lines[-1])

    fetch_code, fetch_payload = await run_cli(
        "fetch",
        "github",
        "example-org",
        "quantum-notes",
    )
    assert fetch_code == 0
    assert fetch_payload["source"] == "github"
    assert fetch_payload["count"] == 1
    assert fetch_payload["from_cache"] is False
    fetch_records = fetch_payload["records"]
    assert isinstance(fetch_records, list)
    assert fetch_records[0]["created"] is True
    assert fetch_records[0]["source_url"] == ("https://github.com/example-org/quantum-notes")

    cached_code, cached_payload = await run_cli(
        "fetch",
        "github",
        "example-org",
        "quantum-notes",
    )
    assert cached_code == 0
    assert cached_payload["from_cache"] is True
    assert cached_payload["retrieved_at"] == fetch_payload["retrieved_at"]
    cached_records = cached_payload["records"]
    assert isinstance(cached_records, list)
    assert cached_records[0]["created"] is False
    assert cached_records[0]["project_id"] == fetch_records[0]["project_id"]
    assert request_counts[("api.github.com", "/repos/example-org/quantum-notes")] == 1

    arxiv_code, arxiv_payload = await run_cli(
        "search",
        "arxiv",
        "transformers",
        "--limit",
        "1",
    )
    assert arxiv_code == 0
    assert arxiv_payload["source"] == "arxiv"
    assert arxiv_payload["count"] == 1
    arxiv_records = arxiv_payload["records"]
    assert isinstance(arxiv_records, list)
    assert arxiv_records[0]["external_id"] == "1706.03762"
    assert arxiv_records[0]["source_url"] == "http://arxiv.org/abs/1706.03762v7"

    hf_code, hf_payload = await run_cli(
        "fetch",
        "huggingface",
        "model",
        "example-lab/tiny-classifier",
    )
    assert hf_code == 0
    assert hf_payload["source"] == "huggingface"
    hf_records = hf_payload["records"]
    assert isinstance(hf_records, list)
    assert hf_records[0]["external_id"] == "model:example-lab/tiny-classifier"
    assert hf_records[0]["source_url"] == (
        "https://huggingface.co/models/example-lab/tiny-classifier"
    )

    hf_search_code, hf_search_payload = await run_cli(
        "search",
        "huggingface",
        "tiny",
        "--resource",
        "dataset",
        "--limit",
        "2",
    )
    assert hf_search_code == 0
    hf_search_records = hf_search_payload["records"]
    assert isinstance(hf_search_records, list)
    assert hf_search_records[0]["external_id"] == "dataset:example-lab/tiny-classifier"
    assert hf_search_records[0]["source_url"] == (
        "https://huggingface.co/datasets/example-lab/tiny-classifier"
    )

    bad_ref_code, bad_ref_payload = await run_cli(
        "fetch",
        "github",
        "../unsafe",
        "repo",
    )
    assert bad_ref_code == 1
    assert bad_ref_payload["error"]["code"] == "CONNECTOR_INVALID_INPUT"
    assert "github.com" not in json.dumps(bad_ref_payload)

    bad_limit_code, bad_limit_payload = await run_cli(
        "search",
        "github",
        "quantum",
        "--limit",
        "0",
    )
    assert bad_limit_code == 1
    assert bad_limit_payload["error"]["code"] == "CONNECTOR_INVALID_INPUT"

    async with session_factory() as session:
        project_count = (
            await session.execute(select(func.count()).select_from(Project))
        ).scalar_one()
        source_count = (
            await session.execute(select(func.count()).select_from(ProjectSource))
        ).scalar_one()
        cache_count = (
            await session.execute(select(func.count()).select_from(ConnectorCache))
        ).scalar_one()
        assert project_count == 4
        assert source_count == 4
        assert cache_count == 4
    assert request_counts[("api.github.com", "/search/repositories")] == 0
    assert request_counts[("api.github.com", "/repos/../unsafe/repo")] == 0
