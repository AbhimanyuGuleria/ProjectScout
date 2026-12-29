"""Request and response models for the student profile and selections."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import (
    DifficultyLevel,
    DurationBucket,
    HardwareLevel,
    SkillProficiency,
    StudyLevel,
)
from app.schemas.taxonomy import DomainRead, SkillRead


class ProfileUpdate(BaseModel):
    """Partial-safe update: omitted fields stay unchanged, explicit null clears."""

    model_config = ConfigDict(extra="forbid")

    academic_branch_id: UUID | None = None
    specialization_id: UUID | None = None
    study_level: StudyLevel | None = None
    learning_goals: Annotated[str | None, Field(max_length=1000)] = None
    preferred_difficulty: DifficultyLevel | None = None
    available_duration: DurationBucket | None = None
    available_hardware: HardwareLevel | None = None
    preferred_category_id: UUID | None = None
    weekly_hours: Annotated[int | None, Field(ge=1, le=80)] = None

    @field_validator("learning_goals")
    @classmethod
    def normalize_learning_goals(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        return trimmed or None


class ProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: UUID
    academic_branch_id: UUID | None
    specialization_id: UUID | None
    study_level: StudyLevel | None
    learning_goals: str | None
    preferred_difficulty: DifficultyLevel | None
    available_duration: DurationBucket | None
    available_hardware: HardwareLevel | None
    preferred_category_id: UUID | None
    weekly_hours: int | None
    created_at: datetime
    updated_at: datetime


class UserSkillRead(BaseModel):
    skill_id: UUID
    skill: SkillRead
    proficiency: SkillProficiency


class StudentProfileOverview(BaseModel):
    profile: ProfileRead | None
    skills: list[UserSkillRead]
    domains: list[DomainRead]


class SkillSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    skill_id: UUID
    proficiency: SkillProficiency = SkillProficiency.INTERMEDIATE


class ReplaceSkillsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    skills: Annotated[list[SkillSelection], Field(max_length=50)] = Field(default_factory=list)

    @field_validator("skills")
    @classmethod
    def reject_duplicate_skills(cls, value: list[SkillSelection]) -> list[SkillSelection]:
        ids = [item.skill_id for item in value]
        if len(ids) != len(set(ids)):
            raise ValueError("Skill selections must not contain duplicate skill IDs.")
        return value


class SkillsResponse(BaseModel):
    skills: list[UserSkillRead]


class ReplaceDomainsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    domain_ids: Annotated[list[UUID], Field(max_length=30)] = Field(default_factory=list)

    @field_validator("domain_ids")
    @classmethod
    def reject_duplicate_domains(cls, value: list[UUID]) -> list[UUID]:
        if len(value) != len(set(value)):
            raise ValueError("Domain selections must not contain duplicate domain IDs.")
        return value


class DomainsResponse(BaseModel):
    domains: list[DomainRead]
