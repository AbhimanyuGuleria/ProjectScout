"""Request and response models for hybrid search and ranked results."""

import re
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import (
    DifficultyLevel,
    DurationBucket,
    HardwareLevel,
    SourceName,
)

_URL_TEXT_PATTERN = re.compile(r"(https?://|www\.)", re.I)
_FORBIDDEN_KEY_PATTERN = re.compile(r"(^|_)(url|uri|href|link|website|homepage)s?($|_)", re.I)


def _reject_idea_urls(data: Any) -> Any:
    if isinstance(data, dict):
        for key, val in data.items():
            if isinstance(key, str) and _FORBIDDEN_KEY_PATTERN.search(key):
                raise ValueError(f"AI output must not include URL/link field {key!r}.")
            _reject_idea_urls(val)
    elif isinstance(data, list):
        for item in data:
            _reject_idea_urls(item)
    return data


def _clean_no_url_text(value: str, field_name: str) -> str:
    cleaned = value.strip()
    if _URL_TEXT_PATTERN.search(cleaned):
        raise ValueError(f"{field_name} must not contain external URLs.")
    return cleaned


class SearchFilters(BaseModel):
    """Explicit hard constraints; soft preferences come from the profile."""

    model_config = ConfigDict(extra="forbid")

    branch_id: UUID | None = None
    domain_ids: Annotated[list[UUID], Field(max_length=20)] = Field(default_factory=list)
    technology_ids: Annotated[list[UUID], Field(max_length=50)] = Field(default_factory=list)
    difficulty: DifficultyLevel | None = None
    duration: DurationBucket | None = None
    hardware: HardwareLevel | None = None
    category_id: UUID | None = None

    @field_validator("domain_ids", "technology_ids")
    @classmethod
    def normalize_id_list(cls, value: list[UUID]) -> list[UUID]:
        if len(value) != len(set(value)):
            raise ValueError("Filter ID lists must not contain duplicate values.")
        return sorted(value, key=str)


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: Annotated[str, Field(min_length=2, max_length=300)]
    limit: Annotated[int, Field(ge=1, le=50)] = 10
    filters: SearchFilters = Field(default_factory=SearchFilters)

    @field_validator("query", mode="before")
    @classmethod
    def normalize_query(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("limit", mode="before")
    @classmethod
    def reject_boolean_limit(cls, value: object) -> object:
        if isinstance(value, bool):
            raise ValueError("limit must be an integer between 1 and 50.")
        return value


class DiscoveryRequest(BaseModel):
    """Request live searches against external sources for a student query."""

    model_config = ConfigDict(extra="forbid")

    query: Annotated[str, Field(min_length=2, max_length=300)]
    limit: Annotated[int, Field(ge=1, le=50)] = 25

    @field_validator("query", mode="before")
    @classmethod
    def normalize_query(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("limit", mode="before")
    @classmethod
    def reject_boolean_limit(cls, value: object) -> object:
        if isinstance(value, bool):
            raise ValueError("limit must be an integer between 1 and 20.")
        return value


class DiscoveryJobRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    source: SourceName
    job_type: str
    status: str


class DiscoveryResponse(BaseModel):
    query: str
    jobs: list[DiscoveryJobRead]


class ComponentScoreRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["scored", "no_preference", "missing_evidence"]
    score: float | None
    weight: float
    active_weight: float
    contribution: float


class KeywordEvidenceRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query_terms: list[str]
    matched_terms: list[str]


class SourceFactsRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_count: int
    sources: list[str]
    completeness: float
    reliability: float
    recency: float | None
    age_days: int | None
    newest_source_at: datetime | None


class ScoreBreakdownRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    components: dict[str, ComponentScoreRead]
    active_weight_total: float
    missing_evidence: list[str]
    no_preference: list[str]
    keyword: KeywordEvidenceRead
    source_facts: SourceFactsRead


class SourceRead(BaseModel):
    id: UUID
    source: SourceName
    external_id: str
    source_url: str
    source_updated_at: datetime | None
    retrieved_at: datetime
    attribution: dict[str, Any] | None


class TagRead(BaseModel):
    id: UUID
    slug: str
    name: str
    derivation_method: str
    confidence: float | None


class ProjectEnrichmentRead(BaseModel):
    difficulty_level: DifficultyLevel | None
    difficulty_confidence: float | None
    estimated_duration: DurationBucket | None
    duration_confidence: float | None
    hardware_level: HardwareLevel | None
    hardware_confidence: float | None
    enrichment_method: str | None
    enriched_at: datetime | None


class SearchProjectRead(BaseModel):
    """Source facts, derived tags, and heuristic estimates kept separate."""

    id: UUID
    title: str
    summary: str | None
    description: str | None
    primary_language: str | None
    license: str | None
    stars_count: int | None
    forks_count: int | None
    source_created_at: datetime | None
    source_updated_at: datetime | None
    published_at: datetime | None
    sources: list[SourceRead]
    technologies: list[TagRead]
    domains: list[TagRead]
    categories: list[TagRead]
    enrichment: ProjectEnrichmentRead


class SearchResultRead(BaseModel):
    id: UUID
    rank_position: int
    final_score: float
    score_contributions: ScoreBreakdownRead
    explanation: str | None
    match_reasons: list[str] = Field(default_factory=list)
    result_kind: Literal["project", "related"] = "project"
    related_label: str | None = None
    project: SearchProjectRead


class RetrievalInfoRead(BaseModel):
    mode: Literal["hybrid", "keyword_only"]
    degraded_reason: str | None


class SearchResponse(BaseModel):
    query_id: UUID
    query: str
    filters: SearchFilters
    embedding_model: str | None
    retrieval: RetrievalInfoRead
    has_exact_projects: bool = True
    fallback_notice: str | None = None
    results: list[SearchResultRead]
    created_at: datetime


class ProjectIdeasRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: Annotated[str, Field(min_length=2, max_length=300)]
    count: Annotated[int, Field(ge=3, le=6)] = 5

    @field_validator("query")
    @classmethod
    def normalize_query(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if len(normalized) < 2:
            raise ValueError("Search query must be at least 2 characters long.")
        return normalized


class ProjectIdeaItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Annotated[str, Field(min_length=3, max_length=90)]
    pitch: Annotated[str, Field(min_length=12, max_length=260)]
    difficulty: Literal["beginner", "intermediate", "advanced"]
    estimated_time: Annotated[str, Field(min_length=3, max_length=40)]
    core_stack: Annotated[
        list[Annotated[str, Field(min_length=1, max_length=40)]],
        Field(min_length=1, max_length=5),
    ]
    first_step: Annotated[str, Field(min_length=8, max_length=200)]

    @field_validator("title", "pitch", "estimated_time", "first_step")
    @classmethod
    def validate_text(cls, value: str) -> str:
        return _clean_no_url_text(value, "idea text")

    @field_validator("core_stack")
    @classmethod
    def validate_stack(cls, value: list[str]) -> list[str]:
        return [_clean_no_url_text(item, "stack item") for item in value]


class ProjectIdeasContent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ideas: Annotated[list[ProjectIdeaItem], Field(min_length=1, max_length=6)]

    @model_validator(mode="before")
    @classmethod
    def reject_urls(cls, data: Any) -> Any:
        return _reject_idea_urls(data)


class ProjectIdeasResponse(BaseModel):
    query: str
    ideas: list[ProjectIdeaItem]
    provider: str
    model: str
    generated_at: datetime
