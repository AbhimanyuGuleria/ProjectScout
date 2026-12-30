"""Project detail, view recording, and saved-project services."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.models.personalization import ProjectView, SavedProject
from app.models.projects import Project
from app.schemas.projects import (
    ProjectDetailRead,
    ProjectViewRead,
    SavedProjectRead,
    SavedProjectsResponse,
)
from app.services.rate_limit import consume_rate_limits, user_rate_rule
from app.services.search import _build_project_read, _load_project_bundles

_PROJECT_VIEW_RATE_SCOPE = "project_view"


async def _require_project(db: AsyncSession, project_id: UUID) -> Project:
    project = await db.get(Project, project_id)
    if project is None:
        raise AppError(code="NOT_FOUND", message="Project not found.", status_code=404)
    return project


async def get_project_detail(
    db: AsyncSession,
    user_id: UUID,
    project_id: UUID,
) -> ProjectDetailRead:
    """Return full project detail with provenance, tags, estimates, and user state."""
    bundles = await _load_project_bundles(db, [project_id])
    bundle = bundles.get(project_id)
    if bundle is None:
        raise AppError(code="NOT_FOUND", message="Project not found.", status_code=404)

    saved = await db.scalar(
        select(SavedProject).where(
            SavedProject.user_id == user_id,
            SavedProject.project_id == project_id,
        )
    )
    view_stats = (
        await db.execute(
            select(func.count(ProjectView.id), func.max(ProjectView.viewed_at)).where(
                ProjectView.user_id == user_id,
                ProjectView.project_id == project_id,
            )
        )
    ).one()
    view_count = int(view_stats[0] or 0)
    last_viewed_at = view_stats[1]

    evidence_ids = [str(project_id), *[str(source.id) for source in bundle.sources]]
    return ProjectDetailRead(
        project=_build_project_read(bundle),
        is_saved=saved is not None,
        saved_at=saved.created_at if saved is not None else None,
        view_count=view_count,
        last_viewed_at=last_viewed_at,
        evidence_ids=evidence_ids,
    )


async def record_project_view(
    db: AsyncSession,
    settings: Settings,
    user_id: UUID,
    project_id: UUID,
) -> ProjectViewRead:
    """Record a project view for the authenticated user."""
    if settings.rate_limit_enabled:
        await consume_rate_limits(
            db,
            [
                user_rate_rule(
                    scope=_PROJECT_VIEW_RATE_SCOPE,
                    user_id=user_id,
                    limit=settings.project_view_rate_limit_requests,
                    window_seconds=settings.project_view_rate_limit_window_seconds,
                )
            ],
        )
    await _require_project(db, project_id)
    view = ProjectView(user_id=user_id, project_id=project_id)
    db.add(view)
    await db.flush()
    await db.refresh(view)
    await db.commit()
    return ProjectViewRead(id=view.id, project_id=view.project_id, viewed_at=view.viewed_at)


async def list_saved_projects(
    db: AsyncSession,
    user_id: UUID,
) -> SavedProjectsResponse:
    """List the authenticated user's saved projects, newest first."""
    rows = (
        await db.scalars(
            select(SavedProject)
            .where(SavedProject.user_id == user_id)
            .order_by(SavedProject.created_at.desc(), SavedProject.project_id.asc())
        )
    ).all()
    project_ids = [row.project_id for row in rows]
    bundles = await _load_project_bundles(db, project_ids)
    items: list[SavedProjectRead] = []
    for row in rows:
        bundle = bundles.get(row.project_id)
        if bundle is None:
            continue
        items.append(
            SavedProjectRead(
                project_id=row.project_id,
                created_at=row.created_at,
                project=_build_project_read(bundle),
            )
        )
    return SavedProjectsResponse(items=items, total=len(items))


async def save_project(
    db: AsyncSession,
    user_id: UUID,
    project_id: UUID,
) -> SavedProjectRead:
    """Save a project for the current user (idempotent)."""
    await _require_project(db, project_id)
    stmt = (
        pg_insert(SavedProject)
        .values(user_id=user_id, project_id=project_id)
        .on_conflict_do_nothing(index_elements=[SavedProject.user_id, SavedProject.project_id])
    )
    await db.execute(stmt)
    await db.commit()

    saved = await db.scalar(
        select(SavedProject).where(
            SavedProject.user_id == user_id,
            SavedProject.project_id == project_id,
        )
    )
    bundles = await _load_project_bundles(db, [project_id])
    assert saved is not None and project_id in bundles
    return SavedProjectRead(
        project_id=saved.project_id,
        created_at=saved.created_at,
        project=_build_project_read(bundles[project_id]),
    )


async def unsave_project(
    db: AsyncSession,
    user_id: UUID,
    project_id: UUID,
) -> None:
    """Remove a saved project for the current user (idempotent)."""
    await db.execute(
        delete(SavedProject).where(
            SavedProject.user_id == user_id,
            SavedProject.project_id == project_id,
        )
    )
    await db.commit()
