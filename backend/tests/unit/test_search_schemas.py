"""Unit tests for search request/filter schemas."""

from __future__ import annotations

from uuid import UUID

import pytest
from pydantic import ValidationError

from app.models.enums import DifficultyLevel, DurationBucket, HardwareLevel
from app.schemas.search import SearchFilters, SearchRequest

B = UUID("00000000-0000-0000-0000-00000000000b")
A = UUID("00000000-0000-0000-0000-00000000000a")


def test_search_request_trims_query_and_defaults_filters() -> None:
    request = SearchRequest(query="  machine learning  ")
    assert request.query == "machine learning"
    assert request.limit == 10
    assert request.filters == SearchFilters()
    assert request.filters.model_dump(mode="json") == {
        "branch_id": None,
        "domain_ids": [],
        "technology_ids": [],
        "difficulty": None,
        "duration": None,
        "hardware": None,
        "category_id": None,
    }


@pytest.mark.parametrize(
    "payload",
    [
        {"query": "   "},
        {"query": "a"},
        {"query": "x" * 301},
        {"query": "valid query", "limit": 0},
        {"query": "valid query", "limit": 51},
        {"query": "valid query", "limit": True},
        {"query": "valid query", "unexpected": 1},
        {"query": "valid query", "filters": {"unexpected": "x"}},
    ],
)
def test_search_request_rejects_invalid_input(payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        SearchRequest.model_validate(payload)


def test_filters_sort_ids_deduplicate_and_reject_excessive_lists() -> None:
    filters = SearchFilters(
        domain_ids=[B, A],
        technology_ids=[B, A],
        difficulty=DifficultyLevel.ADVANCED,
        duration=DurationBucket.THREE_PLUS_MONTHS,
        hardware=HardwareLevel.GPU,
    )
    assert filters.domain_ids == [A, B]
    assert filters.technology_ids == [A, B]
    dumped = filters.model_dump(mode="json")
    assert dumped["domain_ids"] == [str(A), str(B)]
    assert dumped["difficulty"] == "advanced"
    assert dumped["duration"] == "3_plus_months"
    assert dumped["hardware"] == "gpu"

    with pytest.raises(ValidationError):
        SearchFilters(domain_ids=[A, A])
    with pytest.raises(ValidationError):
        SearchFilters(domain_ids=[A] * 21)
    with pytest.raises(ValidationError):
        SearchFilters(technology_ids=[A] * 51)
