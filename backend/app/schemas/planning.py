"""Schemas for profile-to-project gap analysis reports and learning roadmaps."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import AnalysisType, DurationBucket, GenerationStatus
from app.schemas.projects import ComparisonEvidenceItem


class GapItemRead(BaseModel):
    kind: Literal["skill", "domain", "constraint"]
    item_id: str | None = None
    name: str
    status: Literal["matched", "missing", "uncertain"]
    student_value: str | None = None
    project_value: str | None = None
    rationale: str
    evidence_ids: list[str] = Field(default_factory=list)


class AnalysisReportCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: UUID
    report_type: AnalysisType = AnalysisType.COMBINED
    include_ai_narrative: bool = False


class AnalysisReportContent(BaseModel):
    fit_score: float | None = Field(default=None, ge=0.0, le=1.0)
    matched_count: int
    missing_count: int
    uncertain_count: int
    summary: str
    gaps: list[GapItemRead]
    evidence_gaps: list[str]
    ai_narrative: str | None = None
    ai_status: Literal["not_requested", "completed", "unavailable", "failed"] = "not_requested"
    ai_error: str | None = None


class AnalysisReportRead(BaseModel):
    id: UUID
    project_id: UUID
    project_title: str
    report_type: AnalysisType
    status: GenerationStatus
    content: AnalysisReportContent | None
    evidence: list[ComparisonEvidenceItem]
    evidence_refs: list[str]
    provider: str | None
    model: str | None
    prompt_version: str | None
    schema_version: str | None
    error_code: str | None
    error_message: str | None
    created_at: datetime
    completed_at: datetime | None


class AnalysisReportListItem(BaseModel):
    id: UUID
    project_id: UUID
    project_title: str
    report_type: AnalysisType
    status: GenerationStatus
    fit_score: float | None
    matched_count: int
    missing_count: int
    uncertain_count: int
    created_at: datetime


class AnalysisReportListResponse(BaseModel):
    items: list[AnalysisReportListItem]
    total: int


class RoadmapMilestoneRead(BaseModel):
    order: int
    phase: Literal["prerequisites", "foundation", "implementation", "validation", "wrap_up"]
    title: str
    estimated_hours: int
    estimated_weeks: str
    goals: list[str]
    checkpoint: str
    evidence_ids: list[str]
    is_heuristic_estimate: bool = True


class RoadmapCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: UUID
    weekly_hours: Annotated[int | None, Field(ge=1, le=80)] = None
    target_duration: DurationBucket | None = None
    include_ai_narrative: bool = False

    @field_validator("weekly_hours", mode="before")
    @classmethod
    def reject_bool_weekly_hours(cls, value: object) -> object:
        if isinstance(value, bool):
            raise ValueError("weekly_hours must be an integer between 1 and 80.")
        return value


class RoadmapContent(BaseModel):
    summary: str
    weekly_hours: int
    target_duration: DurationBucket | None
    total_estimated_hours: int
    estimated_duration_label: str
    missing_skills: list[str]
    milestones: list[RoadmapMilestoneRead]
    evidence_gaps: list[str]
    estimation_note: str
    ai_narrative: str | None = None
    ai_status: Literal["not_requested", "completed", "unavailable", "failed"] = "not_requested"
    ai_error: str | None = None


class RoadmapRead(BaseModel):
    id: UUID
    project_id: UUID
    project_title: str
    status: GenerationStatus
    weekly_hours: int | None
    target_duration: DurationBucket | None
    content: RoadmapContent | None
    evidence: list[ComparisonEvidenceItem]
    evidence_refs: list[str]
    provider: str | None
    model: str | None
    prompt_version: str | None
    schema_version: str | None
    error_code: str | None
    error_message: str | None
    created_at: datetime
    completed_at: datetime | None


class RoadmapListItem(BaseModel):
    id: UUID
    project_id: UUID
    project_title: str
    status: GenerationStatus
    total_estimated_hours: int | None
    milestone_count: int
    created_at: datetime


class RoadmapListResponse(BaseModel):
    items: list[RoadmapListItem]
    total: int
