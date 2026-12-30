"""PostgreSQL integration tests for Phase 7 gap analysis reports and roadmaps."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.enums import DifficultyLevel, DurationBucket, HardwareLevel, SourceName
from app.models.projects import Project, ProjectSource, ProjectTechnology
from app.models.taxonomy import Skill
from tests.integration.support import csrf_headers, register_and_login

pytestmark = pytest.mark.integration


async def _seed_tagged_project(
    session_factory: async_sessionmaker[AsyncSession],
) -> tuple[UUID, UUID, UUID, UUID]:
    now = datetime.now(UTC)
    async with session_factory() as session:
        skills = (await session.scalars(select(Skill).order_by(Skill.sort_order).limit(2))).all()
        assert len(skills) == 2
        project = Project(
            title="Academic Rag Benchmark",
            summary="Retrieval benchmark project.",
            description="Details.",
            primary_language="Python",
            license="MIT",
            stars_count=42,
            forks_count=6,
            source_created_at=now,
            source_updated_at=now,
            published_at=now,
            difficulty_level=DifficultyLevel.INTERMEDIATE,
            difficulty_confidence=0.8,
            estimated_duration=DurationBucket.ONE_TO_3_MONTHS,
            duration_confidence=0.75,
            hardware_level=HardwareLevel.BASIC,
            hardware_confidence=0.8,
            enrichment_method="heuristic-v1",
            enriched_at=now,
        )
        session.add(project)
        await session.flush()
        source = ProjectSource(
            project_id=project.id,
            source=SourceName.GITHUB,
            external_id=f"org/rag-{uuid4().hex[:8]}",
            source_url="https://github.com/org/academic-rag-benchmark",
            attribution={"owner": "org"},
            raw_payload={"fixture": True},
            source_created_at=now,
            source_updated_at=now,
            retrieved_at=now,
        )
        session.add(source)
        for skill in skills:
            session.add(
                ProjectTechnology(
                    project_id=project.id,
                    skill_id=skill.id,
                    derivation_method="rule",
                    confidence=0.9,
                )
            )
        await session.commit()
        return project.id, source.id, skills[0].id, skills[1].id


async def test_analysis_reports_and_roadmaps_lifecycle_and_ownership(
    client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    project_id, source_id, known_skill_id, missing_skill_id = await _seed_tagged_project(
        session_factory
    )
    assert (await client.get("/api/v1/analysis-reports")).status_code == 401
    assert (await client.get("/api/v1/roadmaps")).status_code == 401

    await register_and_login(client, email="planner-a@example.com")
    # Save one of the two project skills
    assert (
        await client.put(
            "/api/v1/me/skills",
            json={"skills": [{"skill_id": str(known_skill_id), "proficiency": "intermediate"}]},
            headers=csrf_headers(client),
        )
    ).status_code == 200

    # Create gap analysis report
    rep_res = await client.post(
        "/api/v1/analysis-reports",
        json={"project_id": str(project_id), "include_ai_narrative": True},
        headers=csrf_headers(client),
    )
    assert rep_res.status_code == 201
    report = rep_res.json()
    report_id = report["id"]
    assert report["status"] == "completed"
    assert report["content"]["matched_count"] == 1
    assert report["content"]["missing_count"] == 1
    assert report["content"]["ai_status"] == "unavailable"
    assert str(source_id) in report["evidence_refs"]

    # Create roadmap (missing_skill_id should be targeted as prerequisite)
    road_res = await client.post(
        "/api/v1/roadmaps",
        json={"project_id": str(project_id), "weekly_hours": 8},
        headers=csrf_headers(client),
    )
    assert road_res.status_code == 201
    roadmap = road_res.json()
    roadmap_id = roadmap["id"]
    assert roadmap["status"] == "completed"
    assert roadmap["content"]["weekly_hours"] == 8
    assert len(roadmap["content"]["missing_skills"]) == 1
    assert roadmap["content"]["milestones"][0]["phase"] == "prerequisites"
    assert str(missing_skill_id) != str(known_skill_id)

    # Lists and owner-scoped reads
    assert (await client.get("/api/v1/analysis-reports")).json()["total"] == 1
    assert (await client.get("/api/v1/roadmaps")).json()["total"] == 1
    assert (await client.get(f"/api/v1/analysis-reports/{report_id}")).status_code == 200
    assert (await client.get(f"/api/v1/roadmaps/{roadmap_id}")).status_code == 200

    # Another user cannot read them
    await register_and_login(client, email="planner-b@example.com")
    assert (await client.get(f"/api/v1/analysis-reports/{report_id}")).status_code == 404
    assert (await client.get(f"/api/v1/roadmaps/{roadmap_id}")).status_code == 404
    assert (await client.get("/api/v1/analysis-reports")).json()["total"] == 0
    assert (await client.get("/api/v1/roadmaps")).json()["total"] == 0
