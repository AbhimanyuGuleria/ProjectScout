"""PostgreSQL integration tests for connectors: cache, rate limits, provenance, dedup."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.connectors.base import ConnectorError
from app.models.enums import DifficultyLevel, SourceName
from app.models.operations import ConnectorCache, RateLimitCounter
from app.models.projects import Project, ProjectSource
from app.services import connectors as connector_service
from tests.conftest import build_test_settings
from tests.connector_fixtures import (
    fixture_json,
    fixture_response,
    fixture_text,
    mock_connector_http,
)

pytestmark = pytest.mark.integration


def _settings(database_url: str, **overrides: object):
    values: dict[str, object] = {
        "database_url": database_url,
        "cookie_secure": False,
    }
    values.update(overrides)
    return build_test_settings(**values)


async def test_github_fetch_caches_dedupes_and_preserves_provenance(
    session_factory: async_sessionmaker[AsyncSession],
    test_settings,
) -> None:
    repository = fixture_json("github_repository.json")
    requests = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal requests
        requests += 1
        assert request.url == "https://api.github.com/repos/example-org/quantum-notes"
        return httpx.Response(200, json=repository)

    first_time = datetime(2026, 3, 1, 10, 0, tzinfo=UTC)
    async with mock_connector_http(handler) as (http, sleeps):
        async with session_factory() as session:
            first = await connector_service.fetch_github_repository(
                session,
                test_settings,
                http,
                "example-org",
                "quantum-notes",
                now=first_time,
            )
            assert first.from_cache is False
            assert first.retrieved_at == first_time
            assert len(first.records) == 1
            assert first.records[0].created is True
            project_id = first.records[0].project_id
            source_id = first.records[0].project_source_id

            project = await session.get(Project, project_id)
            assert project is not None
            project.difficulty_level = DifficultyLevel.ADVANCED
            project.difficulty_confidence = 0.8
            project.enrichment_method = "heuristic_test"
            project.enriched_at = first_time
            await session.commit()

        second_time = first_time + timedelta(minutes=5)
        async with session_factory() as session:
            second = await connector_service.fetch_github_repository(
                session,
                test_settings,
                http,
                "example-org",
                "quantum-notes",
                now=second_time,
            )
            assert second.from_cache is True
            assert second.retrieved_at == first_time
            assert second.records[0].created is False
            assert second.records[0].project_id == project_id
            assert second.records[0].project_source_id == source_id
        assert requests == 1
        assert sleeps == []

        async with session_factory() as session:
            projects = (await session.execute(select(Project))).scalars().all()
            sources = (await session.execute(select(ProjectSource))).scalars().all()
            caches = (await session.execute(select(ConnectorCache))).scalars().all()
            assert len(projects) == 1
            assert len(sources) == 1
            assert len(caches) == 1
            project = projects[0]
            source = sources[0]
            cache = caches[0]
            assert project.id == project_id
            assert project.title == "example-org/quantum-notes"
            assert project.summary == "A reproducible toolkit for quantum circuit experiments."
            assert project.primary_language == "Python"
            assert project.license == "MIT"
            assert project.stars_count == 420
            assert project.forks_count == 35
            assert project.source_created_at == datetime(2024, 1, 15, 10, 0, tzinfo=UTC)
            assert project.source_updated_at == datetime(2026, 1, 20, 12, 30, tzinfo=UTC)
            assert project.difficulty_level is DifficultyLevel.ADVANCED
            assert project.difficulty_confidence == 0.8
            assert project.enrichment_method == "heuristic_test"
            assert project.enriched_at == first_time
            assert source.project_id == project_id
            assert source.source is SourceName.GITHUB
            assert source.external_id == "123456"
            assert source.source_url == "https://github.com/example-org/quantum-notes"
            assert source.attribution == {
                "provider": "GitHub REST API",
                "repository": "example-org/quantum-notes",
                "html_url": "https://github.com/example-org/quantum-notes",
                "owner_login": "example-org",
                "default_branch": "main",
                "archived": False,
                "topics": ["quantum", "education"],
            }
            assert source.raw_payload == repository
            assert source.retrieved_at == first_time
            assert source.source_created_at == project.source_created_at
            assert source.source_updated_at == project.source_updated_at
            assert cache.connector == "github"
            assert cache.resource == "repositories.get"
            assert cache.params == {"owner": "example-org", "repository": "quantum-notes"}
            assert cache.fetched_at == first_time
            assert cache.expires_at == first_time + timedelta(
                seconds=test_settings.connector_cache_ttl_seconds
            )

        repository = {
            **repository,
            "description": "Updated source description.",
            "stargazers_count": 500,
        }
        third_time = first_time + timedelta(seconds=test_settings.connector_cache_ttl_seconds + 1)
        async with session_factory() as session:
            third = await connector_service.fetch_github_repository(
                session,
                test_settings,
                http,
                "example-org",
                "quantum-notes",
                now=third_time,
            )
            assert third.from_cache is False
            assert third.retrieved_at == third_time
            assert third.records[0].created is False
            assert third.records[0].project_id == project_id
        assert requests == 2

        async with session_factory() as session:
            projects = (await session.execute(select(Project))).scalars().all()
            sources = (await session.execute(select(ProjectSource))).scalars().all()
            cache = (await session.execute(select(ConnectorCache))).scalar_one()
            assert len(projects) == 1
            assert len(sources) == 1
            project = projects[0]
            source = sources[0]
            assert project.summary == "Updated source description."
            assert project.stars_count == 500
            assert project.difficulty_level is DifficultyLevel.ADVANCED
            assert project.difficulty_confidence == 0.8
            assert source.retrieved_at == third_time
            assert source.raw_payload["description"] == "Updated source description."
            assert cache.fetched_at == third_time
            assert cache.expires_at == third_time + timedelta(
                seconds=test_settings.connector_cache_ttl_seconds
            )


async def test_connector_cache_disabled_and_rate_limit_window(
    session_factory: async_sessionmaker[AsyncSession],
    test_settings,
) -> None:
    settings = _settings(
        test_settings.database_url,
        connector_cache_enabled=False,
        github_rate_limit_requests=1,
        github_rate_limit_window_seconds=3600,
    )
    requests = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal requests
        requests += 1
        return fixture_response("github_repository.json")

    now = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)
    async with mock_connector_http(handler) as (http, sleeps):
        async with session_factory() as session:
            first = await connector_service.fetch_github_repository(
                session,
                settings,
                http,
                "example-org",
                "quantum-notes",
                now=now,
            )
            assert first.from_cache is False

        with pytest.raises(ConnectorError) as exc_info:
            async with session_factory() as session:
                await connector_service.fetch_github_repository(
                    session,
                    settings,
                    http,
                    "example-org",
                    "quantum-notes",
                    now=now + timedelta(seconds=1),
                )
        error = exc_info.value
        assert error.code == "CONNECTOR_RATE_LIMITED"
        assert error.retryable is True
        assert error.retry_after_seconds is not None
        assert 0 < error.retry_after_seconds <= 3600
        assert requests == 1
        assert sleeps == []

        async with session_factory() as session:
            cache_count = (
                await session.execute(select(func.count()).select_from(ConnectorCache))
            ).scalar_one()
            project_count = (
                await session.execute(select(func.count()).select_from(Project))
            ).scalar_one()
            counter = (await session.execute(select(RateLimitCounter))).scalar_one()
            assert cache_count == 0
            assert project_count == 1
            assert counter.bucket_key == "connector:github"
            assert counter.count == 2

        later = now + timedelta(seconds=3600)
        async with session_factory() as session:
            after_window = await connector_service.fetch_github_repository(
                session,
                settings,
                http,
                "example-org",
                "quantum-notes",
                now=later,
            )
            assert after_window.from_cache is False
            assert after_window.records[0].created is False
        assert requests == 2

        async with session_factory() as session:
            project_count = (
                await session.execute(select(func.count()).select_from(Project))
            ).scalar_one()
            counters = (await session.execute(select(RateLimitCounter))).scalars().all()
            assert project_count == 1
            assert len(counters) == 2


async def test_arxiv_fetch_search_version_dedup_and_empty_feed(
    session_factory: async_sessionmaker[AsyncSession],
    test_settings,
) -> None:
    requests: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        id_list = request.url.params.get("id_list")
        if id_list == "1706.03762v7":
            return fixture_response("arxiv_feed.xml")
        if id_list == "1706.03762":
            unversioned = fixture_text("arxiv_feed.xml").replace(
                "1706.03762v7",
                "1706.03762",
            )
            return httpx.Response(
                200,
                text=unversioned,
                headers={"content-type": "application/atom+xml"},
            )
        if request.url.params.get("search_query") == "all:no-such-topic":
            return fixture_response("arxiv_empty.xml")
        return fixture_response("arxiv_feed.xml")

    first_time = datetime(2026, 3, 2, 9, 0, tzinfo=UTC)
    async with mock_connector_http(handler) as (http, sleeps):
        async with session_factory() as session:
            first = await connector_service.fetch_arxiv_papers(
                session,
                test_settings,
                http,
                ["1706.03762v7"],
                now=first_time,
            )
            assert first.source is SourceName.ARXIV
            assert first.retrieved_at == first_time
            assert [record.created for record in first.records] == [True, True]
            first_ids = {record.external_id for record in first.records}
            assert first_ids == {"1706.03762", "2401.01234"}
            project_id = next(
                record.project_id for record in first.records if record.external_id == "1706.03762"
            )

        second_time = first_time + timedelta(seconds=10)
        async with session_factory() as session:
            second = await connector_service.fetch_arxiv_papers(
                session,
                test_settings,
                http,
                ["1706.03762"],
                now=second_time,
            )
            assert second.from_cache is False
            assert [record.created for record in second.records] == [False, False]
            assert {record.project_id for record in second.records} == {
                record.project_id for record in first.records
            }

        async with session_factory() as session:
            source = (
                await session.execute(
                    select(ProjectSource).where(
                        ProjectSource.source == SourceName.ARXIV,
                        ProjectSource.external_id == "1706.03762",
                    )
                )
            ).scalar_one()
            project = await session.get(Project, project_id)
            assert project is not None
            assert source.project_id == project_id
            assert source.source_url == "http://arxiv.org/abs/1706.03762"
            assert source.retrieved_at == second_time
            assert project.title == "Attention Is All You Need"
            assert project.summary is not None
            assert "\n" not in project.summary
            assert project.published_at == datetime(2017, 6, 12, 17, 57, 34, tzinfo=UTC)
            assert project.source_updated_at == datetime(2023, 8, 2, 0, 0, tzinfo=UTC)
            assert project.primary_language is None
            assert source.attribution["provider"] == "arXiv Atom API"
            assert source.attribution["authors"] == ["Ashish Vaswani", "Noam Shazeer"]
            assert source.attribution["pdf_url"] == "http://arxiv.org/pdf/1706.03762"
            assert source.raw_payload["arxiv_id"] == "1706.03762"

        search_time = first_time + timedelta(seconds=20)
        async with session_factory() as session:
            searched = await connector_service.search_arxiv_papers(
                session,
                test_settings,
                http,
                "transformers",
                limit=1,
                now=search_time,
            )
            assert len(searched.records) == 1
            assert searched.records[0].external_id == "1706.03762"
            assert searched.records[0].created is False
            assert searched.records[0].project_id == project_id

        empty_time = first_time + timedelta(seconds=30)
        async with session_factory() as session:
            empty = await connector_service.search_arxiv_papers(
                session,
                test_settings,
                http,
                "no-such-topic",
                limit=3,
                now=empty_time,
            )
            assert empty.records == ()
            assert empty.as_dict()["count"] == 0
            assert empty.from_cache is False
        assert sleeps == []

    async with session_factory() as session:
        projects = (await session.execute(select(Project))).scalars().all()
        sources = (await session.execute(select(ProjectSource))).scalars().all()
        caches = (await session.execute(select(ConnectorCache))).scalars().all()
        assert len(projects) == 2
        assert len(sources) == 2
        assert len(caches) == 4
        source = next(item for item in sources if item.external_id == "1706.03762")
        assert source.retrieved_at == search_time
        assert source.source_url == "http://arxiv.org/abs/1706.03762v7"

    assert len(requests) == 4
    assert requests[0].url.params["id_list"] == "1706.03762v7"
    assert requests[0].url.params["max_results"] == "1"
    assert requests[1].url.params["id_list"] == "1706.03762"
    assert requests[2].url.params["search_query"] == "all:transformers"
    assert requests[2].url.params["max_results"] == "1"


async def test_huggingface_fetch_search_secret_redaction_and_resource_dedup(
    session_factory: async_sessionmaker[AsyncSession],
    test_settings,
) -> None:
    secret = "hf_unit_test_secret_value"
    settings = _settings(test_settings.database_url, huggingface_token=secret)
    seen: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path.endswith("/tiny-classifier"):
            return fixture_response("huggingface_model.json")
        return fixture_response("huggingface_search.json")

    first_time = datetime(2026, 3, 3, 11, 0, tzinfo=UTC)
    async with mock_connector_http(handler) as (http, sleeps):
        async with session_factory() as session:
            model = await connector_service.fetch_huggingface_resource(
                session,
                settings,
                http,
                "model",
                "example-lab/tiny-classifier",
                now=first_time,
            )
            assert model.source is SourceName.HUGGINGFACE
            assert model.records[0].external_id == "model:example-lab/tiny-classifier"
            assert model.records[0].source_url == (
                "https://huggingface.co/models/example-lab/tiny-classifier"
            )
            assert model.records[0].created is True
            model_project_id = model.records[0].project_id

        search_time = first_time + timedelta(seconds=1)
        async with session_factory() as session:
            searched = await connector_service.search_huggingface_resources(
                session,
                settings,
                http,
                "model",
                "tiny   classifier",
                limit=5,
                now=search_time,
            )
            assert len(searched.records) == 1
            assert searched.records[0].created is False
            assert searched.records[0].project_id == model_project_id
            assert searched.from_cache is False

        dataset_time = first_time + timedelta(seconds=2)
        async with session_factory() as session:
            dataset = await connector_service.fetch_huggingface_resource(
                session,
                settings,
                http,
                "dataset",
                "example-lab/tiny-classifier",
                now=dataset_time,
            )
            assert dataset.records[0].external_id == "dataset:example-lab/tiny-classifier"
            assert dataset.records[0].source_url == (
                "https://huggingface.co/datasets/example-lab/tiny-classifier"
            )
            assert dataset.records[0].created is True
            assert dataset.records[0].project_id != model_project_id
        assert sleeps == []

    assert len(seen) == 3
    assert all(request.headers["authorization"] == f"Bearer {secret}" for request in seen)
    assert seen[0].url.path == "/api/models/example-lab/tiny-classifier"
    assert seen[1].url.path == "/api/models"
    assert seen[1].url.params["search"] == "tiny classifier"
    assert seen[1].url.params["limit"] == "5"
    assert seen[2].url.path == "/api/datasets/example-lab/tiny-classifier"

    async with session_factory() as session:
        projects = (await session.execute(select(Project))).scalars().all()
        sources = (await session.execute(select(ProjectSource))).scalars().all()
        caches = (await session.execute(select(ConnectorCache))).scalars().all()
        assert len(projects) == 2
        assert len(sources) == 2
        assert len(caches) == 3
        model_source = next(item for item in sources if item.external_id.startswith("model:"))
        dataset_source = next(item for item in sources if item.external_id.startswith("dataset:"))
        assert model_source.attribution["resource_type"] == "model"
        assert model_source.attribution["downloads"] == 12000
        assert model_source.attribution["likes"] == 84
        assert model_source.attribution["pipeline_tag"] == "text-classification"
        assert model_source.retrieved_at == search_time
        assert dataset_source.attribution["resource_type"] == "dataset"
        assert dataset_source.retrieved_at == dataset_time
        model_project = await session.get(Project, model_project_id)
        assert model_project is not None
        assert model_project.title == "example-lab/tiny-classifier"
        assert model_project.summary == ("A compact text classifier for classroom experiments.")
        assert model_project.license == "apache-2.0"
        assert model_project.published_at == datetime(2024, 3, 1, 9, 0, tzinfo=UTC)
        assert model_project.source_updated_at == datetime(2026, 2, 10, 8, 15, tzinfo=UTC)
        assert secret not in json.dumps(model_source.raw_payload)
        assert secret not in json.dumps(model_source.attribution)
        assert secret not in json.dumps([cache.params for cache in caches])
        assert secret not in json.dumps([cache.payload for cache in caches])
    assert secret not in json.dumps(model.as_dict())
    assert secret not in json.dumps(dataset.as_dict())


async def test_malformed_source_payloads_are_not_cached_or_ingested(
    session_factory: async_sessionmaker[AsyncSession],
    test_settings,
) -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.github.com":
            return httpx.Response(200, json={"id": 1})
        if request.url.host == "export.arxiv.org":
            return httpx.Response(
                200,
                text="<feed><entry>",
                headers={"content-type": "application/atom+xml"},
            )
        return httpx.Response(200, json={"id": "../invalid"})

    now = datetime(2026, 3, 4, 8, 0, tzinfo=UTC)
    async with mock_connector_http(handler) as (http, sleeps):
        with pytest.raises(ConnectorError) as github_exc:
            async with session_factory() as session:
                await connector_service.fetch_github_repository(
                    session,
                    test_settings,
                    http,
                    "example-org",
                    "quantum-notes",
                    now=now,
                )
        assert github_exc.value.code == "CONNECTOR_INVALID_PAYLOAD"

        with pytest.raises(ConnectorError) as arxiv_exc:
            async with session_factory() as session:
                await connector_service.fetch_arxiv_papers(
                    session,
                    test_settings,
                    http,
                    ["1706.03762"],
                    now=now,
                )
        assert arxiv_exc.value.code == "CONNECTOR_INVALID_XML"

        with pytest.raises(ConnectorError) as hf_exc:
            async with session_factory() as session:
                await connector_service.fetch_huggingface_resource(
                    session,
                    test_settings,
                    http,
                    "model",
                    "example-lab/tiny-classifier",
                    now=now,
                )
        assert hf_exc.value.code == "CONNECTOR_INVALID_PAYLOAD"
    assert sleeps == []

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
        assert project_count == 0
        assert source_count == 0
        assert cache_count == 0
        counters = (await session.execute(select(RateLimitCounter))).scalars().all()
        assert {counter.bucket_key: counter.count for counter in counters} == {
            "connector:github": 1,
            "connector:arxiv": 1,
            "connector:huggingface": 1,
        }


async def test_rate_limit_disabled_allows_calls_without_counters(
    session_factory: async_sessionmaker[AsyncSession],
    test_settings,
) -> None:
    settings = _settings(
        test_settings.database_url,
        connector_cache_enabled=False,
        connector_rate_limit_enabled=False,
    )
    requests = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal requests
        requests += 1
        return fixture_response("github_repository.json")

    async with mock_connector_http(handler) as (http, _sleeps):
        for _ in range(2):
            async with session_factory() as session:
                await connector_service.fetch_github_repository(
                    session,
                    settings,
                    http,
                    "example-org",
                    "quantum-notes",
                )
    assert requests == 2
    async with session_factory() as session:
        counter_count = (
            await session.execute(select(func.count()).select_from(RateLimitCounter))
        ).scalar_one()
        project_count = (
            await session.execute(select(func.count()).select_from(Project))
        ).scalar_one()
        assert counter_count == 0
        assert project_count == 1
