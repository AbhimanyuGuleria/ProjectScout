"""Authenticated evidence-grounded learning roadmap endpoints."""

from uuid import UUID

from fastapi import APIRouter, Response, status

from app.api.deps import CsrfAuthDep, CurrentAuthDep, DbSessionDep
from app.schemas.planning import RoadmapCreate, RoadmapListResponse, RoadmapRead
from app.services.planning import create_roadmap, delete_roadmap, get_roadmap, list_roadmaps

router = APIRouter(prefix="/roadmaps", tags=["roadmaps"])


@router.get(
    "",
    response_model=RoadmapListResponse,
    summary="List the current user's generated roadmaps",
)
async def read_roadmaps(
    auth: CurrentAuthDep,
    db: DbSessionDep,
) -> RoadmapListResponse:
    return await list_roadmaps(db, auth.user.id)


@router.post(
    "",
    response_model=RoadmapRead,
    status_code=status.HTTP_201_CREATED,
    summary="Generate a deterministic, evidence-grounded roadmap for a project",
)
async def create_roadmap_endpoint(
    payload: RoadmapCreate,
    auth: CsrfAuthDep,
    db: DbSessionDep,
) -> RoadmapRead:
    return await create_roadmap(db, auth.user.id, payload)


@router.get(
    "/{roadmap_id}",
    response_model=RoadmapRead,
    summary="Read an owned roadmap with heuristic milestones and evidence references",
)
async def read_roadmap(
    roadmap_id: UUID,
    auth: CurrentAuthDep,
    db: DbSessionDep,
) -> RoadmapRead:
    return await get_roadmap(db, auth.user.id, roadmap_id)


@router.delete(
    "/{roadmap_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an owned roadmap",
)
async def remove_roadmap(
    roadmap_id: UUID,
    auth: CsrfAuthDep,
    db: DbSessionDep,
) -> Response:
    await delete_roadmap(db, auth.user.id, roadmap_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
