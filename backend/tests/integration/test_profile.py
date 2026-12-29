"""Student profile, skill, and domain-interest endpoint tests."""

from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.integration.support import (
    csrf_headers,
    fetch_taxonomy,
    find_branch,
    find_term,
    register_and_login,
)

pytestmark = pytest.mark.integration


async def test_profile_defaults_and_full_update(
    client: AsyncClient,
    db_engine: AsyncEngine,
) -> None:
    login_body = await register_and_login(client)
    headers = csrf_headers(client)

    empty = await client.get("/api/v1/me/profile")
    assert empty.status_code == 200
    assert empty.json() == {"profile": None, "skills": [], "domains": []}

    taxonomy = await fetch_taxonomy(client)
    computer_science = find_branch(taxonomy, "computer-science")
    ai_spec = find_term(computer_science["specializations"], "artificial-intelligence-ml")
    category = find_term(taxonomy["categories"], "application")

    created = await client.put(
        "/api/v1/me/profile",
        json={
            "academic_branch_id": computer_science["id"],
            "specialization_id": ai_spec["id"],
            "study_level": "postgraduate",
            "learning_goals": "  Build a retrieval-augmented study assistant.  ",
            "preferred_difficulty": "advanced",
            "available_duration": "1_to_3_months",
            "available_hardware": "gpu",
            "preferred_category_id": category["id"],
            "weekly_hours": 14,
        },
        headers=headers,
    )

    assert created.status_code == 200
    profile = created.json()["profile"]
    assert profile["user_id"] == login_body["user"]["id"]
    assert profile["academic_branch_id"] == computer_science["id"]
    assert profile["specialization_id"] == ai_spec["id"]
    assert profile["study_level"] == "postgraduate"
    assert profile["learning_goals"] == "Build a retrieval-augmented study assistant."
    assert profile["preferred_difficulty"] == "advanced"
    assert profile["available_duration"] == "1_to_3_months"
    assert profile["available_hardware"] == "gpu"
    assert profile["preferred_category_id"] == category["id"]
    assert profile["weekly_hours"] == 14
    assert profile["created_at"]
    assert profile["updated_at"]
    assert created.json()["skills"] == []
    assert created.json()["domains"] == []

    # Omitted fields are preserved by a partial update.
    partial = await client.put("/api/v1/me/profile", json={"weekly_hours": 8}, headers=headers)
    assert partial.status_code == 200
    partial_profile = partial.json()["profile"]
    assert partial_profile["weekly_hours"] == 8
    assert partial_profile["learning_goals"] == "Build a retrieval-augmented study assistant."
    assert partial_profile["specialization_id"] == ai_spec["id"]

    # Explicit null clears only the named fields.
    cleared = await client.put(
        "/api/v1/me/profile",
        json={"learning_goals": None, "preferred_difficulty": None},
        headers=headers,
    )
    assert cleared.status_code == 200
    cleared_profile = cleared.json()["profile"]
    assert cleared_profile["learning_goals"] is None
    assert cleared_profile["preferred_difficulty"] is None
    assert cleared_profile["weekly_hours"] == 8
    assert cleared_profile["available_hardware"] == "gpu"

    async with db_engine.connect() as connection:
        row_count = (
            await connection.execute(text("SELECT count(*) FROM student_profiles"))
        ).scalar_one()
    assert row_count == 1


async def test_changing_branch_autoclears_incompatible_specialization(
    client: AsyncClient,
) -> None:
    await register_and_login(client)
    taxonomy = await fetch_taxonomy(client)
    computer_science = find_branch(taxonomy, "computer-science")
    ai_spec = find_term(computer_science["specializations"], "artificial-intelligence-ml")
    electronics = find_branch(taxonomy, "electronics-communication")
    embedded_spec = find_term(electronics["specializations"], "embedded-systems-iot")
    headers = csrf_headers(client)

    first = await client.put(
        "/api/v1/me/profile",
        json={
            "academic_branch_id": computer_science["id"],
            "specialization_id": ai_spec["id"],
        },
        headers=headers,
    )
    assert first.status_code == 200
    assert first.json()["profile"]["specialization_id"] == ai_spec["id"]

    moved = await client.put(
        "/api/v1/me/profile",
        json={"academic_branch_id": electronics["id"]},
        headers=headers,
    )
    assert moved.status_code == 200
    assert moved.json()["profile"]["academic_branch_id"] == electronics["id"]
    assert moved.json()["profile"]["specialization_id"] is None

    chosen = await client.put(
        "/api/v1/me/profile",
        json={"specialization_id": embedded_spec["id"]},
        headers=headers,
    )
    assert chosen.status_code == 200
    assert chosen.json()["profile"]["specialization_id"] == embedded_spec["id"]

    # Re-selecting the same branch keeps a matching specialization.
    same_branch = await client.put(
        "/api/v1/me/profile",
        json={"academic_branch_id": electronics["id"]},
        headers=headers,
    )
    assert same_branch.status_code == 200
    assert same_branch.json()["profile"]["specialization_id"] == embedded_spec["id"]

    # Clearing the branch also clears its specialization.
    no_branch = await client.put(
        "/api/v1/me/profile", json={"academic_branch_id": None}, headers=headers
    )
    assert no_branch.status_code == 200
    assert no_branch.json()["profile"]["academic_branch_id"] is None
    assert no_branch.json()["profile"]["specialization_id"] is None


async def test_profile_rejects_inconsistent_or_unknown_references(
    client: AsyncClient,
    db_engine: AsyncEngine,
) -> None:
    await register_and_login(client)
    taxonomy = await fetch_taxonomy(client)
    computer_science = find_branch(taxonomy, "computer-science")
    electronics = find_branch(taxonomy, "electronics-communication")
    ai_spec = find_term(computer_science["specializations"], "artificial-intelligence-ml")
    unknown_id = str(uuid4())
    headers = csrf_headers(client)

    mismatched = await client.put(
        "/api/v1/me/profile",
        json={
            "academic_branch_id": electronics["id"],
            "specialization_id": ai_spec["id"],
        },
        headers=headers,
    )
    assert mismatched.status_code == 422
    error = mismatched.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"][0]["location"] == ["body", "specialization_id"]
    assert error["details"][0]["message"] == (
        "Specialization does not belong to the selected academic branch."
    )

    no_branch = await client.put(
        "/api/v1/me/profile",
        json={"specialization_id": ai_spec["id"]},
        headers=headers,
    )
    assert no_branch.status_code == 422
    assert no_branch.json()["error"]["details"][0]["location"] == [
        "body",
        "specialization_id",
    ]
    assert no_branch.json()["error"]["details"][0]["message"] == (
        "Select an academic branch before selecting a specialization."
    )

    unknown_branch = await client.put(
        "/api/v1/me/profile",
        json={"academic_branch_id": unknown_id},
        headers=headers,
    )
    assert unknown_branch.status_code == 422
    assert unknown_branch.json()["error"]["details"][0]["message"] == ("Unknown academic branch.")

    unknown_spec = await client.put(
        "/api/v1/me/profile",
        json={"academic_branch_id": computer_science["id"], "specialization_id": unknown_id},
        headers=headers,
    )
    assert unknown_spec.status_code == 422
    assert unknown_spec.json()["error"]["details"][0]["message"] == "Unknown specialization."

    unknown_category = await client.put(
        "/api/v1/me/profile",
        json={"preferred_category_id": unknown_id},
        headers=headers,
    )
    assert unknown_category.status_code == 422
    assert unknown_category.json()["error"]["details"][0]["message"] == (
        "Unknown project category."
    )

    # None of the rejected updates created a profile row.
    async with db_engine.connect() as connection:
        row_count = (
            await connection.execute(text("SELECT count(*) FROM student_profiles"))
        ).scalar_one()
    assert row_count == 0

    created = await client.put(
        "/api/v1/me/profile",
        json={
            "academic_branch_id": computer_science["id"],
            "specialization_id": ai_spec["id"],
            "learning_goals": "  Keep me  ",
            "weekly_hours": 5,
        },
        headers=headers,
    )
    assert created.status_code == 200
    assert created.json()["profile"]["learning_goals"] == "Keep me"

    # A rejected compound update rolls back every field in the request.
    rejected_update = await client.put(
        "/api/v1/me/profile",
        json={"weekly_hours": 40, "learning_goals": "Overwrite", "academic_branch_id": unknown_id},
        headers=headers,
    )
    assert rejected_update.status_code == 422

    # An explicit specialization is never silently cleared when the branch is cleared.
    explicit_null_branch = await client.put(
        "/api/v1/me/profile",
        json={"academic_branch_id": None, "specialization_id": ai_spec["id"]},
        headers=headers,
    )
    assert explicit_null_branch.status_code == 422
    assert explicit_null_branch.json()["error"]["details"][0]["message"] == (
        "Select an academic branch before selecting a specialization."
    )

    invalid_enum = await client.put(
        "/api/v1/me/profile", json={"study_level": "phd"}, headers=headers
    )
    assert invalid_enum.status_code == 422
    assert invalid_enum.json()["error"]["code"] == "VALIDATION_ERROR"
    assert invalid_enum.json()["error"]["details"][0]["location"] == ["body", "study_level"]

    invalid_hours = await client.put(
        "/api/v1/me/profile", json={"weekly_hours": 0}, headers=headers
    )
    assert invalid_hours.status_code == 422

    current = await client.get("/api/v1/me/profile")
    profile = current.json()["profile"]
    assert profile["weekly_hours"] == 5
    assert profile["learning_goals"] == "Keep me"
    assert profile["academic_branch_id"] == computer_science["id"]
    assert profile["specialization_id"] == ai_spec["id"]


async def test_replace_skills_validates_and_preserves_user_isolation(
    client_factory,
) -> None:
    taxonomy_client: AsyncClient = await client_factory()
    taxonomy = await fetch_taxonomy(taxonomy_client)
    python = find_term(taxonomy["skills"], "python")
    react = find_term(taxonomy["skills"], "react")
    docker = find_term(taxonomy["skills"], "docker")
    unknown_id = str(uuid4())

    alice: AsyncClient = await client_factory()
    await register_and_login(alice, "alice@example.com")
    alice_headers = csrf_headers(alice)

    first = await alice.put(
        "/api/v1/me/skills",
        json={
            "skills": [
                {"skill_id": python["id"], "proficiency": "advanced"},
                {"skill_id": react["id"]},
            ]
        },
        headers=alice_headers,
    )
    assert first.status_code == 200
    skills = first.json()["skills"]
    assert [item["skill"]["slug"] for item in skills] == ["python", "react"]
    assert [item["proficiency"] for item in skills] == ["advanced", "intermediate"]
    assert skills[0]["skill_id"] == python["id"]
    assert skills[0]["skill"] == python

    replaced = await alice.put(
        "/api/v1/me/skills",
        json={"skills": [{"skill_id": docker["id"], "proficiency": "beginner"}]},
        headers=alice_headers,
    )
    assert replaced.status_code == 200
    assert [item["skill"]["slug"] for item in replaced.json()["skills"]] == ["docker"]

    unknown = await alice.put(
        "/api/v1/me/skills",
        json={"skills": [{"skill_id": unknown_id, "proficiency": "beginner"}]},
        headers=alice_headers,
    )
    assert unknown.status_code == 422
    assert unknown.json()["error"]["code"] == "VALIDATION_ERROR"
    assert unknown.json()["error"]["details"][0]["location"] == ["body", "skills"]
    assert unknown.json()["error"]["details"][0]["message"] == (
        "One or more selected skills do not exist."
    )

    after_failure = await alice.get("/api/v1/me/profile")
    assert [item["skill"]["slug"] for item in after_failure.json()["skills"]] == ["docker"]

    duplicate = await alice.put(
        "/api/v1/me/skills",
        json={
            "skills": [
                {"skill_id": python["id"], "proficiency": "beginner"},
                {"skill_id": python["id"], "proficiency": "advanced"},
            ]
        },
        headers=alice_headers,
    )
    assert duplicate.status_code == 422
    assert duplicate.json()["error"]["code"] == "VALIDATION_ERROR"

    bob: AsyncClient = await client_factory()
    await register_and_login(bob, "bob@example.com")
    bob_headers = csrf_headers(bob)
    bob_skills = await bob.put(
        "/api/v1/me/skills",
        json={"skills": [{"skill_id": python["id"], "proficiency": "beginner"}]},
        headers=bob_headers,
    )
    assert bob_skills.status_code == 200

    alice_overview = await alice.get("/api/v1/me/profile")
    assert [item["skill"]["slug"] for item in alice_overview.json()["skills"]] == ["docker"]
    bob_overview = await bob.get("/api/v1/me/profile")
    assert [item["skill"]["slug"] for item in bob_overview.json()["skills"]] == ["python"]

    cleared = await alice.put("/api/v1/me/skills", json={"skills": []}, headers=alice_headers)
    assert cleared.status_code == 200
    assert cleared.json() == {"skills": []}


async def test_replace_domains_sorts_and_validates(client_factory) -> None:
    client: AsyncClient = await client_factory()
    await register_and_login(client)
    taxonomy = await fetch_taxonomy(client)
    machine_learning = find_term(taxonomy["domains"], "machine-learning")
    cybersecurity = find_term(taxonomy["domains"], "cybersecurity")
    ai = find_term(taxonomy["domains"], "artificial-intelligence")
    headers = csrf_headers(client)

    saved = await client.put(
        "/api/v1/me/domains",
        json={"domain_ids": [cybersecurity["id"], machine_learning["id"]]},
        headers=headers,
    )
    assert saved.status_code == 200
    assert [item["slug"] for item in saved.json()["domains"]] == [
        "machine-learning",
        "cybersecurity",
    ]
    assert saved.json()["domains"][0]["id"] == machine_learning["id"]
    assert saved.json()["domains"][0]["name"] == machine_learning["name"]

    replaced = await client.put(
        "/api/v1/me/domains", json={"domain_ids": [ai["id"]]}, headers=headers
    )
    assert replaced.status_code == 200
    assert [item["slug"] for item in replaced.json()["domains"]] == ["artificial-intelligence"]

    unknown = await client.put(
        "/api/v1/me/domains", json={"domain_ids": [str(uuid4())]}, headers=headers
    )
    assert unknown.status_code == 422
    assert unknown.json()["error"]["code"] == "VALIDATION_ERROR"
    assert unknown.json()["error"]["details"][0]["location"] == ["body", "domain_ids"]
    assert unknown.json()["error"]["details"][0]["message"] == (
        "One or more selected domains do not exist."
    )

    after_failure = await client.get("/api/v1/me/profile")
    assert [item["slug"] for item in after_failure.json()["domains"]] == ["artificial-intelligence"]

    duplicate = await client.put(
        "/api/v1/me/domains",
        json={"domain_ids": [ai["id"], ai["id"]]},
        headers=headers,
    )
    assert duplicate.status_code == 422
    assert duplicate.json()["error"]["code"] == "VALIDATION_ERROR"

    cleared = await client.put("/api/v1/me/domains", json={"domain_ids": []}, headers=headers)
    assert cleared.status_code == 200
    assert cleared.json() == {"domains": []}
