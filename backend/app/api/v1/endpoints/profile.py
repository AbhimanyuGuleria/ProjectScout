"""Authenticated student profile, skills, and domain-interest endpoints."""

from fastapi import APIRouter

from app.api.deps import CsrfAuthDep, CurrentAuthDep, DbSessionDep
from app.schemas.profile import (
    DomainsResponse,
    ProfileUpdate,
    ReplaceDomainsRequest,
    ReplaceSkillsRequest,
    SkillsResponse,
    StudentProfileOverview,
)
from app.services.profile import (
    get_profile_overview,
    replace_user_domains,
    replace_user_skills,
    update_profile,
)

router = APIRouter(prefix="/me", tags=["profile"])


@router.get(
    "/profile",
    response_model=StudentProfileOverview,
    summary="Get the current user's profile, skills, and domain interests",
)
async def read_my_profile(auth: CurrentAuthDep, db: DbSessionDep) -> StudentProfileOverview:
    return await get_profile_overview(db, auth.user.id)


@router.put(
    "/profile",
    response_model=StudentProfileOverview,
    summary="Create or update the current user's student profile",
)
async def update_my_profile(
    payload: ProfileUpdate,
    auth: CsrfAuthDep,
    db: DbSessionDep,
) -> StudentProfileOverview:
    return await update_profile(db, auth.user.id, payload)


@router.put(
    "/skills",
    response_model=SkillsResponse,
    summary="Replace the current user's self-declared skills",
)
async def replace_my_skills(
    payload: ReplaceSkillsRequest,
    auth: CsrfAuthDep,
    db: DbSessionDep,
) -> SkillsResponse:
    skills = await replace_user_skills(db, auth.user.id, payload.skills)
    return SkillsResponse(skills=skills)


@router.put(
    "/domains",
    response_model=DomainsResponse,
    summary="Replace the current user's domain interests",
)
async def replace_my_domains(
    payload: ReplaceDomainsRequest,
    auth: CsrfAuthDep,
    db: DbSessionDep,
) -> DomainsResponse:
    domains = await replace_user_domains(db, auth.user.id, payload.domain_ids)
    return DomainsResponse(domains=domains)
