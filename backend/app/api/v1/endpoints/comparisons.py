"""Authenticated comparison matrix and optional grounded AI summary endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status

from app.api.deps import CsrfAuthDep, CurrentAuthDep, DbSessionDep, SettingsDep
from app.schemas.projects import ComparisonCreate, ComparisonDetailRead, ComparisonListResponse
from app.services.ai import AiProvider, get_ai_provider
from app.services.comparisons import (
    create_comparison,
    delete_comparison,
    generate_comparison_summary,
    get_comparison,
    list_comparisons,
)

router = APIRouter(prefix="/comparisons", tags=["comparisons"])


def get_ai_provider_dep(settings: SettingsDep) -> AiProvider:
    return get_ai_provider(settings)


AiProviderDep = Annotated[AiProvider, Depends(get_ai_provider_dep)]


@router.get(
    "",
    response_model=ComparisonListResponse,
    summary="List the current user's saved comparisons",
)
async def read_comparisons(
    auth: CurrentAuthDep,
    db: DbSessionDep,
) -> ComparisonListResponse:
    return await list_comparisons(db, auth.user.id)


@router.post(
    "",
    response_model=ComparisonDetailRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a deterministic comparison for 2-4 projects",
)
async def create_comparison_endpoint(
    payload: ComparisonCreate,
    auth: CsrfAuthDep,
    db: DbSessionDep,
    settings: SettingsDep,
) -> ComparisonDetailRead:
    return await create_comparison(db, settings, auth.user.id, payload)


@router.get(
    "/{comparison_id}",
    response_model=ComparisonDetailRead,
    summary="Read a comparison matrix, evidence registry, and summary status",
)
async def read_comparison(
    comparison_id: UUID,
    auth: CurrentAuthDep,
    db: DbSessionDep,
) -> ComparisonDetailRead:
    return await get_comparison(db, auth.user.id, comparison_id)


@router.delete(
    "/{comparison_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a comparison owned by the current user",
)
async def delete_comparison_endpoint(
    comparison_id: UUID,
    auth: CsrfAuthDep,
    db: DbSessionDep,
) -> Response:
    await delete_comparison(db, auth.user.id, comparison_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{comparison_id}/summary",
    response_model=ComparisonDetailRead,
    summary="Generate an optional evidence-grounded AI narrative for a comparison",
)
async def create_comparison_summary(
    comparison_id: UUID,
    auth: CsrfAuthDep,
    db: DbSessionDep,
    settings: SettingsDep,
    provider: AiProviderDep,
) -> ComparisonDetailRead:
    return await generate_comparison_summary(
        db,
        settings,
        auth.user.id,
        comparison_id,
        provider=provider,
    )
