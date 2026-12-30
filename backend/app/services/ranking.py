"""Deterministic ten-component weighted ranker and explanation templates.

The ranker is a pure function over normalized preference and project evidence.
It never invents missing evidence: components without a stated preference are
marked ``no_preference`` and components without project evidence are marked
``missing_evidence``; both are excluded before weights are renormalized.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from app.core.config import DEFAULT_RANKING_WEIGHTS, RANKING_COMPONENT_KEYS
from app.models.enums import DifficultyLevel, DurationBucket, HardwareLevel

ComponentStatus = Literal["scored", "no_preference", "missing_evidence"]

COMPONENT_LABELS: dict[str, str] = {
    "semantic": "Semantic similarity",
    "keyword": "Keyword match",
    "branch": "Academic branch fit",
    "domain": "Domain fit",
    "technology": "Technology fit",
    "difficulty": "Difficulty fit",
    "duration": "Duration fit",
    "hardware": "Hardware fit",
    "project_type": "Project type fit",
    "source_quality": "Source quality and freshness",
}

_DIFFICULTY_RANK: dict[DifficultyLevel, int] = {
    DifficultyLevel.BEGINNER: 0,
    DifficultyLevel.INTERMEDIATE: 1,
    DifficultyLevel.ADVANCED: 2,
}
_DURATION_RANK: dict[DurationBucket, int] = {
    DurationBucket.UP_TO_1_MONTH: 0,
    DurationBucket.ONE_TO_3_MONTHS: 1,
    DurationBucket.THREE_PLUS_MONTHS: 2,
}
_HARDWARE_RANK: dict[HardwareLevel, int] = {
    HardwareLevel.NONE: 0,
    HardwareLevel.BASIC: 1,
    HardwareLevel.GPU: 2,
    HardwareLevel.SPECIALIZED: 3,
}
_SOURCE_RELIABILITY: dict[str, float] = {
    "arxiv": 1.0,
    "github": 0.9,
    "huggingface": 0.85,
}
_UNKNOWN_SOURCE_RELIABILITY = 0.5

# Within the source-quality component, completeness, reliability, and recency
# are combined with these fixed sub-weights (renormalized if recency is unknown).
_SOURCE_COMPLETENESS_WEIGHT = 0.35
_SOURCE_RELIABILITY_WEIGHT = 0.25
_SOURCE_RECENCY_WEIGHT = 0.40

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "but",
        "by",
        "for",
        "from",
        "how",
        "i",
        "in",
        "into",
        "is",
        "it",
        "of",
        "on",
        "or",
        "that",
        "the",
        "their",
        "this",
        "to",
        "with",
        "without",
    }
)


def _clamp01(value: float) -> float:
    if math.isnan(value):
        return 0.0
    return max(0.0, min(1.0, value))


def tokenize(text: str) -> list[str]:
    """Lowercase alphanumeric tokens in source order."""
    return _TOKEN_RE.findall(text.casefold())


@dataclass(frozen=True, slots=True)
class KeywordMatch:
    score: float
    query_terms: tuple[str, ...]
    matched_terms: tuple[str, ...]


def keyword_coverage(query_text: str, document_text: str) -> KeywordMatch:
    """Compute deterministic query-term coverage for the keyword component."""
    raw_terms = tokenize(query_text)
    seen: set[str] = set()
    all_terms: list[str] = []
    for term in raw_terms:
        if term not in seen:
            seen.add(term)
            all_terms.append(term)
    if not all_terms:
        return KeywordMatch(score=0.0, query_terms=(), matched_terms=())
    informative = [term for term in all_terms if term not in _STOPWORDS]
    query_terms = tuple(informative or all_terms)
    document_terms = set(tokenize(document_text))
    matched = tuple(term for term in query_terms if term in document_terms)
    return KeywordMatch(
        score=round(len(matched) / len(query_terms), 4),
        query_terms=query_terms,
        matched_terms=matched,
    )


@dataclass(frozen=True, slots=True)
class ProfilePreferences:
    branch_domain_ids: frozenset[UUID]
    has_branch: bool
    interest_domain_ids: frozenset[UUID]
    skill_ids: frozenset[UUID]
    preferred_difficulty: DifficultyLevel | None
    available_duration: DurationBucket | None
    available_hardware: HardwareLevel | None
    preferred_category_id: UUID | None


@dataclass(frozen=True, slots=True)
class SourceRecordFacts:
    source: str
    has_url: bool
    has_attribution: bool
    retrieved_at: datetime | None
    source_updated_at: datetime | None
    source_created_at: datetime | None


@dataclass(frozen=True, slots=True)
class SourceQualityFacts:
    source_count: int
    sources: tuple[str, ...]
    completeness: float
    reliability: float
    recency: float | None
    age_days: int | None
    newest_source_at: datetime | None


@dataclass(frozen=True, slots=True)
class ProjectRankingEvidence:
    project_id: UUID
    domain_ids: frozenset[UUID]
    technology_ids: frozenset[UUID]
    category_ids: frozenset[UUID]
    difficulty_level: DifficultyLevel | None
    estimated_duration: DurationBucket | None
    hardware_level: HardwareLevel | None
    source_facts: SourceQualityFacts


@dataclass(frozen=True, slots=True)
class RetrievalInputs:
    semantic_similarity: float | None
    keyword_match: KeywordMatch


@dataclass(frozen=True, slots=True)
class RankedProject:
    project_id: UUID
    final_score: float
    contributions: dict[str, Any]
    explanation: str


def _normalize_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def compute_source_quality(
    sources: Sequence[SourceRecordFacts],
    *,
    project_source_updated_at: datetime | None = None,
    project_published_at: datetime | None = None,
    now: datetime | None = None,
    freshness_horizon_days: int,
) -> SourceQualityFacts:
    """Summarize provenance completeness, source tier, and recency facts."""
    current = _normalize_datetime(now or datetime.now(UTC))
    if freshness_horizon_days <= 0:
        raise ValueError("freshness_horizon_days must be positive")
    if not sources:
        return SourceQualityFacts(
            source_count=0,
            sources=(),
            completeness=0.0,
            reliability=0.0,
            recency=None,
            age_days=None,
            newest_source_at=None,
        )

    completeness_values: list[float] = []
    reliability_values: list[float] = []
    timestamps: list[datetime] = []
    if project_source_updated_at is not None:
        timestamps.append(_normalize_datetime(project_source_updated_at))
    if project_published_at is not None:
        timestamps.append(_normalize_datetime(project_published_at))
    retrieved_timestamps: list[datetime] = []
    source_names: list[str] = []
    for source in sources:
        source_name = source.source.casefold()
        source_names.append(source_name)
        completeness_values.append(
            (0.4 if source.has_url else 0.0)
            + (0.3 if source.has_attribution else 0.0)
            + (0.3 if source.retrieved_at is not None else 0.0)
        )
        reliability_values.append(_SOURCE_RELIABILITY.get(source_name, _UNKNOWN_SOURCE_RELIABILITY))
        for value in (source.source_updated_at, source.source_created_at):
            if value is not None:
                timestamps.append(_normalize_datetime(value))
        if source.retrieved_at is not None:
            retrieved_timestamps.append(_normalize_datetime(source.retrieved_at))

    completeness = round(sum(completeness_values) / len(completeness_values), 4)
    reliability = round(max(reliability_values), 4)
    if not timestamps:
        timestamps = retrieved_timestamps
    if timestamps:
        newest = max(timestamps)
        age_seconds = max(0.0, (current - newest).total_seconds())
        age_days = int(age_seconds // 86400)
        recency: float | None = round(
            max(0.0, 1.0 - age_days / freshness_horizon_days),
            4,
        )
    else:
        newest = None
        age_days = None
        recency = None
    return SourceQualityFacts(
        source_count=len(sources),
        sources=tuple(sorted(set(source_names))),
        completeness=completeness,
        reliability=reliability,
        recency=recency,
        age_days=age_days,
        newest_source_at=newest,
    )


def _component(
    status: ComponentStatus,
    *,
    score: float | None = None,
) -> tuple[ComponentStatus, float | None]:
    if status == "scored":
        if score is None:
            raise ValueError("scored components require a numeric score")
        return status, round(_clamp01(score), 4)
    return status, None


def _source_quality_score(facts: SourceQualityFacts) -> float:
    if facts.recency is None:
        available_weight = _SOURCE_COMPLETENESS_WEIGHT + _SOURCE_RELIABILITY_WEIGHT
        return (
            _SOURCE_COMPLETENESS_WEIGHT * facts.completeness
            + _SOURCE_RELIABILITY_WEIGHT * facts.reliability
        ) / available_weight
    return (
        _SOURCE_COMPLETENESS_WEIGHT * facts.completeness
        + _SOURCE_RELIABILITY_WEIGHT * facts.reliability
        + _SOURCE_RECENCY_WEIGHT * facts.recency
    )


def resolve_weights(weights: Mapping[str, float] | None) -> dict[str, float]:
    """Merge configured overrides onto defaults for every known component."""
    resolved = dict(DEFAULT_RANKING_WEIGHTS)
    if weights:
        for key, raw_value in weights.items():
            if key in RANKING_COMPONENT_KEYS:
                resolved[key] = float(raw_value)
    return resolved


def _evaluate_components(
    *,
    evidence: ProjectRankingEvidence,
    preferences: ProfilePreferences,
    retrieval: RetrievalInputs,
) -> dict[str, tuple[ComponentStatus, float | None]]:
    evaluated: dict[str, tuple[ComponentStatus, float | None]] = {}

    if retrieval.semantic_similarity is None:
        evaluated["semantic"] = _component("missing_evidence")
    else:
        evaluated["semantic"] = _component("scored", score=retrieval.semantic_similarity)

    if not retrieval.keyword_match.query_terms:
        evaluated["keyword"] = _component("missing_evidence")
    else:
        evaluated["keyword"] = _component("scored", score=retrieval.keyword_match.score)

    if not preferences.has_branch:
        evaluated["branch"] = _component("no_preference")
    elif not preferences.branch_domain_ids or not evidence.domain_ids:
        evaluated["branch"] = _component("missing_evidence")
    else:
        matched = len(preferences.branch_domain_ids & evidence.domain_ids)
        evaluated["branch"] = _component("scored", score=matched / len(evidence.domain_ids))

    if not preferences.interest_domain_ids:
        evaluated["domain"] = _component("no_preference")
    elif not evidence.domain_ids:
        evaluated["domain"] = _component("missing_evidence")
    else:
        matched = len(preferences.interest_domain_ids & evidence.domain_ids)
        evaluated["domain"] = _component(
            "scored", score=matched / len(preferences.interest_domain_ids)
        )

    if not preferences.skill_ids:
        evaluated["technology"] = _component("no_preference")
    elif not evidence.technology_ids:
        evaluated["technology"] = _component("missing_evidence")
    else:
        matched = len(preferences.skill_ids & evidence.technology_ids)
        evaluated["technology"] = _component("scored", score=matched / len(evidence.technology_ids))

    if preferences.preferred_difficulty is None:
        evaluated["difficulty"] = _component("no_preference")
    elif evidence.difficulty_level is None:
        evaluated["difficulty"] = _component("missing_evidence")
    else:
        distance = abs(
            _DIFFICULTY_RANK[preferences.preferred_difficulty]
            - _DIFFICULTY_RANK[evidence.difficulty_level]
        )
        evaluated["difficulty"] = _component("scored", score=1.0 - distance / 2.0)

    if preferences.available_duration is None:
        evaluated["duration"] = _component("no_preference")
    elif evidence.estimated_duration is None:
        evaluated["duration"] = _component("missing_evidence")
    else:
        distance = abs(
            _DURATION_RANK[preferences.available_duration]
            - _DURATION_RANK[evidence.estimated_duration]
        )
        evaluated["duration"] = _component("scored", score=1.0 - distance / 2.0)

    if preferences.available_hardware is None:
        evaluated["hardware"] = _component("no_preference")
    elif evidence.hardware_level is None:
        evaluated["hardware"] = _component("missing_evidence")
    else:
        available = _HARDWARE_RANK[preferences.available_hardware]
        required = _HARDWARE_RANK[evidence.hardware_level]
        score = 1.0 if required <= available else 1.0 - (required - available) / 3.0
        evaluated["hardware"] = _component("scored", score=score)

    if preferences.preferred_category_id is None:
        evaluated["project_type"] = _component("no_preference")
    elif not evidence.category_ids:
        evaluated["project_type"] = _component("missing_evidence")
    else:
        score = 1.0 if preferences.preferred_category_id in evidence.category_ids else 0.0
        evaluated["project_type"] = _component("scored", score=score)

    if evidence.source_facts.source_count <= 0:
        evaluated["source_quality"] = _component("missing_evidence")
    else:
        evaluated["source_quality"] = _component(
            "scored", score=_source_quality_score(evidence.source_facts)
        )

    return evaluated


def _source_facts_payload(facts: SourceQualityFacts) -> dict[str, Any]:
    return {
        "source_count": facts.source_count,
        "sources": list(facts.sources),
        "completeness": facts.completeness,
        "reliability": facts.reliability,
        "recency": facts.recency,
        "age_days": facts.age_days,
        "newest_source_at": (
            facts.newest_source_at.astimezone(UTC).isoformat()
            if facts.newest_source_at is not None
            else None
        ),
    }


def _build_explanation(
    *,
    components: Mapping[str, Mapping[str, Any]],
    keyword_match: KeywordMatch,
    source_facts: SourceQualityFacts,
) -> str:
    parts: list[str] = []
    scored_keys = [key for key in RANKING_COMPONENT_KEYS if components[key]["status"] == "scored"]
    positive = sorted(
        (key for key in scored_keys if float(components[key]["contribution"]) > 0.0),
        key=lambda key: (
            -float(components[key]["contribution"]),
            -float(components[key]["score"]),
            RANKING_COMPONENT_KEYS.index(key),
        ),
    )[:2]
    if positive:
        descriptions = [
            f"{COMPONENT_LABELS[key]} (score {float(components[key]['score']):.2f}, "
            f"contribution {float(components[key]['contribution']):.3f})"
            for key in positive
        ]
        parts.append(f"Strongest matches: {' and '.join(descriptions)}.")
    elif scored_keys:
        parts.append("No scored component had a positive contribution; review the score breakdown.")
    else:
        parts.append("Insufficient evidence was available to score this project.")

    weak = sorted(
        (key for key in scored_keys if float(components[key]["score"]) < 0.5),
        key=lambda key: (
            float(components[key]["score"]),
            -float(components[key]["weight"]),
            RANKING_COMPONENT_KEYS.index(key),
        ),
    )[:2]
    if weak:
        descriptions = [
            f"{COMPONENT_LABELS[key]} (score {float(components[key]['score']):.2f})" for key in weak
        ]
        parts.append(f"Lower fit: {' and '.join(descriptions)}.")

    if keyword_match.query_terms:
        if keyword_match.matched_terms:
            parts.append(
                "Keyword match covered "
                f"{len(keyword_match.matched_terms)} of {len(keyword_match.query_terms)} "
                f"query terms: {', '.join(keyword_match.matched_terms)}."
            )
        else:
            parts.append(
                f"Keyword match covered 0 of {len(keyword_match.query_terms)} query terms."
            )

    if source_facts.source_count > 0:
        if source_facts.age_days is not None:
            parts.append(
                f"Newest stored source information is {source_facts.age_days} day(s) old; "
                f"provenance completeness {source_facts.completeness:.2f}."
            )
        else:
            parts.append(
                f"Source provenance completeness {source_facts.completeness:.2f}; "
                "no source timestamps were available."
            )
    else:
        parts.append("No stored source records were available for this project.")

    missing_labels = [
        COMPONENT_LABELS[key]
        for key in RANKING_COMPONENT_KEYS
        if components[key]["status"] == "missing_evidence"
    ]
    if "Semantic similarity" in missing_labels:
        missing_labels.remove("Semantic similarity")
        parts.append(
            "Semantic similarity was unavailable for this result "
            "(keyword-only retrieval or no matching project embedding)."
        )
    if missing_labels:
        parts.append(f"Missing project evidence for: {', '.join(missing_labels)}.")

    no_preference_labels = [
        COMPONENT_LABELS[key]
        for key in RANKING_COMPONENT_KEYS
        if components[key]["status"] == "no_preference"
    ]
    if no_preference_labels:
        parts.append(
            "Not scored because no preference was set: " + ", ".join(no_preference_labels) + "."
        )
    return " ".join(parts)


def rank_project(
    *,
    evidence: ProjectRankingEvidence,
    preferences: ProfilePreferences,
    retrieval: RetrievalInputs,
    weights: Mapping[str, float] | None = None,
) -> RankedProject:
    """Compute the weighted score, contributions, and deterministic explanation."""
    effective_weights = resolve_weights(weights)
    evaluated = _evaluate_components(
        evidence=evidence,
        preferences=preferences,
        retrieval=retrieval,
    )

    scored_weight_total = sum(
        effective_weights[key] for key in RANKING_COMPONENT_KEYS if evaluated[key][0] == "scored"
    )
    components: dict[str, dict[str, Any]] = {}
    final_total = 0.0
    active_weight_total = 0.0
    for key in RANKING_COMPONENT_KEYS:
        status, score = evaluated[key]
        weight = round(effective_weights[key], 6)
        if status == "scored" and score is not None and scored_weight_total > 0.0:
            active_weight = round(effective_weights[key] / scored_weight_total, 6)
            contribution = round(active_weight * score, 6)
            final_total += contribution
            active_weight_total += active_weight
        else:
            active_weight = 0.0
            contribution = 0.0
        components[key] = {
            "status": status,
            "score": score,
            "weight": weight,
            "active_weight": active_weight,
            "contribution": contribution,
        }

    final_score = round(_clamp01(final_total), 6)
    contributions: dict[str, Any] = {
        "components": components,
        "active_weight_total": round(active_weight_total, 6),
        "missing_evidence": [
            key for key in RANKING_COMPONENT_KEYS if evaluated[key][0] == "missing_evidence"
        ],
        "no_preference": [
            key for key in RANKING_COMPONENT_KEYS if evaluated[key][0] == "no_preference"
        ],
        "keyword": {
            "query_terms": list(retrieval.keyword_match.query_terms),
            "matched_terms": list(retrieval.keyword_match.matched_terms),
        },
        "source_facts": _source_facts_payload(evidence.source_facts),
    }
    explanation = _build_explanation(
        components=components,
        keyword_match=retrieval.keyword_match,
        source_facts=evidence.source_facts,
    )
    return RankedProject(
        project_id=evidence.project_id,
        final_score=final_score,
        contributions=contributions,
        explanation=explanation,
    )
