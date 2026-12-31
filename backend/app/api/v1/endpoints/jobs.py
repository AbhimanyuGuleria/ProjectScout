"""Authenticated job status polling endpoint."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter
from sqlalchemy import select

from app.api.deps import CurrentAuthDep, DbSessionDep
from app.core.errors import AppError
from app.models.operations import Job
from app.services.jobs import job_to_dict

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get(
    "/{job_id}",
    summary="Poll status and result metadata for a background job",
)
async def read_job(
    job_id: UUID,
    auth: CurrentAuthDep,
    db: DbSessionDep,
) -> dict[str, Any]:
    job = await db.scalar(
        select(Job).where(
            Job.id == job_id,
            Job.user_id == auth.user.id,
        )
    )
    if job is None:
        raise AppError(code="NOT_FOUND", message="Job not found.", status_code=404)
    return job_to_dict(job)
