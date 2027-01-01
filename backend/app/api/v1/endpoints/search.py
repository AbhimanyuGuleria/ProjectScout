"""Authenticated hybrid search and saved-search read endpoints."""

from uuid import UUID

from fastapi import APIRouter

from app.api.deps import CsrfAuthDep, CurrentAuthDep, DbSessionDep, SettingsDep
from app.schemas.search import (
    DiscoveryRequest,
    DiscoveryResponse,
    ProjectIdeasRequest,
    ProjectIdeasResponse,
    SearchRequest,
    SearchResponse,
)
from app.services.search import (
    enqueue_discovery,
    execute_search,
    generate_search_ideas,
    get_search,
)

router = APIRouter(prefix="/search", tags=["search"])


@router.post(
    "/discover",
    response_model=DiscoveryResponse,
    status_code=202,
    summary="Queue live source searches before running ranked retrieval",
)
async def start_discovery(
    payload: DiscoveryRequest,
    auth: CsrfAuthDep,
    db: DbSessionDep,
    settings: SettingsDep,
) -> DiscoveryResponse:
    return await enqueue_discovery(db, settings, auth.user.id, payload)


@router.post(
    "",
    response_model=SearchResponse,
    summary="Run hybrid retrieval and rank matching projects",
)
async def run_search(
    payload: SearchRequest,
    auth: CsrfAuthDep,
    db: DbSessionDep,
    settings: SettingsDep,
) -> SearchResponse:
    return await execute_search(db, settings, auth.user.id, payload)


@router.post(
    "/ideas",
    response_model=ProjectIdeasResponse,
    summary="Generate original student project ideas tailored to a search query",
)
async def create_search_ideas(
    payload: ProjectIdeasRequest,
    auth: CsrfAuthDep,
    db: DbSessionDep,
    settings: SettingsDep,
    refresh: bool = False,
) -> ProjectIdeasResponse:
    return await generate_search_ideas(
        db,
        settings,
        auth.user.id,
        payload,
        refresh=refresh,
    )


@router.get(
    "/{query_id}",
    response_model=SearchResponse,
    summary="Read a previous search and its ranked results",
)
async def read_search(
    query_id: UUID,
    auth: CurrentAuthDep,
    db: DbSessionDep,
) -> SearchResponse:
    return await get_search(db, auth.user.id, query_id)
