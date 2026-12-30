"""Authenticated saved-project endpoints."""

from uuid import UUID

from fastapi import APIRouter, Response, status

from app.api.deps import CsrfAuthDep, CurrentAuthDep, DbSessionDep
from app.schemas.projects import SavedProjectCreate, SavedProjectRead, SavedProjectsResponse
from app.services.projects import list_saved_projects, save_project, unsave_project

router = APIRouter(prefix="/saved-projects", tags=["saved-projects"])


@router.get(
    "",
    response_model=SavedProjectsResponse,
    summary="List the current user's saved projects",
)
async def read_saved_projects(
    auth: CurrentAuthDep,
    db: DbSessionDep,
) -> SavedProjectsResponse:
    return await list_saved_projects(db, auth.user.id)


@router.post(
    "",
    response_model=SavedProjectRead,
    status_code=status.HTTP_201_CREATED,
    summary="Save a project for the current user",
)
async def create_saved_project(
    payload: SavedProjectCreate,
    auth: CsrfAuthDep,
    db: DbSessionDep,
) -> SavedProjectRead:
    return await save_project(db, auth.user.id, payload.project_id)


@router.delete(
    "/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a saved project for the current user",
)
async def delete_saved_project(
    project_id: UUID,
    auth: CsrfAuthDep,
    db: DbSessionDep,
) -> Response:
    await unsave_project(db, auth.user.id, project_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
