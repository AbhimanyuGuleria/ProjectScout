"""PostgreSQL integration tests for hybrid search, ranking, persistence, and limits."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cli import main
from app.core.config import get_settings
from app.db.session import get_engine
from app.models.enums import (
    DifficultyLevel,
    DurationBucket,
    HardwareLevel,
    JobStatus,
    SourceName,
)
from app.models.operations import Job
from app.models.personalization import SearchQuery, SearchResult
from app.models.projects import (
    Project,
    ProjectCategory,
    ProjectDomain,
    ProjectEmbedding,
    ProjectSource,
    ProjectTechnology,
)
from app.models.taxonomy import AcademicBranch, Category, Domain, Skill
from app.services.embeddings import (
    HashingEmbeddingProvider,
    backfill_project_embeddings,
    clear_embedding_provider_cache,
)
from app.services.jobs import enqueue_job
from app.worker import run_worker_once
from tests.conftest import build_test_settings
from tests.connector_fixtures import mock_connector_http
from tests.integration.support import (
    csrf_headers,
    fetch_taxonomy,
    find_branch,
    find_term,
    register_and_login,
)

pytestmark = pytest.mark.integration


async def _taxonomy_ids(session_factory: async_sessionmaker[AsyncSession]) -> dict[str, UUID]:
    async with session_factory() as session:
        ids: dict[str, UUID] = {}
        for model, prefix in (
            (AcademicBranch, "branch"),
            (Domain, "domain"),
            (Category, "category"),
            (Skill, "skill"),
        ):
            rows = (await session.scalars(select(model))).all()
            for row in rows:
                ids[f"{prefix}:{row.slug}"] = row.id
        return ids


async def _seed_project(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    title: str,
    summary: str | None = None,
    description: str | None = None,
    primary_language: str | None = "Python",
    difficulty: DifficultyLevel | None = None,
    duration: DurationBucket | None = None,
    hardware: HardwareLevel | None = None,
    domain_slugs: Sequence[str] = (),
    technology_slugs: Sequence[str] = (),
    category_slugs: Sequence[str] = (),
    source: SourceName = SourceName.GITHUB,
    source_age_days: int = 1,
) -> UUID:
    now = datetime.now(UTC)
    source_timestamp = now - timedelta(days=source_age_days)
    external_id = f"project-{uuid4().hex}"
    async with session_factory() as session:
        project = Project(
            title=title,
            summary=summary,
            description=description,
            primary_language=primary_language,
            license="MIT",
            stars_count=12,
            forks_count=2,
            source_created_at=source_timestamp - timedelta(days=30),
            source_updated_at=source_timestamp,
            published_at=source_timestamp,
            difficulty_level=difficulty,
            difficulty_confidence=0.8 if difficulty is not None else None,
            estimated_duration=duration,
            duration_confidence=0.7 if duration is not None else None,
            hardware_level=hardware,
            hardware_confidence=0.6 if hardware is not None else None,
            enrichment_method="heuristic-v1" if difficulty is not None else None,
            enriched_at=now if difficulty is not None else None,
        )
        session.add(project)
        await session.flush()
        session.add(
            ProjectSource(
                project_id=project.id,
                source=source,
                external_id=external_id,
                source_url=f"https://example.test/{source.value}/{external_id}",
                attribution={"owner": "example"},
                raw_payload={"fixture": True},
                source_created_at=source_timestamp - timedelta(days=30),
                source_updated_at=source_timestamp,
                retrieved_at=source_timestamp,
            )
        )
        ids = await _taxonomy_ids_for_session(session)
        for slug in domain_slugs:
            session.add(
                ProjectDomain(
                    project_id=project.id,
                    domain_id=ids[f"domain:{slug}"],
                    derivation_method="heuristic",
                    confidence=0.8,
                )
            )
        for slug in technology_slugs:
            session.add(
                ProjectTechnology(
                    project_id=project.id,
                    skill_id=ids[f"skill:{slug}"],
                    derivation_method="heuristic",
                    confidence=0.8,
                )
            )
        for slug in category_slugs:
            session.add(
                ProjectCategory(
                    project_id=project.id,
                    category_id=ids[f"category:{slug}"],
                    derivation_method="heuristic",
                    confidence=0.8,
                )
            )
        await session.commit()
        return project.id


async def _taxonomy_ids_for_session(session: AsyncSession) -> dict[str, UUID]:
    ids: dict[str, UUID] = {}
    for model, prefix in (
        (Domain, "domain"),
        (Category, "category"),
        (Skill, "skill"),
    ):
        rows = (await session.scalars(select(model))).all()
        for row in rows:
            ids[f"{prefix}:{row.slug}"] = row.id
    return ids


async def _embed_all(
    session_factory: async_sessionmaker[AsyncSession],
    settings,
    *,
    project_ids: Sequence[UUID] | None = None,
) -> None:
    provider = HashingEmbeddingProvider()
    async with session_factory() as session:
        summary = await backfill_project_embeddings(
            session,
            settings,
            provider,
            project_ids=project_ids,
        )
    assert summary.embedded > 0 or summary.skipped > 0


async def test_hybrid_search_ranks_fts_matches_persists_and_reads_back(
    client,
    client_factory,
    session_factory: async_sessionmaker[AsyncSession],
    test_settings,
) -> None:
    await register_and_login(client)
    headers = csrf_headers(client)
    relevant_id = await _seed_project(
        session_factory,
        title="Machine Learning Vision Toolkit",
        summary="A toolkit for machine learning vision experiments.",
        description="Train and evaluate computer vision models.",
        difficulty=DifficultyLevel.INTERMEDIATE,
        duration=DurationBucket.ONE_TO_3_MONTHS,
        hardware=HardwareLevel.GPU,
        domain_slugs=("machine-learning", "computer-vision"),
        technology_slugs=("python", "pytorch"),
        category_slugs=("application",),
    )
    unrelated_id = await _seed_project(
        session_factory,
        title="Bridge Structural Monitoring",
        summary="Sensor monitoring for civil infrastructure.",
        domain_slugs=("civil-infrastructure",),
        technology_slugs=("python",),
        category_slugs=("research",),
    )
    await _embed_all(session_factory, test_settings)

    response = await client.post(
        "/api/v1/search",
        json={"query": "  machine learning vision  ", "limit": 5},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["query"] == "machine learning vision"
    assert payload["embedding_model"] == "projectscout/hashing-embedding-v1"
    assert payload["retrieval"] == {"mode": "hybrid", "degraded_reason": None}
    assert payload["filters"] == {
        "branch_id": None,
        "domain_ids": [],
        "technology_ids": [],
        "difficulty": None,
        "duration": None,
        "hardware": None,
        "category_id": None,
    }
    assert payload["created_at"]
    results = payload["results"]
    assert results
    assert results[0]["rank_position"] == 1
    assert results[0]["project"]["id"] == str(relevant_id)
    assert [item["rank_position"] for item in results] == list(range(1, len(results) + 1))
    assert unrelated_id is not None

    top = results[0]
    assert 0.0 <= top["final_score"] <= 1.0
    breakdown = top["score_contributions"]
    component_keys = [
        "semantic",
        "keyword",
        "branch",
        "domain",
        "technology",
        "difficulty",
        "duration",
        "hardware",
        "project_type",
        "source_quality",
    ]
    assert list(breakdown["components"]) == component_keys
    assert breakdown["components"]["semantic"]["status"] == "scored"
    assert breakdown["components"]["semantic"]["score"] > 0.0
    assert breakdown["components"]["keyword"]["score"] > 0.0
    assert breakdown["components"]["branch"]["status"] == "no_preference"
    assert breakdown["components"]["domain"]["status"] == "no_preference"
    assert breakdown["components"]["technology"]["status"] == "no_preference"
    assert breakdown["components"]["difficulty"]["status"] == "no_preference"
    assert breakdown["components"]["duration"]["status"] == "no_preference"
    assert breakdown["components"]["hardware"]["status"] == "no_preference"
    assert breakdown["components"]["project_type"]["status"] == "no_preference"
    assert breakdown["components"]["source_quality"]["status"] == "scored"
    assert breakdown["keyword"] == {
        "query_terms": ["machine", "learning", "vision"],
        "matched_terms": ["machine", "learning", "vision"],
    }
    assert breakdown["source_facts"]["source_count"] == 1
    assert breakdown["source_facts"]["sources"] == ["github"]
    assert breakdown["source_facts"]["age_days"] == 1
    assert sum(
        component["contribution"] for component in breakdown["components"].values()
    ) == pytest.approx(top["final_score"], abs=1e-5)
    assert breakdown["active_weight_total"] == pytest.approx(1.0)
    assert "Strongest matches:" in top["explanation"]
    assert "Keyword match covered 3 of 3 query terms" in top["explanation"]
    assert "Not scored because no preference was set:" in top["explanation"]

    project = top["project"]
    assert project["title"] == "Machine Learning Vision Toolkit"
    assert project["sources"] == [
        {
            "id": project["sources"][0]["id"],
            "source": "github",
            "external_id": project["sources"][0]["external_id"],
            "source_url": project["sources"][0]["source_url"],
            "source_updated_at": project["sources"][0]["source_updated_at"],
            "retrieved_at": project["sources"][0]["retrieved_at"],
            "attribution": {"owner": "example"},
        }
    ]
    assert [tag["slug"] for tag in project["technologies"]] == ["python", "pytorch"]
    assert [tag["slug"] for tag in project["domains"]] == [
        "machine-learning",
        "computer-vision",
    ]
    assert [tag["slug"] for tag in project["categories"]] == ["application"]
    assert project["enrichment"] == {
        "difficulty_level": "intermediate",
        "difficulty_confidence": 0.8,
        "estimated_duration": "1_to_3_months",
        "duration_confidence": 0.7,
        "hardware_level": "gpu",
        "hardware_confidence": 0.6,
        "enrichment_method": "heuristic-v1",
        "enriched_at": project["enrichment"]["enriched_at"],
    }

    query_id = UUID(payload["query_id"])
    async with session_factory() as session:
        stored_query = await session.get(SearchQuery, query_id)
        assert stored_query is not None
        assert stored_query.query_text == "machine learning vision"
        assert stored_query.filters["domain_ids"] == []
        assert stored_query.embedding_model == "projectscout/hashing-embedding-v1"
        stored_results = (
            await session.scalars(
                select(SearchResult)
                .where(SearchResult.search_query_id == query_id)
                .order_by(SearchResult.rank_position)
            )
        ).all()
        assert len(stored_results) == len(results)
        assert stored_results[0].project_id == relevant_id
        assert stored_results[0].score_contributions["components"] == (breakdown["components"])
        assert stored_results[0].explanation == top["explanation"]

    replay = await client.get(f"/api/v1/search/{query_id}")
    assert replay.status_code == 200
    assert replay.json() == payload

    async with session_factory() as session:
        embedding_count = (
            await session.execute(select(func.count()).select_from(ProjectEmbedding))
        ).scalar_one()
    assert embedding_count == 2

    other = await client_factory()
    await register_and_login(other, "other@example.com")
    hidden = await other.get(f"/api/v1/search/{query_id}")
    assert hidden.status_code == 404
    assert hidden.json()["error"]["code"] == "NOT_FOUND"


async def test_keyword_only_retrieval_degrades_without_embedding_runtime(
    client_factory,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import app.services.embeddings as embeddings_module

    def missing_module(name: str) -> object:
        raise ImportError(name)

    clear_embedding_provider_cache()
    monkeypatch.setattr(embeddings_module.importlib, "import_module", missing_module)
    try:
        client = await client_factory(embedding_provider="sentence_transformers")
        await register_and_login(client)
        headers = csrf_headers(client)
        matching_id = await _seed_project(
            session_factory,
            title="Machine Learning Vision Notes",
            summary="Keyword searchable vision project.",
            domain_slugs=("machine-learning",),
        )

        response = await client.post(
            "/api/v1/search",
            json={"query": "vision"},
            headers=headers,
        )
        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["embedding_model"] is None
        assert payload["retrieval"] == {
            "mode": "keyword_only",
            "degraded_reason": "EMBEDDING_UNAVAILABLE",
        }
        assert [item["project"]["id"] for item in payload["results"]] == [str(matching_id)]
        result = payload["results"][0]
        components = result["score_contributions"]["components"]
        assert components["semantic"]["status"] == "missing_evidence"
        assert components["semantic"]["score"] is None
        assert "semantic" in result["score_contributions"]["missing_evidence"]
        assert components["keyword"]["status"] == "scored"
        assert components["keyword"]["score"] == 1.0
        assert "Semantic similarity was unavailable for this result" in result["explanation"]

        replay = await client.get(f"/api/v1/search/{payload['query_id']}")
        assert replay.status_code == 200
        assert replay.json()["retrieval"] == payload["retrieval"]
        assert replay.json()["embedding_model"] is None
    finally:
        clear_embedding_provider_cache()


async def test_search_hard_filters_are_exact_and_validated(
    client,
    session_factory: async_sessionmaker[AsyncSession],
    test_settings,
) -> None:
    await register_and_login(client)
    headers = csrf_headers(client)
    taxonomy = await fetch_taxonomy(client)
    computer_science = find_branch(taxonomy, "computer-science")
    electronics = find_branch(taxonomy, "electronics-communication")
    domain_ids = await _taxonomy_ids(session_factory)

    research_id = await _seed_project(
        session_factory,
        title="Vision Robotics Research",
        difficulty=DifficultyLevel.ADVANCED,
        duration=DurationBucket.THREE_PLUS_MONTHS,
        hardware=HardwareLevel.GPU,
        domain_slugs=("machine-learning",),
        technology_slugs=("python",),
        category_slugs=("research",),
        source=SourceName.ARXIV,
    )
    product_id = await _seed_project(
        session_factory,
        title="Vision Web Product",
        difficulty=DifficultyLevel.BEGINNER,
        duration=DurationBucket.UP_TO_1_MONTH,
        hardware=HardwareLevel.NONE,
        domain_slugs=("embedded-iot",),
        technology_slugs=("javascript",),
        category_slugs=("application",),
        source=SourceName.GITHUB,
    )
    await _embed_all(session_factory, test_settings)

    async def run(filters: dict[str, object]) -> list[str]:
        search = await client.post(
            "/api/v1/search",
            json={"query": "vision", "filters": filters},
            headers=headers,
        )
        assert search.status_code == 200, search.text
        return [item["project"]["id"] for item in search.json()["results"]]

    assert await run({"branch_id": computer_science["id"]}) == [str(research_id)]
    assert await run({"branch_id": electronics["id"]}) == [str(product_id)]
    assert await run({"domain_ids": [str(domain_ids["domain:machine-learning"])]}) == [
        str(research_id)
    ]
    assert await run({"technology_ids": [str(domain_ids["skill:python"])]}) == [str(research_id)]
    assert await run({"category_id": str(domain_ids["category:application"])}) == [str(product_id)]
    assert await run({"difficulty": "beginner"}) == [str(product_id)]
    assert await run({"duration": "up_to_1_month"}) == [str(product_id)]
    assert await run({"hardware": "gpu"}) == [str(research_id)]
    assert await run({"domain_ids": [], "technology_ids": [], "difficulty": "advanced"}) == [
        str(research_id)
    ]

    unknown = str(uuid4())
    invalid = await client.post(
        "/api/v1/search",
        json={
            "query": "vision",
            "filters": {
                "branch_id": unknown,
                "category_id": unknown,
                "domain_ids": [unknown],
                "technology_ids": [unknown],
            },
        },
        headers=headers,
    )
    assert invalid.status_code == 422
    error = invalid.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    locations = [item["location"] for item in error["details"]]
    assert ["body", "filters", "branch_id"] in locations
    assert ["body", "filters", "category_id"] in locations
    assert ["body", "filters", "domain_ids"] in locations
    assert ["body", "filters", "technology_ids"] in locations


async def test_profile_preferences_affect_ranked_breakdown_and_order(
    client,
    session_factory: async_sessionmaker[AsyncSession],
    test_settings,
) -> None:
    await register_and_login(client)
    headers = csrf_headers(client)
    taxonomy = await fetch_taxonomy(client)
    computer_science = find_branch(taxonomy, "computer-science")
    ai_spec = find_term(computer_science["specializations"], "artificial-intelligence-ml")
    vision = find_term(taxonomy["domains"], "computer-vision")
    application = find_term(taxonomy["categories"], "application")
    pytorch = find_term(taxonomy["skills"], "pytorch")

    profile = await client.put(
        "/api/v1/me/profile",
        json={
            "academic_branch_id": computer_science["id"],
            "specialization_id": ai_spec["id"],
            "preferred_difficulty": "beginner",
            "available_duration": "up_to_1_month",
            "available_hardware": "none",
            "preferred_category_id": application["id"],
        },
        headers=headers,
    )
    assert profile.status_code == 200, profile.text
    domains = await client.put(
        "/api/v1/me/domains",
        json={"domain_ids": [vision["id"]]},
        headers=headers,
    )
    assert domains.status_code == 200
    skills = await client.put(
        "/api/v1/me/skills",
        json={"skills": [{"skill_id": pytorch["id"], "proficiency": "advanced"}]},
        headers=headers,
    )
    assert skills.status_code == 200

    strong_id = await _seed_project(
        session_factory,
        title="Vision Starter Lab",
        difficulty=DifficultyLevel.BEGINNER,
        duration=DurationBucket.UP_TO_1_MONTH,
        hardware=HardwareLevel.NONE,
        domain_slugs=("computer-vision",),
        technology_slugs=("pytorch",),
        category_slugs=("application",),
        source_age_days=0,
    )
    weak_id = await _seed_project(
        session_factory,
        title="Vision Advanced Lab",
        difficulty=DifficultyLevel.ADVANCED,
        duration=DurationBucket.THREE_PLUS_MONTHS,
        hardware=HardwareLevel.SPECIALIZED,
        domain_slugs=("computer-vision",),
        technology_slugs=("tensorflow",),
        category_slugs=("research",),
        source_age_days=900,
    )
    await _embed_all(session_factory, test_settings)

    response = await client.post(
        "/api/v1/search",
        json={"query": "vision"},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    results = response.json()["results"]
    assert [item["project"]["id"] for item in results] == [str(strong_id), str(weak_id)]
    assert results[0]["final_score"] > results[1]["final_score"]

    strong = results[0]["score_contributions"]["components"]
    weak = results[1]["score_contributions"]["components"]
    for key in (
        "branch",
        "domain",
        "technology",
        "difficulty",
        "duration",
        "hardware",
        "project_type",
    ):
        assert strong[key]["status"] == "scored"
        assert strong[key]["score"] == 1.0, key
    assert strong["source_quality"]["status"] == "scored"
    assert strong["source_quality"]["score"] == pytest.approx(0.975)
    assert weak["difficulty"]["score"] == 0.0
    assert weak["duration"]["score"] == 0.0
    assert weak["hardware"]["score"] == 0.0
    assert weak["technology"]["score"] == 0.0
    assert weak["project_type"]["score"] == 0.0
    assert weak["branch"]["score"] == 1.0
    assert weak["domain"]["score"] == 1.0
    assert weak["source_quality"]["score"] < strong["source_quality"]["score"]
    assert results[0]["score_contributions"]["source_facts"]["age_days"] == 0
    assert results[1]["score_contributions"]["source_facts"]["age_days"] >= 899
    assert "Lower fit:" in results[1]["explanation"]


async def test_search_auth_csrf_origin_validation_and_rate_limit(
    client_factory,
    db_engine,
) -> None:
    anonymous = await client_factory()
    unauthenticated = await anonymous.post(
        "/api/v1/search",
        json={"query": "vision"},
    )
    assert unauthenticated.status_code == 401
    assert unauthenticated.json()["error"]["code"] == "UNAUTHENTICATED"

    client = await client_factory(
        search_rate_limit_requests=2,
        search_rate_limit_window_seconds=60,
    )
    login_body = await register_and_login(client)
    user_id = login_body["user"]["id"]

    missing_csrf = await client.post("/api/v1/search", json={"query": "vision"})
    assert missing_csrf.status_code == 403
    assert missing_csrf.json()["error"]["code"] == "FORBIDDEN"

    headers = csrf_headers(client)
    bad_origin = await client.post(
        "/api/v1/search",
        json={"query": "vision"},
        headers={**headers, "Origin": "https://evil.example"},
    )
    assert bad_origin.status_code == 403
    assert bad_origin.json()["error"]["message"] == "Origin is not allowed."

    bad_query = await client.post(
        "/api/v1/search",
        json={"query": "a", "unexpected": True},
        headers=headers,
    )
    assert bad_query.status_code == 422
    assert bad_query.json()["error"]["code"] == "VALIDATION_ERROR"

    first = await client.post(
        "/api/v1/search",
        json={"query": "vision"},
        headers=headers,
    )
    second = await client.post(
        "/api/v1/search",
        json={"query": "vision"},
        headers=headers,
    )
    blocked = await client.post(
        "/api/v1/search",
        json={"query": "vision"},
        headers=headers,
    )
    assert first.status_code == 200
    assert second.status_code == 200
    assert blocked.status_code == 429
    assert blocked.headers["Retry-After"].isdigit()
    assert blocked.json()["error"]["code"] == "RATE_LIMITED"

    async with db_engine.connect() as connection:
        rows = (
            (
                await connection.execute(
                    text(
                        "SELECT bucket_key, count FROM rate_limit_counters "
                        "WHERE bucket_key LIKE 'search:user:%'"
                    )
                )
            )
            .mappings()
            .all()
        )
    assert len(rows) == 1
    assert rows[0]["count"] == 3
    assert user_id not in rows[0]["bucket_key"]


async def test_search_rejects_unauthenticated_reads_and_unknown_query(
    client,
) -> None:
    missing = await client.get(f"/api/v1/search/{uuid4()}")
    assert missing.status_code == 401
    await register_and_login(client)
    unknown = await client.get(f"/api/v1/search/{uuid4()}")
    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "NOT_FOUND"


async def test_worker_and_cli_embedding_jobs(
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    database_url: str,
) -> None:
    project_id = await _seed_project(
        session_factory,
        title="Worker Embed Project",
        summary="Embedded by a durable job.",
    )

    worker_settings = build_test_settings(
        database_url=database_url,
        cookie_secure=False,
        embedding_provider="hashing",
        worker_lease_seconds=120,
        worker_retry_backoff_seconds=30,
    )

    async def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("Embedding jobs must not call the network")

    async with mock_connector_http(handler) as (http, sleeps):
        async with session_factory() as session:
            project_job, _ = await enqueue_job(
                session,
                "embed_project",
                {"project_id": str(project_id)},
                idempotency_key="embed-one",
            )
            backfill_job, _ = await enqueue_job(
                session,
                "embedding_backfill",
                {"limit": 5},
                idempotency_key="embed-backfill",
            )
        assert await run_worker_once(
            session_factory,
            worker_settings,
            http,
            worker_id="embed-worker",
        )
        assert await run_worker_once(
            session_factory,
            worker_settings,
            http,
            worker_id="embed-worker",
        )
        assert sleeps == []

    async with session_factory() as session:
        project_job_row = await session.get(Job, project_job.id)
        backfill_job_row = await session.get(Job, backfill_job.id)
        assert project_job_row is not None and backfill_job_row is not None
        assert project_job_row.status is JobStatus.SUCCEEDED
        assert project_job_row.result == {
            "project_id": str(project_id),
            "model": "projectscout/hashing-embedding-v1",
            "status": "embedded",
        }
        assert backfill_job_row.status is JobStatus.SUCCEEDED
        assert backfill_job_row.result is not None
        assert backfill_job_row.result["skipped"] == 1
        assert backfill_job_row.result["embedded"] == 0

        invalid_job, _ = await enqueue_job(
            session,
            "embed_project",
            {"project_id": "not-a-uuid"},
            idempotency_key="embed-invalid",
        )
    async with mock_connector_http(handler) as (http, _):
        assert await run_worker_once(
            session_factory,
            worker_settings,
            http,
            worker_id="embed-worker",
        )
    async with session_factory() as session:
        invalid_row = await session.get(Job, invalid_job.id)
        assert invalid_row is not None
        assert invalid_row.status is JobStatus.FAILED
        assert invalid_row.error_code == "JOB_INVALID_PAYLOAD"

    get_settings.cache_clear()
    get_engine.cache_clear()
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("EMBEDDING_PROVIDER", "hashing")
    get_settings.cache_clear()
    try:
        code = await asyncio.to_thread(main, ["embed", "--limit", "5"])
        output = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
        assert code == 0
        assert output["model"] == "projectscout/hashing-embedding-v1"
        assert output["examined"] == 1
        assert output["embedded"] == 0
        assert output["skipped"] == 1

        forced_code = await asyncio.to_thread(
            main,
            ["embed", "--project", str(project_id), "--force"],
        )
        forced_output = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
        assert forced_code == 0
        assert forced_output["embedded"] == 1
        assert forced_output["embedded_project_ids"] == [str(project_id)]

        bad_uuid_code = await asyncio.to_thread(main, ["embed", "--project", "bad"])
        bad_uuid_output = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
        assert bad_uuid_code == 1
        assert bad_uuid_output["error"]["code"] == "VALIDATION_ERROR"

        missing_code = await asyncio.to_thread(
            main,
            ["embed", "--project", str(uuid4())],
        )
        missing_output = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
        assert missing_code == 1
        assert missing_output["error"]["code"] == "PROJECT_NOT_FOUND"
    finally:
        get_engine.cache_clear()
        get_settings.cache_clear()
