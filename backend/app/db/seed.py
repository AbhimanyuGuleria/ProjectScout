"""Idempotent taxonomy seeding.

Run with ``python -m app.cli seed-taxonomy`` after ``alembic upgrade head``.
Re-running updates names, descriptions, and ordering while preserving IDs so
existing profile selections remain valid.
"""

from dataclasses import asdict, dataclass
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.seed_data import (
    BRANCHES,
    CATEGORIES,
    DOMAINS,
    SKILLS,
    TermSeed,
    validate_seed_data,
)
from app.models.taxonomy import (
    AcademicBranch,
    BranchDomain,
    Category,
    Domain,
    Skill,
    Specialization,
    SpecializationDomain,
)


@dataclass(frozen=True, slots=True)
class SeedSummary:
    branches: int
    specializations: int
    domains: int
    categories: int
    skills: int
    branch_domains: int
    specialization_domains: int

    def as_dict(self) -> dict[str, int]:
        return asdict(self)


async def _upsert_terms(
    db: AsyncSession,
    model: type[Domain] | type[Category] | type[Skill],
    terms: tuple[TermSeed, ...],
) -> dict[str, UUID]:
    for sort_order, term in enumerate(terms):
        statement = pg_insert(model).values(
            slug=term.slug,
            name=term.name,
            description=term.description,
            sort_order=sort_order,
        )
        statement = statement.on_conflict_do_update(
            index_elements=[model.slug],
            set_={
                "name": statement.excluded.name,
                "description": statement.excluded.description,
                "sort_order": statement.excluded.sort_order,
                "updated_at": func.now(),
            },
        )
        await db.execute(statement)

    rows = (await db.execute(select(model.slug, model.id))).all()
    return {slug: term_id for slug, term_id in rows}


async def _insert_missing(
    db: AsyncSession,
    model: type[BranchDomain] | type[SpecializationDomain],
    rows: list[dict[str, UUID]],
) -> None:
    if not rows:
        return
    statement = pg_insert(model).values(rows).on_conflict_do_nothing()
    await db.execute(statement)


async def seed_taxonomy(db: AsyncSession) -> SeedSummary:
    """Upsert all canonical taxonomy terms and mappings, then commit."""

    validate_seed_data()

    domain_ids = await _upsert_terms(db, Domain, DOMAINS)
    await _upsert_terms(db, Category, CATEGORIES)
    await _upsert_terms(db, Skill, SKILLS)

    # Branches are upserted one by one because specializations depend on branch IDs.
    branch_domain_rows: list[dict[str, UUID]] = []
    specialization_domain_rows: list[dict[str, UUID]] = []
    specialization_count = 0

    for sort_order, branch_seed in enumerate(BRANCHES):
        branch_insert = pg_insert(AcademicBranch).values(
            slug=branch_seed.slug,
            name=branch_seed.name,
            description=branch_seed.description,
            sort_order=sort_order,
        )
        branch_upsert = branch_insert.on_conflict_do_update(
            index_elements=[AcademicBranch.slug],
            set_={
                "name": branch_insert.excluded.name,
                "description": branch_insert.excluded.description,
                "sort_order": branch_insert.excluded.sort_order,
                "updated_at": func.now(),
            },
        ).returning(AcademicBranch.id)
        branch_id: UUID = (await db.execute(branch_upsert)).scalar_one()

        branch_domain_rows.extend(
            {"branch_id": branch_id, "domain_id": domain_ids[domain_slug]}
            for domain_slug in branch_seed.domain_slugs
        )

        for spec_order, spec_seed in enumerate(branch_seed.specializations):
            spec_insert = pg_insert(Specialization).values(
                branch_id=branch_id,
                slug=spec_seed.slug,
                name=spec_seed.name,
                description=spec_seed.description,
                sort_order=spec_order,
            )
            spec_upsert = spec_insert.on_conflict_do_update(
                index_elements=[Specialization.branch_id, Specialization.slug],
                set_={
                    "name": spec_insert.excluded.name,
                    "description": spec_insert.excluded.description,
                    "sort_order": spec_insert.excluded.sort_order,
                    "updated_at": func.now(),
                },
            ).returning(Specialization.id)
            specialization_id: UUID = (await db.execute(spec_upsert)).scalar_one()
            specialization_count += 1

            specialization_domain_rows.extend(
                {
                    "specialization_id": specialization_id,
                    "domain_id": domain_ids[domain_slug],
                }
                for domain_slug in spec_seed.domain_slugs
            )

    await _insert_missing(db, BranchDomain, branch_domain_rows)
    await _insert_missing(db, SpecializationDomain, specialization_domain_rows)
    await db.commit()

    return SeedSummary(
        branches=len(BRANCHES),
        specializations=specialization_count,
        domains=len(DOMAINS),
        categories=len(CATEGORIES),
        skills=len(SKILLS),
        branch_domains=len(branch_domain_rows),
        specialization_domains=len(specialization_domain_rows),
    )
