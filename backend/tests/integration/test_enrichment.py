"""PostgreSQL integration tests for deterministic project enrichment and tagging."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.enums import SourceName
from app.models.projects import (
    Project,
    ProjectCategory,
    ProjectDomain,
    ProjectSource,
    ProjectTechnology,
)
from app.services.enrichment import ENRICHMENT_METHOD, enrich_projects

pytestmark = pytest.mark.integration


async def test_enrich_projects_populates_tags_and_preserves_source_facts(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    now = datetime.now(UTC)
    async with session_factory() as session:
        project = Project(
            title="lucidrains/vit-pytorch",
            summary="Implementation of Vision Transformer in PyTorch.",
            description="Minimal vision transformer library.",
            primary_language="Python",
            license="MIT",
            stars_count=20000,
            forks_count=3000,
        )
        session.add(project)
        await session.flush()
        session.add(
            ProjectSource(
                project_id=project.id,
                source=SourceName.GITHUB,
                external_id=f"gh-{uuid4().hex[:8]}",
                source_url="https://github.com/lucidrains/vit-pytorch",
                attribution={"topics": ["vision-transformer", "pytorch", "computer-vision"]},
                raw_payload={"fixture": True},
                retrieved_at=now,
            )
        )
        await session.commit()
        pid = project.id

    async with session_factory() as session:
        summary = await enrich_projects(session, project_ids=[pid])
        assert summary.examined == 1
        assert summary.enriched == 1
        assert summary.skipped == 0
        assert summary.tags_written >= 3

    async with session_factory() as session:
        # Second call skips already enriched project unless force=True
        skipped_summary = await enrich_projects(session, project_ids=[pid])
        assert skipped_summary.enriched == 0
        assert skipped_summary.skipped == 1

        refreshed = await session.get(Project, pid)
        assert refreshed is not None
        assert refreshed.title == "lucidrains/vit-pytorch"
        assert refreshed.stars_count == 20000
        assert refreshed.enrichment_method == ENRICHMENT_METHOD
        assert refreshed.difficulty_level is not None
        assert refreshed.hardware_level is not None

        tech_rows = (
            await session.scalars(
                select(ProjectTechnology).where(ProjectTechnology.project_id == pid)
            )
        ).all()
        dom_rows = (
            await session.scalars(select(ProjectDomain).where(ProjectDomain.project_id == pid))
        ).all()
        cat_rows = (
            await session.scalars(select(ProjectCategory).where(ProjectCategory.project_id == pid))
        ).all()
        assert len(tech_rows) >= 2
        assert len(dom_rows) >= 1
        assert len(cat_rows) >= 1
