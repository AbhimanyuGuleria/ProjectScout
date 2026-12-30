"""PostgreSQL integration tests for projects, views, saved items, comparisons, and AI summaries."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.v1.endpoints.comparisons import get_ai_provider_dep
from app.models.enums import DifficultyLevel, DurationBucket, HardwareLevel, SourceName
from app.models.projects import Project, ProjectSource
from app.services.ai import AiGenerationOutput
from tests.integration.support import csrf_headers, register_and_login

pytestmark = pytest.mark.integration


class _StubAiProvider:
    name = "stub"
    model = "stub-model-v1"

    def __init__(self, raw_text: str) -> None:
        self._raw_text = raw_text

    async def generate_json(self, *, system_prompt: str, user_prompt: str) -> AiGenerationOutput:
        assert "<source_data>" in user_prompt
        return AiGenerationOutput(
            raw_text=self._raw_text,
            provider=self.name,
            model=self.model,
        )


async def _seed_project(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    title: str,
    stars: int | None = 50,
    language: str | None = "Python",
    difficulty: DifficultyLevel | None = DifficultyLevel.INTERMEDIATE,
) -> tuple[UUID, UUID]:
    now = datetime.now(UTC)
    external_id = f"repo-{uuid4().hex[:12]}"
    async with session_factory() as session:
        project = Project(
            title=title,
            summary=f"Summary for {title}",
            description=f"Detailed description for {title}",
            primary_language=language,
            license="MIT",
            stars_count=stars,
            forks_count=5,
            source_created_at=now,
            source_updated_at=now,
            published_at=now,
            difficulty_level=difficulty,
            difficulty_confidence=0.8 if difficulty else None,
            estimated_duration=DurationBucket.ONE_TO_3_MONTHS if difficulty else None,
            duration_confidence=0.7 if difficulty else None,
            hardware_level=HardwareLevel.BASIC if difficulty else None,
            hardware_confidence=0.6 if difficulty else None,
            enrichment_method="heuristic-v1" if difficulty else None,
            enriched_at=now if difficulty else None,
        )
        session.add(project)
        await session.flush()
        source = ProjectSource(
            project_id=project.id,
            source=SourceName.GITHUB,
            external_id=external_id,
            source_url=f"https://github.com/example/{external_id}",
            attribution={"owner": "example"},
            raw_payload={"fixture": True},
            source_created_at=now,
            source_updated_at=now,
            retrieved_at=now,
        )
        session.add(source)
        await session.commit()
        return project.id, source.id


async def test_project_detail_views_and_saved_projects(
    client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    p1_id, src1_id = await _seed_project(session_factory, title="Graph RAG Explorer")
    assert (await client.get(f"/api/v1/projects/{p1_id}")).status_code == 401

    await register_and_login(client, email="alice-p6@example.com")
    missing = await client.get(f"/api/v1/projects/{uuid4()}")
    assert missing.status_code == 404

    detail_res = await client.get(f"/api/v1/projects/{p1_id}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["project"]["title"] == "Graph RAG Explorer"
    assert detail["is_saved"] is False
    assert detail["view_count"] == 0
    assert str(src1_id) in detail["evidence_ids"]

    # Record a view (CSRF required)
    assert (await client.post(f"/api/v1/projects/{p1_id}/views")).status_code == 403
    view_res = await client.post(
        f"/api/v1/projects/{p1_id}/views",
        headers=csrf_headers(client),
    )
    assert view_res.status_code == 201

    # Save idempotently
    save_1 = await client.post(
        "/api/v1/saved-projects",
        json={"project_id": str(p1_id)},
        headers=csrf_headers(client),
    )
    save_2 = await client.post(
        "/api/v1/saved-projects",
        json={"project_id": str(p1_id)},
        headers=csrf_headers(client),
    )
    assert save_1.status_code == 201
    assert save_2.status_code == 201

    saved_list = await client.get("/api/v1/saved-projects")
    assert saved_list.status_code == 200
    assert saved_list.json()["total"] == 1
    assert saved_list.json()["items"][0]["project_id"] == str(p1_id)

    refreshed = (await client.get(f"/api/v1/projects/{p1_id}")).json()
    assert refreshed["is_saved"] is True
    assert refreshed["view_count"] == 1

    # Unsave idempotently
    del_1 = await client.delete(
        f"/api/v1/saved-projects/{p1_id}",
        headers=csrf_headers(client),
    )
    del_2 = await client.delete(
        f"/api/v1/saved-projects/{p1_id}",
        headers=csrf_headers(client),
    )
    assert del_1.status_code == 204
    assert del_2.status_code == 204
    assert (await client.get("/api/v1/saved-projects")).json()["total"] == 0


async def test_comparisons_matrix_ownership_and_ai_summary(
    app: FastAPI,
    client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    p1_id, src1_id = await _seed_project(
        session_factory, title="Neural Speech Lab", stars=240, difficulty=DifficultyLevel.ADVANCED
    )
    p2_id, src2_id = await _seed_project(
        session_factory, title="Tiny Weather ML", stars=85, difficulty=DifficultyLevel.BEGINNER
    )

    await register_and_login(client, email="comp-a@example.com")

    # Unknown project rejected with 422
    bad_res = await client.post(
        "/api/v1/comparisons",
        json={"project_ids": [str(p1_id), str(uuid4())]},
        headers=csrf_headers(client),
    )
    assert bad_res.status_code == 422

    # Create deterministic comparison
    create_res = await client.post(
        "/api/v1/comparisons",
        json={"project_ids": [str(p1_id), str(p2_id)], "title": "Capstone Shortlist"},
        headers=csrf_headers(client),
    )
    assert create_res.status_code == 201
    comp = create_res.json()
    comp_id = comp["id"]
    assert comp["title"] == "Capstone Shortlist"
    assert len(comp["projects"]) == 2
    assert comp["summary"]["status"] == "not_requested"
    categories = {row["category"] for row in comp["matrix"]}
    assert categories == {"source_fact", "derived_tag", "heuristic_estimate"}

    # Disabled AI provider returns 503 SERVICE/AI_DISABLED without failing matrix read
    disabled_res = await client.post(
        f"/api/v1/comparisons/{comp_id}/summary",
        headers=csrf_headers(client),
    )
    assert disabled_res.status_code == 503
    assert disabled_res.json()["error"]["code"] == "AI_DISABLED"

    # Valid grounded AI summary succeeds and persists
    valid_json = json.dumps(
        {
            "overview": (
                "Neural Speech Lab and Tiny Weather ML differ in estimated difficulty and stars."
            ),
            "project_highlights": [
                {
                    "project_id": str(p1_id),
                    "strengths": ["Higher recorded GitHub star count (240)."],
                    "tradeoffs": ["Estimated as advanced difficulty."],
                    "evidence_ids": [str(src1_id)],
                },
                {
                    "project_id": str(p2_id),
                    "strengths": ["Estimated as beginner-friendly."],
                    "tradeoffs": ["Lower recorded star count (85)."],
                    "evidence_ids": [str(src2_id)],
                },
            ],
            "key_tradeoffs": ["Balance scope and estimated difficulty against available time."],
            "evidence_gaps": ["Neither project has derived domain tags yet."],
            "evidence_ids": [str(src1_id), str(src2_id)],
        }
    )
    app.dependency_overrides[get_ai_provider_dep] = lambda: _StubAiProvider(valid_json)
    try:
        sum_res = await client.post(
            f"/api/v1/comparisons/{comp_id}/summary",
            headers=csrf_headers(client),
        )
    finally:
        app.dependency_overrides.pop(get_ai_provider_dep, None)
    assert sum_res.status_code == 200
    summary = sum_res.json()["summary"]
    assert summary["status"] == "completed"
    assert summary["provider"] == "stub"
    assert set(summary["evidence_refs"]) == {str(src1_id), str(src2_id)}

    # Invalid AI output (URL injection) returns 502 and stores no partial content
    bad_json = json.dumps(
        {
            "overview": "Visit https://evil.example for unverified details.",
            "project_highlights": [
                {
                    "project_id": str(p1_id),
                    "strengths": ["Good"],
                    "tradeoffs": [],
                    "evidence_ids": [str(src1_id)],
                }
            ],
            "key_tradeoffs": [],
            "evidence_gaps": [],
            "evidence_ids": [str(src1_id)],
        }
    )
    app.dependency_overrides[get_ai_provider_dep] = lambda: _StubAiProvider(bad_json)
    try:
        bad_sum_res = await client.post(
            f"/api/v1/comparisons/{comp_id}/summary",
            headers=csrf_headers(client),
        )
    finally:
        app.dependency_overrides.pop(get_ai_provider_dep, None)
    assert bad_sum_res.status_code == 502
    assert bad_sum_res.json()["error"]["code"] == "AI_INVALID_OUTPUT"

    after_fail = (await client.get(f"/api/v1/comparisons/{comp_id}")).json()
    assert after_fail["summary"]["status"] == "failed"
    assert after_fail["summary"]["content"] is None

    # List & ownership isolation
    list_a = (await client.get("/api/v1/comparisons")).json()
    assert list_a["total"] == 1

    await register_and_login(client, email="comp-b@example.com")
    assert (await client.get(f"/api/v1/comparisons/{comp_id}")).status_code == 404
    assert (await client.get("/api/v1/comparisons")).json()["total"] == 0
