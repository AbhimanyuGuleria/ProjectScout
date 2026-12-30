"""Authenticated gap/fit analysis report endpoints."""

from uuid import UUID

from fastapi import APIRouter, Response, status

from app.api.deps import CsrfAuthDep, CurrentAuthDep, DbSessionDep
from app.schemas.planning import (
    AnalysisReportCreate,
    AnalysisReportListResponse,
    AnalysisReportRead,
)
from app.services.planning import (
    create_analysis_report,
    delete_analysis_report,
    get_analysis_report,
    list_analysis_reports,
)

router = APIRouter(prefix="/analysis-reports", tags=["analysis-reports"])


@router.get(
    "",
    response_model=AnalysisReportListResponse,
    summary="List the current user's analysis reports",
)
async def read_analysis_reports(
    auth: CurrentAuthDep,
    db: DbSessionDep,
) -> AnalysisReportListResponse:
    return await list_analysis_reports(db, auth.user.id)


@router.post(
    "",
    response_model=AnalysisReportRead,
    status_code=status.HTTP_201_CREATED,
    summary="Generate a deterministic gap/fit analysis report for a project",
)
async def create_analysis_report_endpoint(
    payload: AnalysisReportCreate,
    auth: CsrfAuthDep,
    db: DbSessionDep,
) -> AnalysisReportRead:
    return await create_analysis_report(db, auth.user.id, payload)


@router.get(
    "/{report_id}",
    response_model=AnalysisReportRead,
    summary="Read an owned analysis report with evidence references",
)
async def read_analysis_report(
    report_id: UUID,
    auth: CurrentAuthDep,
    db: DbSessionDep,
) -> AnalysisReportRead:
    return await get_analysis_report(db, auth.user.id, report_id)


@router.delete(
    "/{report_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an owned analysis report",
)
async def remove_analysis_report(
    report_id: UUID,
    auth: CsrfAuthDep,
    db: DbSessionDep,
) -> Response:
    await delete_analysis_report(db, auth.user.id, report_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
