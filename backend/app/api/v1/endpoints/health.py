from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncEngine

from app.api.deps import get_app_settings
from app.core.config import Settings
from app.db.session import check_database_ready
from app.schemas.health import HealthResponse, ReadinessChecks, ReadyResponse

router = APIRouter()
SettingsDep = Annotated[Settings, Depends(get_app_settings)]


def get_app_engine(request: Request) -> AsyncEngine:
    engine: AsyncEngine = request.app.state.engine
    return engine


AppEngineDep = Annotated[AsyncEngine, Depends(get_app_engine)]


@router.get("/health", response_model=HealthResponse, summary="Liveness probe")
async def health_check(settings: SettingsDep) -> HealthResponse:
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
    )


@router.get(
    "/ready",
    response_model=ReadyResponse,
    summary="Readiness probe",
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ReadyResponse,
            "description": "A required dependency is not ready",
        }
    },
)
async def readiness_check(response: Response, engine: AppEngineDep) -> ReadyResponse:
    readiness = await check_database_ready(engine)
    checks = ReadinessChecks(
        database="ok" if readiness.database else "unavailable",
        pgvector="ok" if readiness.pgvector else "unavailable",
    )
    if readiness.database and readiness.pgvector:
        return ReadyResponse(
            status="ready",
            checks=checks,
            pgvector_version=readiness.pgvector_version,
        )

    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadyResponse(
        status="not_ready",
        checks=checks,
        pgvector_version=readiness.pgvector_version,
        detail=readiness.error,
    )
