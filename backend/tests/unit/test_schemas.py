from uuid import uuid4

import pytest
from httpx import AsyncClient
from pydantic import ValidationError

from app.schemas.auth import (
    LoginRequest,
    PasswordResetConfirmRequest,
    RegisterRequest,
    VerifyEmailRequest,
)
from app.schemas.profile import (
    ProfileUpdate,
    ReplaceDomainsRequest,
    ReplaceSkillsRequest,
    SkillSelection,
)

VALID_PASSWORD = "correct horse battery staple"


def test_register_normalizes_email_and_forbids_extra_fields() -> None:
    payload = RegisterRequest(email="Student@Example.COM", password=VALID_PASSWORD)

    assert payload.email == "student@example.com"
    assert payload.password.get_secret_value() == VALID_PASSWORD
    assert VALID_PASSWORD not in repr(payload)

    with pytest.raises(ValidationError):
        RegisterRequest(email="student@example.com", password=VALID_PASSWORD, role="admin")
    with pytest.raises(ValidationError):
        RegisterRequest(email="not-an-email", password=VALID_PASSWORD)


@pytest.mark.parametrize(
    "password",
    [
        "a" * 11,
        "a" * 129,
        " " * 20,
        "",
    ],
)
def test_register_rejects_weak_password_shapes(password: str) -> None:
    with pytest.raises(ValidationError):
        RegisterRequest(email="student@example.com", password=password)


@pytest.mark.parametrize("password", ["a" * 12, "a" * 128, VALID_PASSWORD])
def test_register_accepts_valid_passwords(password: str) -> None:
    payload = RegisterRequest(email="student@example.com", password=password)
    assert payload.password.get_secret_value() == password


def test_login_does_not_enforce_new_password_minimum() -> None:
    legacy = LoginRequest(email="student@example.com", password="old-short")
    assert legacy.password.get_secret_value() == "old-short"

    with pytest.raises(ValidationError):
        LoginRequest(email="student@example.com", password="a" * 129)


def test_token_inputs_are_bounded() -> None:
    with pytest.raises(ValidationError):
        VerifyEmailRequest(token="too-short")
    with pytest.raises(ValidationError):
        VerifyEmailRequest(token="x" * 513)
    with pytest.raises(ValidationError):
        PasswordResetConfirmRequest(token="x" * 40, new_password="short")


def test_profile_update_trims_goals_and_bounds_hours() -> None:
    cleared = ProfileUpdate(learning_goals="   ")
    assert cleared.learning_goals is None

    trimmed = ProfileUpdate(learning_goals="  Build a retrieval system.  ")
    assert trimmed.learning_goals == "Build a retrieval system."

    assert ProfileUpdate(weekly_hours=1).weekly_hours == 1
    assert ProfileUpdate(weekly_hours=80).weekly_hours == 80
    with pytest.raises(ValidationError):
        ProfileUpdate(weekly_hours=0)
    with pytest.raises(ValidationError):
        ProfileUpdate(weekly_hours=81)
    with pytest.raises(ValidationError):
        ProfileUpdate(learning_goals="x" * 1001)
    with pytest.raises(ValidationError):
        ProfileUpdate(unknown_field="value")  # type: ignore[call-arg]


def test_profile_update_distinguishes_omitted_and_explicit_null() -> None:
    payload = ProfileUpdate(weekly_hours=None)
    assert payload.model_fields_set == {"weekly_hours"}
    assert "study_level" not in payload.model_fields_set


def test_replace_skills_rejects_duplicates_and_excess_items() -> None:
    skill_id = uuid4()
    with pytest.raises(ValidationError):
        ReplaceSkillsRequest(
            skills=[
                SkillSelection(skill_id=skill_id),
                SkillSelection(skill_id=skill_id),
            ]
        )

    too_many = [SkillSelection(skill_id=uuid4()) for _ in range(51)]
    with pytest.raises(ValidationError):
        ReplaceSkillsRequest(skills=too_many)


def test_replace_domains_rejects_duplicates_and_excess_items() -> None:
    domain_id = uuid4()
    with pytest.raises(ValidationError):
        ReplaceDomainsRequest(domain_ids=[domain_id, domain_id])
    with pytest.raises(ValidationError):
        ReplaceDomainsRequest(domain_ids=[uuid4() for _ in range(31)])
    assert ReplaceDomainsRequest(domain_ids=[]).domain_ids == []


async def test_validation_errors_do_not_echo_rejected_passwords(client: AsyncClient) -> None:
    raw_password = "tiny-xyz"
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": "student@example.com", "password": raw_password},
    )

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert body["error"]["message"] == "Request validation failed."
    assert raw_password not in response.text
    assert body["error"]["details"][0]["location"] == ["body", "password"]
    assert "input" not in body["error"]["details"][0]
