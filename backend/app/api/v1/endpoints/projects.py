"""Authenticated project detail and view tracking endpoints."""

from uuid import UUID

from fastapi import APIRouter, status

from app.api.deps import CsrfAuthDep, CurrentAuthDep, DbSessionDep, SettingsDep
from app.schemas.projects import ProjectDetailRead, ProjectViewRead
from app.services.projects import get_project_detail, record_project_view

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get(
    "/{project_id}",
    response_model=ProjectDetailRead,
    summary="Read full project detail with verified sources and separated estimates",
)
async def read_project(
    project_id: UUID,
    auth: CurrentAuthDep,
    db: DbSessionDep,
) -> ProjectDetailRead:
    return await get_project_detail(db, auth.user.id, project_id)


@router.post(
    "/{project_id}/views",
    response_model=ProjectViewRead,
    status_code=status.HTTP_201_CREATED,
    summary="Record a project view for the current user",
)
async def create_project_view(
    project_id: UUID,
    auth: CsrfAuthDep,
    db: DbSessionDep,
    settings: SettingsDep,
) -> ProjectViewRead:
    return await record_project_view(db, settings, auth.user.id, project_id)
