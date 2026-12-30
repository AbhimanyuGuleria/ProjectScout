"""Authenticated workspace dashboard endpoint."""

from fastapi import APIRouter

from app.api.deps import CurrentAuthDep, DbSessionDep
from app.schemas.dashboard import DashboardResponse
from app.services.dashboard import get_dashboard_summary

router = APIRouter(prefix="/me", tags=["dashboard"])


@router.get(
    "/dashboard",
    response_model=DashboardResponse,
    summary="Read live workspace counts and recent activity for the current user",
)
async def read_dashboard(
    auth: CurrentAuthDep,
    db: DbSessionDep,
) -> DashboardResponse:
    return await get_dashboard_summary(db, auth.user.id)
