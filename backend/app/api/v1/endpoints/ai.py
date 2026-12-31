"""Optional AI feature availability endpoint."""

from fastapi import APIRouter

from app.api.deps import CurrentAuthDep, SettingsDep
from app.schemas.projects import AiStatusRead
from app.services.ai import ai_status

router = APIRouter(prefix="/ai", tags=["ai"])


@router.get(
    "/status",
    response_model=AiStatusRead,
    summary="Check whether optional AI suggestions are configured",
)
async def read_ai_status(
    auth: CurrentAuthDep,
    settings: SettingsDep,
) -> AiStatusRead:
    del auth
    return ai_status(settings)
