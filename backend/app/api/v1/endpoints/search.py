"""Authenticated hybrid search and saved-search read endpoints."""

from uuid import UUID

from fastapi import APIRouter

from app.api.deps import CsrfAuthDep, CurrentAuthDep, DbSessionDep, SettingsDep
from app.schemas.search import SearchRequest, SearchResponse
from app.services.search import execute_search, get_search

router = APIRouter(prefix="/search", tags=["search"])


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
