"""Read services for the seeded canonical taxonomy."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import (
    DifficultyLevel,
    DurationBucket,
    HardwareLevel,
    SkillProficiency,
    StudyLevel,
)
from app.models.taxonomy import (
    AcademicBranch,
    BranchDomain,
    Category,
    Domain,
    Skill,
    Specialization,
)
from app.schemas.taxonomy import (
    BranchRead,
    CategoryRead,
    ConstraintOptions,
    DomainRead,
    SkillRead,
    SpecializationRead,
    TaxonomyResponse,
)


async def list_branches(db: AsyncSession) -> list[BranchRead]:
    branches = list(
        (
            await db.scalars(
                select(AcademicBranch).order_by(AcademicBranch.sort_order, AcademicBranch.name)
            )
        ).all()
    )
    if not branches:
        return []

    branch_ids = [branch.id for branch in branches]
    specializations = list(
        (
            await db.scalars(
                select(Specialization)
                .where(Specialization.branch_id.in_(branch_ids))
                .order_by(Specialization.sort_order, Specialization.name)
            )
        ).all()
    )
    domain_rows = (
        await db.execute(
            select(BranchDomain.branch_id, Domain)
            .join(Domain, Domain.id == BranchDomain.domain_id)
            .where(BranchDomain.branch_id.in_(branch_ids))
            .order_by(Domain.sort_order, Domain.name)
        )
    ).all()

    specs_by_branch: dict[UUID, list[SpecializationRead]] = {
        branch_id: [] for branch_id in branch_ids
    }
    for specialization in specializations:
        specs_by_branch[specialization.branch_id].append(
            SpecializationRead(
                id=specialization.id,
                slug=specialization.slug,
                name=specialization.name,
                description=specialization.description,
            )
        )

    domains_by_branch: dict[UUID, list[DomainRead]] = {branch_id: [] for branch_id in branch_ids}
    for branch_id, domain in domain_rows:
        domains_by_branch[branch_id].append(
            DomainRead(
                id=domain.id,
                slug=domain.slug,
                name=domain.name,
                description=domain.description,
            )
        )

    return [
        BranchRead(
            id=branch.id,
            slug=branch.slug,
            name=branch.name,
            description=branch.description,
            specializations=specs_by_branch[branch.id],
            domains=domains_by_branch[branch.id],
        )
        for branch in branches
    ]


async def _list_domains(db: AsyncSession) -> list[DomainRead]:
    domains = (await db.scalars(select(Domain).order_by(Domain.sort_order, Domain.name))).all()
    return [
        DomainRead(id=item.id, slug=item.slug, name=item.name, description=item.description)
        for item in domains
    ]


async def _list_categories(db: AsyncSession) -> list[CategoryRead]:
    categories = (
        await db.scalars(select(Category).order_by(Category.sort_order, Category.name))
    ).all()
    return [
        CategoryRead(id=item.id, slug=item.slug, name=item.name, description=item.description)
        for item in categories
    ]


async def _list_skills(db: AsyncSession) -> list[SkillRead]:
    skills = (await db.scalars(select(Skill).order_by(Skill.sort_order, Skill.name))).all()
    return [
        SkillRead(id=item.id, slug=item.slug, name=item.name, description=item.description)
        for item in skills
    ]


async def get_taxonomy(db: AsyncSession) -> TaxonomyResponse:
    return TaxonomyResponse(
        branches=await list_branches(db),
        domains=await _list_domains(db),
        categories=await _list_categories(db),
        skills=await _list_skills(db),
        constraint_options=ConstraintOptions(
            study_levels=list(StudyLevel),
            difficulty_levels=list(DifficultyLevel),
            duration_buckets=list(DurationBucket),
            hardware_levels=list(HardwareLevel),
            skill_proficiencies=list(SkillProficiency),
        ),
    )
