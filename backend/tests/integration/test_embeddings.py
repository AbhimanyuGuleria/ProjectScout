"""PostgreSQL integration tests for embedding backfill, staleness, and upserts."""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.projects import Project, ProjectEmbedding
from app.services.embeddings import (
    EmbeddingError,
    HashingEmbeddingProvider,
    backfill_project_embeddings,
    embed_project,
)

pytestmark = pytest.mark.integration


async def _seed_project(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    title: str,
    summary: str | None = None,
) -> Project:
    async with session_factory() as session:
        project = Project(
            title=title,
            summary=summary,
            description="A test project description.",
            primary_language="Python",
        )
        session.add(project)
        await session.commit()
        await session.refresh(project)
        return project


async def test_backfill_creates_skips_stale_and_forced_embeddings(
    session_factory: async_sessionmaker[AsyncSession],
    test_settings,
) -> None:
    provider = HashingEmbeddingProvider()
    first = await _seed_project(session_factory, title="Vision project", summary="Vision summary")
    second = await _seed_project(session_factory, title="Bridge project", summary="Bridge summary")

    async with session_factory() as session:
        initial = await backfill_project_embeddings(session, test_settings, provider)
    assert initial.as_dict()["model"] == "projectscout/hashing-embedding-v1"
    assert initial.examined == 2
    assert initial.embedded == 2
    assert initial.skipped == 0
    assert set(initial.embedded_project_ids) == {first.id, second.id}

    async with session_factory() as session:
        rows = (await session.scalars(select(ProjectEmbedding))).all()
        assert len(rows) == 2
        assert all(row.model == provider.config_key for row in rows)
        assert all(row.dimensions == 384 for row in rows)
        assert all(len(row.embedding) == 384 for row in rows)
        assert all(len(row.content_hash) == 64 for row in rows)
        first_hash = next(row.content_hash for row in rows if row.project_id == first.id)

    async with session_factory() as session:
        second_run = await backfill_project_embeddings(session, test_settings, provider)
    assert second_run.examined == 2
    assert second_run.embedded == 0
    assert second_run.skipped == 2

    async with session_factory() as session:
        project = await session.get(Project, first.id)
        assert project is not None
        project.title = "Vision project updated"
        await session.commit()

    async with session_factory() as session:
        stale_run = await backfill_project_embeddings(session, test_settings, provider)
    assert stale_run.examined == 2
    assert stale_run.embedded == 1
    assert stale_run.skipped == 1
    assert stale_run.embedded_project_ids == (first.id,)

    async with session_factory() as session:
        updated_rows = (await session.scalars(select(ProjectEmbedding))).all()
        assert len(updated_rows) == 2
        updated_hash = next(row.content_hash for row in updated_rows if row.project_id == first.id)
        assert updated_hash != first_hash

    async with session_factory() as session:
        forced = await backfill_project_embeddings(
            session,
            test_settings,
            provider,
            project_ids=[first.id],
            force=True,
        )
    assert forced.examined == 1
    assert forced.embedded == 1
    assert forced.skipped == 0
    assert forced.embedded_project_ids == (first.id,)

    async with session_factory() as session:
        single = await embed_project(session, test_settings, provider, first.id)
    assert single.status == "skipped"

    async with session_factory() as session:
        forced_single = await embed_project(
            session,
            test_settings,
            provider,
            first.id,
            force=True,
        )
    assert forced_single.status == "embedded"


async def test_backfill_respects_limit_filters_empty_and_missing_ids(
    session_factory: async_sessionmaker[AsyncSession],
    test_settings,
) -> None:
    provider = HashingEmbeddingProvider()
    first = await _seed_project(session_factory, title="First project")
    second = await _seed_project(session_factory, title="Second project")

    async with session_factory() as session:
        limited = await backfill_project_embeddings(
            session,
            test_settings,
            provider,
            limit=1,
        )
    assert limited.embedded == 1
    assert len(limited.embedded_project_ids) == 1
    assert limited.embedded_project_ids[0] in {first.id, second.id}

    async with session_factory() as session:
        remaining = await backfill_project_embeddings(
            session,
            test_settings,
            provider,
            limit=10,
        )
    assert remaining.embedded == 1
    assert remaining.skipped == 1

    async with session_factory() as session:
        empty = await backfill_project_embeddings(
            session,
            test_settings,
            provider,
            project_ids=[],
        )
    assert empty.as_dict() == {
        "model": "projectscout/hashing-embedding-v1",
        "examined": 0,
        "embedded": 0,
        "skipped": 0,
        "embedded_project_ids": [],
    }

    async with session_factory() as session:
        with pytest.raises(ValueError, match="between 1 and 500"):
            await backfill_project_embeddings(session, test_settings, provider, limit=0)


async def test_backfill_reports_unknown_project_and_single_embed_missing(
    session_factory: async_sessionmaker[AsyncSession],
    test_settings,
) -> None:
    provider = HashingEmbeddingProvider()
    unknown = uuid4()

    async with session_factory() as session:
        with pytest.raises(EmbeddingError) as single_error:
            await embed_project(session, test_settings, provider, unknown)
    assert single_error.value.code == "PROJECT_NOT_FOUND"

    async with session_factory() as session:
        with pytest.raises(EmbeddingError) as list_error:
            await backfill_project_embeddings(
                session,
                test_settings,
                provider,
                project_ids=[unknown],
            )
    assert list_error.value.code == "PROJECT_NOT_FOUND"


async def test_content_hash_changes_after_project_edit(
    session_factory: async_sessionmaker[AsyncSession],
    test_settings,
) -> None:
    provider = HashingEmbeddingProvider()
    project = await _seed_project(session_factory, title="Editable project")
    async with session_factory() as session:
        initial = await embed_project(session, test_settings, provider, project.id)
    assert initial.status == "embedded"

    async with session_factory() as session:
        row = await session.scalar(
            select(ProjectEmbedding).where(ProjectEmbedding.project_id == project.id)
        )
        assert row is not None
        initial_hash = row.content_hash

    async with session_factory() as session:
        project_row = await session.get(Project, project.id)
        assert project_row is not None
        project_row.description = "A changed description."
        await session.commit()

    async with session_factory() as session:
        summary = await backfill_project_embeddings(
            session,
            test_settings,
            provider,
            project_ids=[project.id],
        )
    assert summary.embedded == 1
    async with session_factory() as session:
        row = await session.scalar(
            select(ProjectEmbedding).where(ProjectEmbedding.project_id == project.id)
        )
        assert row is not None
        assert row.content_hash != initial_hash
