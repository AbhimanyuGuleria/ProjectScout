"""Public taxonomy endpoints used by profile and filter UIs."""

from fastapi import APIRouter

from app.api.deps import DbSessionDep
from app.schemas.taxonomy import BranchRead, TaxonomyResponse
from app.services import taxonomy as taxonomy_service

router = APIRouter(tags=["taxonomy"])


@router.get(
    "/branches",
    response_model=list[BranchRead],
    summary="List academic branches with specializations and related domains",
)
async def list_branches(db: DbSessionDep) -> list[BranchRead]:
    return await taxonomy_service.list_branches(db)


@router.get(
    "/taxonomies",
    response_model=TaxonomyResponse,
    summary="List canonical taxonomy terms and constraint options",
)
async def get_taxonomies(db: DbSessionDep) -> TaxonomyResponse:
    return await taxonomy_service.get_taxonomy(db)
