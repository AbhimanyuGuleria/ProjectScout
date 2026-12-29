"""Canonical taxonomy response models."""

from uuid import UUID

from pydantic import BaseModel

from app.models.enums import (
    DifficultyLevel,
    DurationBucket,
    HardwareLevel,
    SkillProficiency,
    StudyLevel,
)


class SpecializationRead(BaseModel):
    id: UUID
    slug: str
    name: str
    description: str | None


class DomainRead(BaseModel):
    id: UUID
    slug: str
    name: str
    description: str | None


class CategoryRead(BaseModel):
    id: UUID
    slug: str
    name: str
    description: str | None


class SkillRead(BaseModel):
    id: UUID
    slug: str
    name: str
    description: str | None


class BranchRead(BaseModel):
    id: UUID
    slug: str
    name: str
    description: str | None
    specializations: list[SpecializationRead]
    domains: list[DomainRead]


class ConstraintOptions(BaseModel):
    study_levels: list[StudyLevel]
    difficulty_levels: list[DifficultyLevel]
    duration_buckets: list[DurationBucket]
    hardware_levels: list[HardwareLevel]
    skill_proficiencies: list[SkillProficiency]


class TaxonomyResponse(BaseModel):
    branches: list[BranchRead]
    domains: list[DomainRead]
    categories: list[CategoryRead]
    skills: list[SkillRead]
    constraint_options: ConstraintOptions
