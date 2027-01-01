"""Schemas for project details, views, saved projects, comparisons, and AI summaries."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import SourceName
from app.schemas.search import SearchProjectRead

_FORBIDDEN_KEY_PATTERN = re.compile(r"(^|_)(url|uri|href|link|website|homepage)s?($|_)", re.I)
_URL_TEXT_PATTERN = re.compile(r"(https?://|www\.)", re.I)


def _reject_url_keys(value: Any) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if isinstance(key, str) and _FORBIDDEN_KEY_PATTERN.search(key):
                raise ValueError(f"AI output must not include URL/link field {key!r}.")
            _reject_url_keys(item)
    elif isinstance(value, list):
        for item in value:
            _reject_url_keys(item)


def _reject_url_text(value: str, field_name: str) -> str:
    cleaned = value.strip()
    if _URL_TEXT_PATTERN.search(cleaned):
        raise ValueError(f"{field_name} must not contain external URLs.")
    return cleaned


class AiStatusRead(BaseModel):
    available: bool
    provider: str
    model: str | None = None
    message: str


class BlueprintGapItem(BaseModel):
    """A concrete weakness or missing piece visible from the stored listing."""

    model_config = ConfigDict(extra="forbid")

    title: Annotated[str, Field(min_length=2, max_length=120)]
    detail: Annotated[str, Field(min_length=5, max_length=320)]

    @field_validator("title", "detail")
    @classmethod
    def validate_text(cls, value: str) -> str:
        return _reject_url_text(value, "gap text")


class BuildYourOwnStep(BaseModel):
    """One actionable phase in a student's step-by-step build plan."""

    model_config = ConfigDict(extra="forbid")

    step: Annotated[str, Field(min_length=2, max_length=120)]
    deliverable: Annotated[str, Field(min_length=5, max_length=320)]
    tip: Annotated[str, Field(default="", max_length=240)]

    @field_validator("step", "deliverable", "tip")
    @classmethod
    def validate_text(cls, value: str) -> str:
        return _reject_url_text(value, "build step text")


class RelatedProjectIdea(BaseModel):
    """An original project pivot in a similar or adjacent field."""

    model_config = ConfigDict(extra="forbid")

    title: Annotated[str, Field(min_length=2, max_length=120)]
    field: Annotated[str, Field(min_length=2, max_length=80)]
    pitch: Annotated[str, Field(min_length=10, max_length=300)]
    twist: Annotated[str, Field(min_length=5, max_length=240)]

    @field_validator("title", "field", "pitch", "twist")
    @classmethod
    def validate_text(cls, value: str) -> str:
        return _reject_url_text(value, "related idea text")


class ProjectImprovementContent(BaseModel):
    """Strictly validated AI build blueprint with zero URL/link fields."""

    model_config = ConfigDict(extra="forbid")

    overview: Annotated[str, Field(min_length=10, max_length=800)]
    standout_tip: Annotated[str, Field(default="", max_length=320)]
    what_it_lacks: Annotated[list[BlueprintGapItem], Field(max_length=5)] = Field(
        default_factory=list
    )
    improvements: Annotated[
        list[Annotated[str, Field(min_length=1, max_length=360)]], Field(min_length=1, max_length=6)
    ]
    build_your_own: Annotated[list[BuildYourOwnStep], Field(max_length=6)] = Field(
        default_factory=list
    )
    related_project_ideas: Annotated[list[RelatedProjectIdea], Field(max_length=5)] = Field(
        default_factory=list
    )
    suggested_features: Annotated[
        list[Annotated[str, Field(min_length=1, max_length=360)]], Field(min_length=1, max_length=6)
    ]
    suggested_technologies: Annotated[
        list[Annotated[str, Field(min_length=1, max_length=120)]], Field(min_length=1, max_length=8)
    ]

    @model_validator(mode="before")
    @classmethod
    def block_forbidden_keys(cls, data: Any) -> Any:
        _reject_url_keys(data)
        return data

    @field_validator("overview", "standout_tip")
    @classmethod
    def validate_overview(cls, value: str) -> str:
        return _reject_url_text(value, "overview")

    @field_validator("suggested_features", "improvements", "suggested_technologies")
    @classmethod
    def validate_string_lists(cls, value: list[str]) -> list[str]:
        return [_reject_url_text(item, "suggestion text") for item in value]


class ProjectImprovementRead(BaseModel):
    project_id: UUID
    content: ProjectImprovementContent
    provider: str
    model: str
    generated_at: datetime


class ProjectDetailRead(BaseModel):
    """Project detail keeping source facts, derived tags, and estimates separate."""

    project: SearchProjectRead
    is_saved: bool
    saved_at: datetime | None
    view_count: int
    last_viewed_at: datetime | None
    evidence_ids: list[str]


class ProjectViewRead(BaseModel):
    id: UUID
    project_id: UUID
    viewed_at: datetime


class SavedProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: UUID


class SavedProjectRead(BaseModel):
    project_id: UUID
    created_at: datetime
    project: SearchProjectRead


class SavedProjectsResponse(BaseModel):
    items: list[SavedProjectRead]
    total: int


class ComparisonCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_ids: Annotated[list[UUID], Field(min_length=2, max_length=4)]
    title: Annotated[str | None, Field(max_length=160)] = None

    @field_validator("project_ids")
    @classmethod
    def require_unique_projects(cls, value: list[UUID]) -> list[UUID]:
        if len(value) != len(set(value)):
            raise ValueError("project_ids must not contain duplicate values.")
        return value

    @field_validator("title", mode="before")
    @classmethod
    def normalize_title(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class ComparisonCellValue(BaseModel):
    project_id: UUID
    display: str
    items: list[str] = Field(default_factory=list)
    missing: bool = False
    confidence: float | None = None


class ComparisonMatrixRow(BaseModel):
    key: str
    label: str
    category: Literal["source_fact", "derived_tag", "heuristic_estimate"]
    values: list[ComparisonCellValue]


class ComparisonEvidenceItem(BaseModel):
    id: str
    kind: Literal["project", "source"]
    project_id: UUID
    label: str
    source: SourceName | None = None
    source_url: str | None = None
    retrieved_at: datetime | None = None


class ComparisonHighlight(BaseModel):
    """Per-project AI commentary grounded strictly in stored evidence IDs."""

    model_config = ConfigDict(extra="forbid")

    project_id: UUID
    strengths: Annotated[
        list[Annotated[str, Field(min_length=1, max_length=280)]], Field(max_length=4)
    ]
    tradeoffs: Annotated[
        list[Annotated[str, Field(min_length=1, max_length=280)]], Field(max_length=4)
    ]
    evidence_ids: Annotated[list[UUID], Field(min_length=1, max_length=12)]

    @field_validator("strengths", "tradeoffs")
    @classmethod
    def validate_points(cls, value: list[str]) -> list[str]:
        return [_reject_url_text(item, "highlight text") for item in value]


class ComparisonSummaryContent(BaseModel):
    """Strictly validated AI comparison narrative with zero URL fields."""

    model_config = ConfigDict(extra="forbid")

    overview: Annotated[str, Field(min_length=10, max_length=800)]
    project_highlights: Annotated[list[ComparisonHighlight], Field(min_length=1, max_length=4)]
    key_tradeoffs: Annotated[
        list[Annotated[str, Field(min_length=1, max_length=320)]], Field(max_length=6)
    ]
    evidence_gaps: Annotated[
        list[Annotated[str, Field(min_length=1, max_length=320)]], Field(max_length=6)
    ]
    evidence_ids: Annotated[list[UUID], Field(min_length=1, max_length=32)]

    @model_validator(mode="before")
    @classmethod
    def block_forbidden_keys(cls, data: Any) -> Any:
        _reject_url_keys(data)
        return data

    @field_validator("overview")
    @classmethod
    def validate_overview(cls, value: str) -> str:
        return _reject_url_text(value, "overview")

    @field_validator("key_tradeoffs", "evidence_gaps")
    @classmethod
    def validate_string_lists(cls, value: list[str]) -> list[str]:
        return [_reject_url_text(item, "summary text") for item in value]


class ComparisonSummaryRead(BaseModel):
    status: Literal["not_requested", "completed", "failed"] = "not_requested"
    content: ComparisonSummaryContent | None = None
    provider: str | None = None
    model: str | None = None
    prompt_version: str | None = None
    schema_version: str | None = None
    evidence_refs: list[str] = Field(default_factory=list)
    error_code: str | None = None
    error_message: str | None = None
    generated_at: datetime | None = None


class ComparisonListItem(BaseModel):
    id: UUID
    title: str | None
    project_ids: list[UUID]
    project_titles: list[str]
    summary_status: Literal["not_requested", "completed", "failed"]
    created_at: datetime
    updated_at: datetime


class ComparisonListResponse(BaseModel):
    items: list[ComparisonListItem]
    total: int


class ComparisonDetailRead(BaseModel):
    id: UUID
    title: str | None
    projects: list[SearchProjectRead]
    matrix: list[ComparisonMatrixRow]
    evidence: list[ComparisonEvidenceItem]
    summary: ComparisonSummaryRead
    created_at: datetime
    updated_at: datetime
