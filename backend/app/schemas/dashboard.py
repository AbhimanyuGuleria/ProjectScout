"""Schemas for the authenticated workspace dashboard summary."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class DashboardCounts(BaseModel):
    saved_projects: int
    comparisons: int
    analysis_reports: int
    roadmaps: int
    searches: int
    project_views: int


class RecentSearchRead(BaseModel):
    id: UUID
    query_text: str
    embedding_model: str | None
    created_at: datetime


class RecentProjectViewRead(BaseModel):
    project_id: UUID
    project_title: str
    viewed_at: datetime


class DashboardResponse(BaseModel):
    counts: DashboardCounts
    recent_searches: list[RecentSearchRead]
    recent_views: list[RecentProjectViewRead]
