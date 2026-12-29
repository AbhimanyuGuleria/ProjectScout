"""Student profile, skill selection, and domain-interest services."""

from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.identity import StudentProfile, UserDomain, UserSkill
from app.models.taxonomy import (
    AcademicBranch,
    Category,
    Domain,
    Skill,
    Specialization,
)
from app.schemas.profile import (
    ProfileRead,
    ProfileUpdate,
    SkillSelection,
    StudentProfileOverview,
    UserSkillRead,
)
from app.schemas.taxonomy import DomainRead, SkillRead

_PROFILE_FIELDS = (
    "academic_branch_id",
    "specialization_id",
    "study_level",
    "learning_goals",
    "preferred_difficulty",
    "available_duration",
    "available_hardware",
    "preferred_category_id",
    "weekly_hours",
)


def _validation_error(field: str, message: str) -> AppError:
    return AppError(
        code="VALIDATION_ERROR",
        message="Request validation failed.",
        status_code=422,
        details=[{"location": ["body", field], "message": message, "type": "value_error"}],
    )


def _skill_read(skill: Skill) -> SkillRead:
    return SkillRead(
        id=skill.id,
        slug=skill.slug,
        name=skill.name,
        description=skill.description,
    )


def _domain_read(domain: Domain) -> DomainRead:
    return DomainRead(
        id=domain.id,
        slug=domain.slug,
        name=domain.name,
        description=domain.description,
    )


async def _load_user_skills(db: AsyncSession, user_id: UUID) -> list[UserSkillRead]:
    rows = (
        await db.execute(
            select(UserSkill, Skill)
            .join(Skill, Skill.id == UserSkill.skill_id)
            .where(UserSkill.user_id == user_id)
            .order_by(Skill.sort_order, Skill.name)
        )
    ).all()
    return [
        UserSkillRead(
            skill_id=skill.id,
            skill=_skill_read(skill),
            proficiency=user_skill.proficiency,
        )
        for user_skill, skill in rows
    ]


async def _load_user_domains(db: AsyncSession, user_id: UUID) -> list[DomainRead]:
    domains = (
        await db.scalars(
            select(Domain)
            .join(UserDomain, UserDomain.domain_id == Domain.id)
            .where(UserDomain.user_id == user_id)
            .order_by(Domain.sort_order, Domain.name)
        )
    ).all()
    return [_domain_read(domain) for domain in domains]


async def get_profile_overview(db: AsyncSession, user_id: UUID) -> StudentProfileOverview:
    profile = await db.scalar(select(StudentProfile).where(StudentProfile.user_id == user_id))
    return StudentProfileOverview(
        profile=ProfileRead.model_validate(profile) if profile is not None else None,
        skills=await _load_user_skills(db, user_id),
        domains=await _load_user_domains(db, user_id),
    )


async def update_profile(
    db: AsyncSession,
    user_id: UUID,
    update: ProfileUpdate,
) -> StudentProfileOverview:
    profile = await db.scalar(select(StudentProfile).where(StudentProfile.user_id == user_id))
    is_new = profile is None
    if profile is None:
        profile = StudentProfile(user_id=user_id)

    supplied_fields = update.model_fields_set
    for field in _PROFILE_FIELDS:
        if field in supplied_fields:
            setattr(profile, field, getattr(update, field))

    # Changing branch without naming a specialization clears one that no longer
    # belongs to the selected branch, instead of leaving the profile invalid.
    if (
        "academic_branch_id" in supplied_fields
        and "specialization_id" not in supplied_fields
        and profile.specialization_id is not None
    ):
        current_specialization = await db.get(Specialization, profile.specialization_id)
        if (
            current_specialization is None
            or current_specialization.branch_id != profile.academic_branch_id
        ):
            profile.specialization_id = None

    if profile.academic_branch_id is not None:
        branch = await db.get(AcademicBranch, profile.academic_branch_id)
        if branch is None:
            raise _validation_error("academic_branch_id", "Unknown academic branch.")

    if profile.specialization_id is not None:
        specialization = await db.get(Specialization, profile.specialization_id)
        if specialization is None:
            raise _validation_error("specialization_id", "Unknown specialization.")
        if profile.academic_branch_id is None:
            raise _validation_error(
                "specialization_id",
                "Select an academic branch before selecting a specialization.",
            )
        if specialization.branch_id != profile.academic_branch_id:
            raise _validation_error(
                "specialization_id",
                "Specialization does not belong to the selected academic branch.",
            )

    if profile.preferred_category_id is not None:
        category = await db.get(Category, profile.preferred_category_id)
        if category is None:
            raise _validation_error("preferred_category_id", "Unknown project category.")

    if is_new:
        db.add(profile)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise AppError(
            code="CONFLICT",
            message="The profile was modified by another request. Please retry.",
            status_code=409,
        ) from None

    await db.refresh(profile)
    return await get_profile_overview(db, user_id)


async def replace_user_skills(
    db: AsyncSession,
    user_id: UUID,
    selections: list[SkillSelection],
) -> list[UserSkillRead]:
    requested_ids = [selection.skill_id for selection in selections]
    if requested_ids:
        existing = set(
            (await db.scalars(select(Skill.id).where(Skill.id.in_(requested_ids)))).all()
        )
        if any(skill_id not in existing for skill_id in requested_ids):
            raise _validation_error("skills", "One or more selected skills do not exist.")

    await db.execute(delete(UserSkill).where(UserSkill.user_id == user_id))
    db.add_all(
        [
            UserSkill(
                user_id=user_id,
                skill_id=selection.skill_id,
                proficiency=selection.proficiency,
            )
            for selection in selections
        ]
    )
    await db.commit()
    return await _load_user_skills(db, user_id)


async def replace_user_domains(
    db: AsyncSession,
    user_id: UUID,
    domain_ids: list[UUID],
) -> list[DomainRead]:
    if domain_ids:
        existing = set((await db.scalars(select(Domain.id).where(Domain.id.in_(domain_ids)))).all())
        if any(domain_id not in existing for domain_id in domain_ids):
            raise _validation_error("domain_ids", "One or more selected domains do not exist.")

    await db.execute(delete(UserDomain).where(UserDomain.user_id == user_id))
    db.add_all([UserDomain(user_id=user_id, domain_id=domain_id) for domain_id in domain_ids])
    await db.commit()
    return await _load_user_domains(db, user_id)
