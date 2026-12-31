from fastapi import APIRouter

from app.api.v1.endpoints import (
    ai,
    analysis_reports,
    auth,
    comparisons,
    dashboard,
    health,
    jobs,
    profile,
    projects,
    roadmaps,
    saved_projects,
    search,
    taxonomy,
)

api_router = APIRouter()
api_router.include_router(health.router, tags=["system"])
api_router.include_router(auth.router)
api_router.include_router(taxonomy.router)
api_router.include_router(profile.router)
api_router.include_router(dashboard.router)
api_router.include_router(jobs.router)
api_router.include_router(search.router)
api_router.include_router(ai.router)
api_router.include_router(projects.router)
api_router.include_router(saved_projects.router)
api_router.include_router(comparisons.router)
api_router.include_router(analysis_reports.router)
api_router.include_router(roadmaps.router)
