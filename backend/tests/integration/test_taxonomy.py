"""Taxonomy endpoints and idempotent seeding tests."""

import asyncio
import json
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.cli import main
from app.core.config import get_settings
from app.db.seed import seed_taxonomy
from app.db.seed_data import BRANCHES, CATEGORIES, DOMAINS, SKILLS
from app.db.session import create_session_factory, get_engine
from tests.integration.support import (
    csrf_headers,
    fetch_taxonomy,
    find_branch,
    find_term,
    register_and_login,
)

pytestmark = pytest.mark.integration

EXPECTED_COUNTS = {
    "branches": len(BRANCHES),
    "specializations": sum(len(branch.specializations) for branch in BRANCHES),
    "domains": len(DOMAINS),
    "categories": len(CATEGORIES),
    "skills": len(SKILLS),
    "branch_domains": sum(len(branch.domain_slugs) for branch in BRANCHES),
    "specialization_domains": sum(
        len(spec.domain_slugs) for branch in BRANCHES for spec in branch.specializations
    ),
}


async def test_taxonomy_endpoint_returns_seeded_canonical_terms(client: AsyncClient) -> None:
    response = await client.get("/api/v1/taxonomies")

    assert response.status_code == 200
    payload = response.json()
    assert [branch["slug"] for branch in payload["branches"]] == [
        branch.slug for branch in BRANCHES
    ]
    assert [domain["slug"] for domain in payload["domains"]] == [domain.slug for domain in DOMAINS]
    assert [category["slug"] for category in payload["categories"]] == [
        category.slug for category in CATEGORIES
    ]
    assert [skill["slug"] for skill in payload["skills"]] == [skill.slug for skill in SKILLS]
    assert len(payload["branches"]) == EXPECTED_COUNTS["branches"]
    assert len(payload["domains"]) == EXPECTED_COUNTS["domains"]
    assert len(payload["categories"]) == EXPECTED_COUNTS["categories"]
    assert len(payload["skills"]) == EXPECTED_COUNTS["skills"]
    total_specializations = sum(len(branch["specializations"]) for branch in payload["branches"])
    assert total_specializations == EXPECTED_COUNTS["specializations"]

    computer_science = find_branch(payload, "computer-science")
    assert "artificial-intelligence-ml" in [
        spec["slug"] for spec in computer_science["specializations"]
    ]
    assert "machine-learning" in [domain["slug"] for domain in computer_science["domains"]]
    assert set(computer_science) == {
        "id",
        "slug",
        "name",
        "description",
        "specializations",
        "domains",
    }
    assert set(computer_science["specializations"][0]) == {
        "id",
        "slug",
        "name",
        "description",
    }
    assert set(computer_science["domains"][0]) == {"id", "slug", "name", "description"}
    assert payload["constraint_options"] == {
        "study_levels": ["undergraduate", "postgraduate", "other"],
        "difficulty_levels": ["beginner", "intermediate", "advanced"],
        "duration_buckets": ["up_to_1_month", "1_to_3_months", "3_plus_months"],
        "hardware_levels": ["none", "basic", "gpu", "specialized"],
        "skill_proficiencies": ["beginner", "intermediate", "advanced"],
    }


async def test_branches_endpoint_matches_taxonomy_and_is_public(client: AsyncClient) -> None:
    taxonomy_response = await client.get("/api/v1/taxonomies")
    branches_response = await client.get("/api/v1/branches")

    assert branches_response.status_code == 200
    branches = branches_response.json()
    assert isinstance(branches, list)
    assert branches == taxonomy_response.json()["branches"]
    for branch in branches:
        assert branch["specializations"], branch["slug"]
        assert branch["domains"], branch["slug"]
        spec_slugs = [spec["slug"] for spec in branch["specializations"]]
        assert len(spec_slugs) == len(set(spec_slugs))
        domain_slugs = [domain["slug"] for domain in branch["domains"]]
        assert len(domain_slugs) == len(set(domain_slugs))


async def test_seed_taxonomy_is_idempotent_and_preserves_references(
    client: AsyncClient,
    db_engine: AsyncEngine,
) -> None:
    await register_and_login(client)
    taxonomy = await fetch_taxonomy(client)
    computer_science = find_branch(taxonomy, "computer-science")
    ai_spec = find_term(computer_science["specializations"], "artificial-intelligence-ml")
    python = find_term(taxonomy["skills"], "python")
    ml_domain = find_term(taxonomy["domains"], "machine-learning")
    headers = csrf_headers(client)
    assert (
        await client.put(
            "/api/v1/me/profile",
            json={
                "academic_branch_id": computer_science["id"],
                "specialization_id": ai_spec["id"],
            },
            headers=headers,
        )
    ).status_code == 200
    assert (
        await client.put(
            "/api/v1/me/skills",
            json={"skills": [{"skill_id": python["id"], "proficiency": "advanced"}]},
            headers=headers,
        )
    ).status_code == 200
    assert (
        await client.put(
            "/api/v1/me/domains", json={"domain_ids": [ml_domain["id"]]}, headers=headers
        )
    ).status_code == 200

    session_factory = create_session_factory(db_engine)
    async with session_factory() as session:
        first = await seed_taxonomy(session)
    async with session_factory() as session:
        second = await seed_taxonomy(session)

    assert first.as_dict() == EXPECTED_COUNTS
    assert second.as_dict() == EXPECTED_COUNTS

    after = await fetch_taxonomy(client)
    assert [branch["id"] for branch in after["branches"]] == [
        branch["id"] for branch in taxonomy["branches"]
    ]
    assert [domain["id"] for domain in after["domains"]] == [
        domain["id"] for domain in taxonomy["domains"]
    ]
    assert [category["id"] for category in after["categories"]] == [
        category["id"] for category in taxonomy["categories"]
    ]
    assert [skill["id"] for skill in after["skills"]] == [
        skill["id"] for skill in taxonomy["skills"]
    ]

    def spec_ids(payload: dict[str, Any]) -> dict[tuple[str, str], str]:
        mapping: dict[tuple[str, str], str] = {}
        for branch in payload["branches"]:
            for spec in branch["specializations"]:
                mapping[(branch["slug"], spec["slug"])] = spec["id"]
        return mapping

    assert spec_ids(after) == spec_ids(taxonomy)

    overview = (await client.get("/api/v1/me/profile")).json()
    assert overview["profile"]["specialization_id"] == ai_spec["id"]
    assert [item["skill_id"] for item in overview["skills"]] == [python["id"]]
    assert [item["id"] for item in overview["domains"]] == [ml_domain["id"]]

    async with db_engine.connect() as connection:
        for table in (
            "academic_branches",
            "specializations",
            "domains",
            "categories",
            "skills",
            "branch_domains",
            "specialization_domains",
        ):
            count = (await connection.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one()
            expected_key = {
                "academic_branches": "branches",
                "specializations": "specializations",
                "branch_domains": "branch_domains",
                "specialization_domains": "specialization_domains",
            }.get(table, table)
            assert count == EXPECTED_COUNTS[expected_key], table


async def test_seed_taxonomy_restores_canonical_values_and_missing_mappings(
    db_engine: AsyncEngine,
) -> None:
    session_factory = create_session_factory(db_engine)
    async with session_factory() as session:
        python_id = (
            await session.execute(text("SELECT id FROM skills WHERE slug = 'python'"))
        ).scalar_one()
        branch_id = (
            await session.execute(
                text("SELECT id FROM academic_branches WHERE slug = 'computer-science'")
            )
        ).scalar_one()
        mappings_before = (
            await session.execute(
                text("SELECT count(*) FROM branch_domains WHERE branch_id = :branch_id"),
                {"branch_id": branch_id},
            )
        ).scalar_one()
        await session.execute(
            text("UPDATE skills SET name = 'Temporary Python Label' WHERE id = :skill_id"),
            {"skill_id": python_id},
        )
        deleted = await session.execute(
            text(
                "DELETE FROM branch_domains WHERE branch_id = :branch_id AND domain_id = "
                "(SELECT id FROM domains WHERE slug = 'quantum-computing')"
            ),
            {"branch_id": branch_id},
        )
        assert deleted.rowcount == 1
        await session.commit()

    try:
        async with session_factory() as session:
            summary = await seed_taxonomy(session)
    finally:
        # Always leave the canonical taxonomy in place for other tests.
        async with session_factory() as session:
            await seed_taxonomy(session)

    assert summary.as_dict() == EXPECTED_COUNTS
    async with session_factory() as session:
        restored_name = (
            await session.execute(
                text("SELECT name FROM skills WHERE id = :skill_id"), {"skill_id": python_id}
            )
        ).scalar_one()
        mappings_after = (
            await session.execute(
                text("SELECT count(*) FROM branch_domains WHERE branch_id = :branch_id"),
                {"branch_id": branch_id},
            )
        ).scalar_one()
        restored_mapping = (
            await session.execute(
                text(
                    "SELECT count(*) FROM branch_domains WHERE branch_id = :branch_id "
                    "AND domain_id = (SELECT id FROM domains WHERE slug = 'quantum-computing')"
                ),
                {"branch_id": branch_id},
            )
        ).scalar_one()
    assert restored_name == "Python"
    assert mappings_after == mappings_before
    assert restored_mapping == 1


async def test_cli_check_db_and_seed_taxonomy_emit_json(
    database_url: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    get_settings.cache_clear()
    monkeypatch.setenv("DATABASE_URL", database_url)
    get_settings.cache_clear()
    try:
        check_exit = await asyncio.to_thread(main, ["check-db"])
        seed_exit = await asyncio.to_thread(main, ["seed-taxonomy"])
    finally:
        get_engine.cache_clear()
        get_settings.cache_clear()

    lines = capsys.readouterr().out.strip().splitlines()
    assert check_exit == 0
    assert seed_exit == 0
    assert len(lines) >= 2
    check_payload = json.loads(lines[-2])
    seed_payload = json.loads(lines[-1])
    assert check_payload["database"] == "ok"
    assert check_payload["pgvector"] == "ok"
    assert check_payload["error"] is None
    assert seed_payload == EXPECTED_COUNTS
