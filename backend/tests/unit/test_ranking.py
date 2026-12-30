"""Unit tests for deterministic ranking math, missing evidence, and explanations."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from app.core.config import DEFAULT_RANKING_WEIGHTS, RANKING_COMPONENT_KEYS
from app.models.enums import DifficultyLevel, DurationBucket, HardwareLevel
from app.services.ranking import (
    KeywordMatch,
    ProfilePreferences,
    ProjectRankingEvidence,
    RetrievalInputs,
    SourceQualityFacts,
    SourceRecordFacts,
    compute_source_quality,
    keyword_coverage,
    rank_project,
)

NOW = datetime(2026, 1, 1, tzinfo=UTC)
PROJECT_ID = UUID("00000000-0000-0000-0000-000000000001")
D1 = UUID("00000000-0000-0000-0000-0000000000a1")
D2 = UUID("00000000-0000-0000-0000-0000000000a2")
D3 = UUID("00000000-0000-0000-0000-0000000000a3")
S1 = UUID("00000000-0000-0000-0000-0000000000b1")
S2 = UUID("00000000-0000-0000-0000-0000000000b2")
C1 = UUID("00000000-0000-0000-0000-0000000000c1")


def make_source_facts(
    *,
    source_count: int = 1,
    completeness: float = 1.0,
    reliability: float = 0.9,
    recency: float | None = 0.9,
    age_days: int | None = 10,
) -> SourceQualityFacts:
    return SourceQualityFacts(
        source_count=source_count,
        sources=("github",) if source_count else (),
        completeness=completeness,
        reliability=reliability,
        recency=recency,
        age_days=age_days,
        newest_source_at=NOW - timedelta(days=age_days) if age_days is not None else None,
    )


def make_preferences(**overrides: object) -> ProfilePreferences:
    values: dict[str, object] = {
        "branch_domain_ids": frozenset({D1}),
        "has_branch": True,
        "interest_domain_ids": frozenset({D1}),
        "skill_ids": frozenset({S1}),
        "preferred_difficulty": DifficultyLevel.INTERMEDIATE,
        "available_duration": DurationBucket.ONE_TO_3_MONTHS,
        "available_hardware": HardwareLevel.GPU,
        "preferred_category_id": C1,
    }
    values.update(overrides)
    return ProfilePreferences(**values)  # type: ignore[arg-type]


def make_evidence(**overrides: object) -> ProjectRankingEvidence:
    values: dict[str, object] = {
        "project_id": PROJECT_ID,
        "domain_ids": frozenset({D1}),
        "technology_ids": frozenset({S1}),
        "category_ids": frozenset({C1}),
        "difficulty_level": DifficultyLevel.INTERMEDIATE,
        "estimated_duration": DurationBucket.ONE_TO_3_MONTHS,
        "hardware_level": HardwareLevel.BASIC,
        "source_facts": make_source_facts(),
    }
    values.update(overrides)
    return ProjectRankingEvidence(**values)  # type: ignore[arg-type]


def make_retrieval(
    *,
    semantic: float | None = 0.8,
    keyword: KeywordMatch | None = None,
) -> RetrievalInputs:
    return RetrievalInputs(
        semantic_similarity=semantic,
        keyword_match=keyword
        or KeywordMatch(
            score=0.6667,
            query_terms=("machine", "learning", "vision"),
            matched_terms=("machine", "learning"),
        ),
    )


def test_all_components_scored_contributions_sum_and_default_weights() -> None:
    ranked = rank_project(
        evidence=make_evidence(),
        preferences=make_preferences(),
        retrieval=make_retrieval(),
    )

    components = ranked.contributions["components"]
    assert list(components) == list(RANKING_COMPONENT_KEYS)
    assert all(component["status"] == "scored" for component in components.values())
    assert components["semantic"]["score"] == 0.8
    assert components["keyword"]["score"] == 0.6667
    assert components["branch"]["score"] == 1.0
    assert components["domain"]["score"] == 1.0
    assert components["technology"]["score"] == 1.0
    assert components["difficulty"]["score"] == 1.0
    assert components["duration"]["score"] == 1.0
    assert components["hardware"]["score"] == 1.0
    assert components["project_type"]["score"] == 1.0
    assert components["source_quality"]["score"] == pytest.approx(0.935)
    assert components["semantic"]["weight"] == pytest.approx(DEFAULT_RANKING_WEIGHTS["semantic"])
    assert components["semantic"]["active_weight"] == pytest.approx(
        DEFAULT_RANKING_WEIGHTS["semantic"]
    )
    assert ranked.contributions["active_weight_total"] == pytest.approx(1.0)
    assert sum(component["contribution"] for component in components.values()) == pytest.approx(
        ranked.final_score, abs=1e-5
    )
    assert 0.0 <= ranked.final_score <= 1.0
    assert ranked.contributions["missing_evidence"] == []
    assert ranked.contributions["no_preference"] == []
    assert "Strongest matches:" in ranked.explanation


def test_missing_preference_and_missing_evidence_are_excluded_and_renormalized() -> None:
    preferences = make_preferences(
        branch_domain_ids=frozenset(),
        has_branch=False,
        interest_domain_ids=frozenset(),
        preferred_difficulty=DifficultyLevel.BEGINNER,
        available_duration=None,
        available_hardware=None,
        preferred_category_id=None,
    )
    evidence = make_evidence(difficulty_level=None)
    keyword = KeywordMatch(score=1.0, query_terms=("vision",), matched_terms=("vision",))
    ranked = rank_project(
        evidence=evidence,
        preferences=preferences,
        retrieval=make_retrieval(semantic=None, keyword=keyword),
    )

    components = ranked.contributions["components"]
    assert components["semantic"]["status"] == "missing_evidence"
    assert components["semantic"]["score"] is None
    assert components["semantic"]["active_weight"] == 0.0
    assert components["branch"]["status"] == "no_preference"
    assert components["domain"]["status"] == "no_preference"
    assert components["difficulty"]["status"] == "missing_evidence"
    assert components["duration"]["status"] == "no_preference"
    assert components["hardware"]["status"] == "no_preference"
    assert components["project_type"]["status"] == "no_preference"
    scored = [key for key, component in components.items() if component["status"] == "scored"]
    assert scored == ["keyword", "technology", "source_quality"]
    assert ranked.contributions["active_weight_total"] == pytest.approx(1.0)
    active_weight_sum = sum(components[key]["active_weight"] for key in scored)
    assert active_weight_sum == pytest.approx(1.0)
    assert (
        sum(components[key]["active_weight"] for key in RANKING_COMPONENT_KEYS if key not in scored)
        == 0.0
    )
    assert ranked.contributions["missing_evidence"] == ["semantic", "difficulty"]
    assert ranked.contributions["no_preference"] == [
        "branch",
        "domain",
        "duration",
        "hardware",
        "project_type",
    ]
    assert ranked.final_score == pytest.approx(
        round(
            (0.08 / 0.29) * 1.0 + (0.14 / 0.29) * 1.0 + (0.07 / 0.29) * 0.935,
            6,
        ),
        abs=1e-5,
    )
    assert "Semantic similarity was unavailable" in ranked.explanation
    assert "Missing project evidence for: Difficulty fit." in ranked.explanation
    assert "Not scored because no preference was set:" in ranked.explanation


@pytest.mark.parametrize(
    ("preferred", "project_value", "expected"),
    [
        (DifficultyLevel.BEGINNER, DifficultyLevel.BEGINNER, 1.0),
        (DifficultyLevel.BEGINNER, DifficultyLevel.INTERMEDIATE, 0.5),
        (DifficultyLevel.BEGINNER, DifficultyLevel.ADVANCED, 0.0),
        (DifficultyLevel.ADVANCED, DifficultyLevel.INTERMEDIATE, 0.5),
    ],
)
def test_difficulty_fit_ordinal_agreement(
    preferred: DifficultyLevel,
    project_value: DifficultyLevel,
    expected: float,
) -> None:
    ranked = rank_project(
        evidence=make_evidence(difficulty_level=project_value),
        preferences=make_preferences(preferred_difficulty=preferred),
        retrieval=make_retrieval(),
    )
    assert ranked.contributions["components"]["difficulty"]["score"] == expected


@pytest.mark.parametrize(
    ("available", "needed", "expected"),
    [
        (HardwareLevel.NONE, HardwareLevel.NONE, 1.0),
        (HardwareLevel.GPU, HardwareLevel.BASIC, 1.0),
        (HardwareLevel.BASIC, HardwareLevel.GPU, pytest.approx(0.6667)),
        (HardwareLevel.NONE, HardwareLevel.GPU, pytest.approx(0.3333)),
        (HardwareLevel.NONE, HardwareLevel.SPECIALIZED, 0.0),
    ],
)
def test_hardware_fit_compatibility(
    available: HardwareLevel,
    needed: HardwareLevel,
    expected: float,
) -> None:
    ranked = rank_project(
        evidence=make_evidence(hardware_level=needed),
        preferences=make_preferences(available_hardware=available),
        retrieval=make_retrieval(),
    )
    assert ranked.contributions["components"]["hardware"]["score"] == expected


def test_domain_technology_and_branch_scores_use_documented_denominators() -> None:
    preferences = make_preferences(
        branch_domain_ids=frozenset({D1, D2}),
        interest_domain_ids=frozenset({D1, D2}),
        skill_ids=frozenset({S1, S2}),
    )
    evidence = make_evidence(
        domain_ids=frozenset({D1, D2, D3}),
        technology_ids=frozenset({S1}),
    )
    ranked = rank_project(
        evidence=evidence,
        preferences=preferences,
        retrieval=make_retrieval(),
    )
    components = ranked.contributions["components"]
    assert components["branch"]["score"] == pytest.approx(0.6667)
    assert components["domain"]["score"] == 1.0
    assert components["technology"]["score"] == 1.0

    partial_domain = rank_project(
        evidence=make_evidence(domain_ids=frozenset({D1, D3})),
        preferences=make_preferences(interest_domain_ids=frozenset({D1, D2})),
        retrieval=make_retrieval(),
    )
    assert partial_domain.contributions["components"]["domain"]["score"] == 0.5

    partial_skill = rank_project(
        evidence=make_evidence(technology_ids=frozenset({S1, S2})),
        preferences=make_preferences(skill_ids=frozenset({S1})),
        retrieval=make_retrieval(),
    )
    assert partial_skill.contributions["components"]["technology"]["score"] == 0.5


def test_project_type_is_binary_match_and_missing_tags_are_marked() -> None:
    ranked = rank_project(
        evidence=make_evidence(category_ids=frozenset()),
        preferences=make_preferences(),
        retrieval=make_retrieval(),
    )
    assert ranked.contributions["components"]["project_type"]["status"] == "missing_evidence"

    mismatch = rank_project(
        evidence=make_evidence(category_ids=frozenset({D1})),
        preferences=make_preferences(preferred_category_id=C1),
        retrieval=make_retrieval(),
    )
    assert mismatch.contributions["components"]["project_type"]["score"] == 0.0


def test_no_sources_marks_source_quality_missing_evidence() -> None:
    ranked = rank_project(
        evidence=make_evidence(source_facts=make_source_facts(source_count=0)),
        preferences=make_preferences(),
        retrieval=make_retrieval(),
    )
    assert ranked.contributions["components"]["source_quality"]["status"] == "missing_evidence"
    assert ranked.contributions["components"]["source_quality"]["score"] is None
    assert "No stored source records were available" in ranked.explanation
    assert ranked.contributions["source_facts"]["source_count"] == 0


def test_keyword_coverage_handles_stopwords_duplicates_and_punctuation() -> None:
    match = keyword_coverage(
        "Machine-learning FOR machine vision!",
        "Machine learning and vision models.",
    )
    assert match.query_terms == ("machine", "learning", "vision")
    assert match.matched_terms == ("machine", "learning", "vision")
    assert match.score == 1.0

    stopword_only = keyword_coverage("the and of", "the theory of things")
    assert stopword_only.query_terms == ("the", "and", "of")
    assert stopword_only.matched_terms == ("the", "of")
    assert stopword_only.score == pytest.approx(0.6667)

    punctuation_only = keyword_coverage("!!!", "anything")
    assert punctuation_only.query_terms == ()
    assert punctuation_only.score == 0.0


def test_compute_source_quality_tiers_completeness_and_recency() -> None:
    sources = [
        SourceRecordFacts(
            source="github",
            has_url=True,
            has_attribution=True,
            retrieved_at=NOW - timedelta(days=5),
            source_updated_at=NOW - timedelta(days=10),
            source_created_at=NOW - timedelta(days=100),
        ),
        SourceRecordFacts(
            source="arxiv",
            has_url=True,
            has_attribution=False,
            retrieved_at=NOW - timedelta(days=3),
            source_updated_at=None,
            source_created_at=NOW - timedelta(days=20),
        ),
    ]
    facts = compute_source_quality(
        sources,
        project_published_at=NOW - timedelta(days=30),
        now=NOW,
        freshness_horizon_days=100,
    )
    assert facts.source_count == 2
    assert facts.sources == ("arxiv", "github")
    assert facts.completeness == pytest.approx((1.0 + 0.7) / 2.0)
    assert facts.reliability == 1.0
    assert facts.newest_source_at == NOW - timedelta(days=10)
    assert facts.age_days == 10
    assert facts.recency == pytest.approx(0.9)

    retrieved_only = compute_source_quality(
        [
            SourceRecordFacts(
                source="huggingface",
                has_url=True,
                has_attribution=False,
                retrieved_at=NOW - timedelta(days=4),
                source_updated_at=None,
                source_created_at=None,
            )
        ],
        now=NOW,
        freshness_horizon_days=100,
    )
    assert retrieved_only.age_days == 4
    assert retrieved_only.recency == pytest.approx(0.96)
    assert retrieved_only.reliability == 0.85
    assert retrieved_only.completeness == pytest.approx(0.7)

    future = compute_source_quality(
        [
            SourceRecordFacts(
                source="github",
                has_url=True,
                has_attribution=True,
                retrieved_at=NOW + timedelta(days=1),
                source_updated_at=NOW + timedelta(days=2),
                source_created_at=None,
            )
        ],
        now=NOW,
        freshness_horizon_days=100,
    )
    assert future.age_days == 0
    assert future.recency == 1.0

    empty = compute_source_quality([], now=NOW, freshness_horizon_days=100)
    assert empty.source_count == 0
    assert empty.recency is None
    assert empty.age_days is None


def test_compute_source_quality_rejects_non_positive_horizon() -> None:
    with pytest.raises(ValueError):
        compute_source_quality([], now=NOW, freshness_horizon_days=0)


def test_explanation_is_deterministic_with_weak_fits_and_source_age() -> None:
    evidence = make_evidence(
        difficulty_level=DifficultyLevel.ADVANCED,
        source_facts=make_source_facts(age_days=10, completeness=0.8),
    )
    preferences = make_preferences(preferred_difficulty=DifficultyLevel.BEGINNER)
    retrieval = make_retrieval(
        keyword=KeywordMatch(
            score=0.4,
            query_terms=("machine", "vision"),
            matched_terms=("machine",),
        )
    )
    first = rank_project(evidence=evidence, preferences=preferences, retrieval=retrieval)
    second = rank_project(evidence=evidence, preferences=preferences, retrieval=retrieval)
    assert first == second
    assert "Strongest matches:" in first.explanation
    assert "Lower fit: Difficulty fit (score 0.00) and Keyword match (score 0.40)." in (
        first.explanation
    )
    assert "Keyword match covered 1 of 2 query terms: machine." in first.explanation
    assert "Newest stored source information is 10 day(s) old" in first.explanation


def test_zero_weights_do_not_divide_by_zero_or_exceed_bounds() -> None:
    zero_weights = {key: 0.0 for key in RANKING_COMPONENT_KEYS}
    ranked = rank_project(
        evidence=make_evidence(),
        preferences=make_preferences(),
        retrieval=make_retrieval(),
        weights=zero_weights,
    )
    assert ranked.final_score == 0.0
    assert ranked.contributions["active_weight_total"] == 0.0
    assert all(
        component["contribution"] == 0.0
        for component in ranked.contributions["components"].values()
    )
    assert "No scored component had a positive contribution" in ranked.explanation


def test_partial_weights_fall_back_to_defaults_for_missing_components() -> None:
    ranked = rank_project(
        evidence=make_evidence(),
        preferences=make_preferences(),
        retrieval=make_retrieval(),
        weights={"semantic": 0.0, "unknown": 1.0},
    )
    components = ranked.contributions["components"]
    assert components["semantic"]["weight"] == 0.0
    assert components["keyword"]["weight"] == pytest.approx(DEFAULT_RANKING_WEIGHTS["keyword"])
    scored_weight_total = sum(
        component["weight"] for component in components.values() if component["status"] == "scored"
    )
    # The zeroed semantic weight is excluded from the scored weight total.
    assert scored_weight_total == pytest.approx(1.0 - DEFAULT_RANKING_WEIGHTS["semantic"])
    assert components["semantic"]["active_weight"] == 0.0
    assert ranked.final_score < 1.0
