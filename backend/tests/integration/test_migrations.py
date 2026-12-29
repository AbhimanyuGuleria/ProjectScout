"""Migration round-trip and schema contract tests against an isolated database."""

import os
from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import asyncpg
import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

from tests.integration.support import run_alembic

pytestmark = pytest.mark.integration

APP_TABLES = {
    "academic_branches",
    "analysis_reports",
    "auth_sessions",
    "auth_tokens",
    "branch_domains",
    "categories",
    "comparison_projects",
    "connector_cache",
    "domains",
    "generated_roadmaps",
    "jobs",
    "project_categories",
    "project_comparisons",
    "project_domains",
    "project_embeddings",
    "project_sources",
    "project_technologies",
    "project_views",
    "projects",
    "rate_limit_counters",
    "saved_projects",
    "search_queries",
    "search_results",
    "skills",
    "specialization_domains",
    "specializations",
    "student_profiles",
    "user_domains",
    "user_skills",
    "users",
}


def _asyncpg_dsn(url: str) -> str:
    return make_url(url).set(drivername="postgresql").render_as_string(hide_password=False)


async def _table_names(url: str) -> set[str]:
    connection = await asyncpg.connect(_asyncpg_dsn(url))
    try:
        rows = await connection.fetch("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        return {row["tablename"] for row in rows}
    finally:
        await connection.close()


@pytest.fixture
async def temp_database_url() -> AsyncIterator[str]:
    base_url = os.getenv("TEST_DATABASE_URL")
    if not base_url:
        pytest.skip("TEST_DATABASE_URL is not set")

    parsed = make_url(base_url)
    admin_dsn = _asyncpg_dsn(parsed.set(database="postgres").render_as_string(hide_password=False))
    database_name = f"projectscout_mig_{uuid4().hex[:10]}"
    admin = await asyncpg.connect(admin_dsn)
    try:
        await admin.execute(f'CREATE DATABASE "{database_name}"')
        temp_url = parsed.set(database=database_name).render_as_string(hide_password=False)

        engine = create_async_engine(temp_url, poolclass=NullPool)
        try:
            async with engine.begin() as connection:
                await connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        finally:
            await engine.dispose()

        await run_alembic(temp_url, "upgrade", "head")
        yield temp_url
    finally:
        try:
            await admin.execute(f'DROP DATABASE IF EXISTS "{database_name}" WITH (FORCE)')
        finally:
            await admin.close()


async def test_migration_round_trip_matches_models(temp_database_url: str) -> None:
    url = temp_database_url

    assert await _table_names(url) - {"alembic_version"} == APP_TABLES

    connection = await asyncpg.connect(_asyncpg_dsn(url))
    try:
        revision = await connection.fetchval("SELECT version_num FROM alembic_version")
        assert revision == "0001_initial_schema"

        checks = {
            row["conname"]
            for row in await connection.fetch(
                "SELECT conname FROM pg_constraint "
                "WHERE contype = 'c' AND connamespace = 'public'::regnamespace"
            )
        }
        assert len(checks) == 35
        assert {
            "ck_users_email_lowercase",
            "ck_users_user_status",
            "ck_projects_difficulty_level",
            "ck_projects_stars_count_non_negative",
            "ck_project_sources_source_name",
            "ck_student_profiles_weekly_hours_range",
            "ck_search_results_final_score_range",
            "ck_rate_limit_counters_count_non_negative",
        } <= checks

        indexes = {
            row["indexname"]: row["indexdef"]
            for row in await connection.fetch(
                "SELECT indexname, indexdef FROM pg_indexes WHERE schemaname = 'public'"
            )
        }
        assert (
            "USING hnsw (embedding vector_cosine_ops)"
            in (indexes["ix_project_embeddings_embedding_hnsw"])
        )
        assert "USING gin (search_vector)" in indexes["ix_projects_search_vector"]
        assert "USING hash (source_url)" in indexes["ix_project_sources_source_url"]
        assert (
            "CREATE UNIQUE INDEX uq_project_sources_source_external_id"
            in (indexes["uq_project_sources_source_external_id"])
        )

        generated = await connection.fetchrow(
            "SELECT is_generated, generation_expression FROM information_schema.columns "
            "WHERE table_name = 'projects' AND column_name = 'search_vector'"
        )
        assert generated["is_generated"] == "ALWAYS"
        assert "to_tsvector" in generated["generation_expression"]

        vector_typmod = await connection.fetchval(
            "SELECT atttypmod FROM pg_attribute "
            "WHERE attrelid = 'project_embeddings'::regclass AND attname = 'embedding'"
        )
        assert vector_typmod == 384

        extension = await connection.fetchrow(
            "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
        )
        assert extension is not None
    finally:
        await connection.close()

    # The migration chain must match the ORM metadata exactly (no drift).
    await run_alembic(url, "check")

    await run_alembic(url, "downgrade", "base")
    assert await _table_names(url) == {"alembic_version"}

    connection = await asyncpg.connect(_asyncpg_dsn(url))
    try:
        remaining_extension = await connection.fetchrow(
            "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
        )
        assert remaining_extension is not None
    finally:
        await connection.close()

    await run_alembic(url, "upgrade", "head")
    assert await _table_names(url) - {"alembic_version"} == APP_TABLES


async def test_schema_enforces_constraints_and_supports_search(temp_database_url: str) -> None:
    engine: AsyncEngine = create_async_engine(temp_database_url, poolclass=NullPool)
    try:
        async with engine.begin() as connection:
            project_id = (
                await connection.execute(
                    text(
                        "INSERT INTO projects (title, summary, description) VALUES "
                        "('Federated learning for privacy', 'A collaborative training study', "
                        "'Uses PyTorch for on-device training') RETURNING id"
                    )
                )
            ).scalar_one()
            assert isinstance(project_id, UUID)

            matches = (
                await connection.execute(
                    text(
                        "SELECT search_vector @@ websearch_to_tsquery('english', "
                        "'federated learning') FROM projects WHERE id = :project_id"
                    ),
                    {"project_id": project_id},
                )
            ).scalar_one()
            assert matches is True

            await connection.execute(
                text(
                    "INSERT INTO project_sources (project_id, source, external_id, source_url) "
                    "VALUES (:project_id, 'github', 'owner/repo', "
                    "'https://github.com/owner/repo')"
                ),
                {"project_id": project_id},
            )
            user_id = (
                await connection.execute(
                    text(
                        "INSERT INTO users (email, password_hash) "
                        "VALUES ('student@example.com', 'argon2-hash') RETURNING id"
                    )
                )
            ).scalar_one()

        invalid_statements = [
            (
                "INSERT INTO users (email, password_hash) VALUES ('Mixed@Example.com', 'hash')",
                "lowercase email check",
            ),
            (
                "INSERT INTO users (email, password_hash, status) "
                "VALUES ('ok@example.com', 'hash', 'pending')",
                "user status enum",
            ),
            (
                "INSERT INTO projects (title, stars_count) VALUES ('Negative stars', -1)",
                "non-negative stars",
            ),
            (
                "INSERT INTO projects (title, difficulty_level) VALUES ('Bad level', 'expert')",
                "difficulty enum",
            ),
            (
                f"INSERT INTO student_profiles (user_id, weekly_hours) VALUES ('{user_id}', 100)",
                "weekly hours check",
            ),
            (
                "INSERT INTO project_sources (project_id, source, external_id, source_url) "
                f"VALUES ('{project_id}', 'gitlab', 'x', 'https://gitlab.com/x')",
                "source enum",
            ),
            (
                "INSERT INTO project_sources (project_id, source, external_id, source_url) "
                f"VALUES ('{project_id}', 'arxiv', 'x', 'ftp://example.com/x')",
                "source URL scheme",
            ),
            (
                "INSERT INTO project_sources (project_id, source, external_id, source_url) "
                f"VALUES ('{project_id}', 'github', 'owner/repo', "
                "'https://github.com/owner/repo')",
                "duplicate source identity",
            ),
        ]
        for statement, _label in invalid_statements:
            with pytest.raises(IntegrityError):
                async with engine.begin() as connection:
                    await connection.execute(text(statement))

        # Full-text search vector updates automatically and embeddings are queryable.
        async with engine.begin() as connection:
            await connection.execute(
                text("UPDATE projects SET title = 'Quantum error correction' WHERE id = :id"),
                {"id": project_id},
            )
            matches = (
                await connection.execute(
                    text(
                        "SELECT search_vector @@ websearch_to_tsquery('english', "
                        "'quantum correction') FROM projects WHERE id = :project_id"
                    ),
                    {"project_id": project_id},
                )
            ).scalar_one()
            assert matches is True

            second_project_id = (
                await connection.execute(
                    text("INSERT INTO projects (title) VALUES ('Second project') RETURNING id")
                )
            ).scalar_one()
            await connection.execute(
                text(
                    "INSERT INTO project_embeddings "
                    "(project_id, model, embedding, content_hash) VALUES "
                    "(:first_id, 'BAAI/bge-small-en-v1.5', CAST(:first_vec AS vector), 'hash-1'), "
                    "(:second_id, 'BAAI/bge-small-en-v1.5', CAST(:second_vec AS vector), 'hash-2')"
                ),
                {
                    "first_id": project_id,
                    "second_id": second_project_id,
                    "first_vec": "[" + ",".join(["1", *(["0"] * 383)]) + "]",
                    "second_vec": "[" + ",".join(["0", "1", *(["0"] * 382)]) + "]",
                },
            )
            await connection.execute(text("SET LOCAL enable_seqscan = off"))
            nearest = (
                await connection.execute(
                    text(
                        "SELECT project_id FROM project_embeddings "
                        "ORDER BY embedding <=> CAST(:query AS vector) LIMIT 1"
                    ),
                    {"query": "[" + ",".join(["0.9", "0.1", *(["0"] * 382)]) + "]"},
                )
            ).scalar_one()
            assert nearest == project_id
    finally:
        await engine.dispose()
