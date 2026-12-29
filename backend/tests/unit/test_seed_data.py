from app.db.seed_data import (
    BRANCHES,
    CATEGORIES,
    DOMAINS,
    SKILLS,
    validate_seed_data,
)


def test_seed_data_is_consistent() -> None:
    validate_seed_data()

    domain_slugs = {domain.slug for domain in DOMAINS}
    branch_slugs = {branch.slug for branch in BRANCHES}

    assert {"computer-science", "electronics-communication", "biomedical-life-sciences"} <= (
        branch_slugs
    )
    assert {"artificial-intelligence", "machine-learning", "cybersecurity"} <= domain_slugs
    assert {"research", "application", "benchmark"} <= {category.slug for category in CATEGORIES}
    assert {"python", "pytorch", "react", "docker"} <= {skill.slug for skill in SKILLS}
    for domain in DOMAINS:
        assert domain.name
        assert domain.description
    for category in CATEGORIES:
        assert category.name
        assert category.description
    for branch in BRANCHES:
        assert branch.domain_slugs
        assert branch.specializations
        for spec in branch.specializations:
            assert spec.domain_slugs
