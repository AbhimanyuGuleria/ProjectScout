"""Authenticated project detail, view tracking, and optional AI suggestion endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.api.deps import CsrfAuthDep, CurrentAuthDep, DbSessionDep, SettingsDep
from app.schemas.projects import ProjectDetailRead, ProjectImprovementRead, ProjectViewRead
from app.services.ai import AiProvider, get_ai_provider
from app.services.projects import get_project_detail, improve_project, record_project_view

router = APIRouter(prefix="/projects", tags=["projects"])


def get_ai_provider_dep(settings: SettingsDep) -> AiProvider:
    return get_ai_provider(settings)


AiProviderDep = Annotated[AiProvider, Depends(get_ai_provider_dep)]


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


@router.post(
    "/{project_id}/improve",
    response_model=ProjectImprovementRead,
    summary="Generate a grounded build blueprint with gaps, upgrades, and spin-off ideas",
)
async def improve_project_endpoint(
    project_id: UUID,
    auth: CsrfAuthDep,
    db: DbSessionDep,
    settings: SettingsDep,
    provider: AiProviderDep,
    refresh: bool = False,
) -> ProjectImprovementRead:
    return await improve_project(
        db,
        settings,
        auth.user.id,
        project_id,
        provider=provider,
        refresh=refresh,
    )
