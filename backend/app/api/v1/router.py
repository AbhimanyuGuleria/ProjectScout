from fastapi import APIRouter

from app.api.v1.endpoints import auth, health, profile, taxonomy

api_router = APIRouter()
api_router.include_router(health.router, tags=["system"])
api_router.include_router(auth.router)
api_router.include_router(taxonomy.router)
api_router.include_router(profile.router)
