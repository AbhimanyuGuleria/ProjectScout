"""Aggregated read-only dashboard counts and recent activity for the current user."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.personalization import (
    AnalysisReport,
    GeneratedRoadmap,
    ProjectComparison,
    ProjectView,
    SavedProject,
    SearchQuery,
)
from app.models.projects import Project
from app.schemas.dashboard import (
    DashboardCounts,
    DashboardResponse,
    RecentProjectViewRead,
    RecentSearchRead,
)


async def get_dashboard_summary(
    db: AsyncSession,
    user_id: UUID,
    *,
    recent_limit: int = 5,
) -> DashboardResponse:
    """Return owner-scoped live counts and recent searches/project views."""
    saved_count = int(
        await db.scalar(
            select(func.count()).select_from(SavedProject).where(SavedProject.user_id == user_id)
        )
        or 0
    )
    comparisons_count = int(
        await db.scalar(
            select(func.count())
            .select_from(ProjectComparison)
            .where(ProjectComparison.user_id == user_id)
        )
        or 0
    )
    reports_count = int(
        await db.scalar(
            select(func.count())
            .select_from(AnalysisReport)
            .where(AnalysisReport.user_id == user_id)
        )
        or 0
    )
    roadmaps_count = int(
        await db.scalar(
            select(func.count())
            .select_from(GeneratedRoadmap)
            .where(GeneratedRoadmap.user_id == user_id)
        )
        or 0
    )
    searches_count = int(
        await db.scalar(
            select(func.count()).select_from(SearchQuery).where(SearchQuery.user_id == user_id)
        )
        or 0
    )
    views_count = int(
        await db.scalar(
            select(func.count()).select_from(ProjectView).where(ProjectView.user_id == user_id)
        )
        or 0
    )

    recent_search_rows = (
        await db.scalars(
            select(SearchQuery)
            .where(SearchQuery.user_id == user_id)
            .order_by(SearchQuery.created_at.desc(), SearchQuery.id.asc())
            .limit(recent_limit)
        )
    ).all()

    recent_view_rows = (
        await db.execute(
            select(ProjectView.project_id, Project.title, ProjectView.viewed_at)
            .join(Project, Project.id == ProjectView.project_id)
            .where(ProjectView.user_id == user_id)
            .order_by(ProjectView.viewed_at.desc(), ProjectView.id.asc())
            .limit(recent_limit)
        )
    ).all()

    return DashboardResponse(
        counts=DashboardCounts(
            saved_projects=saved_count,
            comparisons=comparisons_count,
            analysis_reports=reports_count,
            roadmaps=roadmaps_count,
            searches=searches_count,
            project_views=views_count,
        ),
        recent_searches=[
            RecentSearchRead(
                id=row.id,
                query_text=row.query_text,
                embedding_model=row.embedding_model,
                created_at=row.created_at,
            )
            for row in recent_search_rows
        ],
        recent_views=[
            RecentProjectViewRead(
                project_id=project_id,
                project_title=project_title,
                viewed_at=viewed_at,
            )
            for project_id, project_title, viewed_at in recent_view_rows
        ],
    )
