"""Unit tests for Reciprocal Rank Fusion and retrieval helpers."""

from __future__ import annotations

from uuid import UUID

import pytest

from app.services.retrieval import reciprocal_rank_fusion

A = UUID("00000000-0000-0000-0000-000000000001")
B = UUID("00000000-0000-0000-0000-000000000002")
C = UUID("00000000-0000-0000-0000-000000000003")


def test_rrf_fuses_both_ranked_lists_with_configured_k() -> None:
    fused = reciprocal_rank_fusion(
        [A, B],
        [B, C],
        k=60,
        vector_similarities={A: 0.91, B: 0.75},
        keyword_relevances={B: 0.4, C: 0.2},
    )

    assert [candidate.project_id for candidate in fused] == [B, A, C]
    by_id = {candidate.project_id: candidate for candidate in fused}
    assert by_id[A].rrf_score == pytest.approx(1 / 61)
    assert by_id[B].rrf_score == pytest.approx(1 / 62 + 1 / 61)
    assert by_id[C].rrf_score == pytest.approx(1 / 62)
    assert by_id[A].vector_rank == 1
    assert by_id[A].keyword_rank is None
    assert by_id[A].cosine_similarity == 0.91
    assert by_id[B].vector_rank == 2
    assert by_id[B].keyword_rank == 1
    assert by_id[B].keyword_relevance == 0.4
    assert by_id[C].vector_rank is None
    assert by_id[C].keyword_rank == 2

    without_metadata = reciprocal_rank_fusion([A, B], [B, C], k=60)
    assert [candidate.project_id for candidate in without_metadata] == [B, A, C]
    assert [candidate.rrf_score for candidate in without_metadata] == [
        candidate.rrf_score for candidate in fused
    ]


def test_rrf_changes_scores_with_k_and_respects_limit() -> None:
    small_k = reciprocal_rank_fusion([A, B], [B, C], k=1, limit=2)
    assert [candidate.project_id for candidate in small_k] == [B, A]
    assert small_k[0].rrf_score == pytest.approx(1 / 3 + 1 / 2)
    assert small_k[1].rrf_score == pytest.approx(1 / 2)


def test_rrf_uses_first_rank_for_duplicates_and_deterministic_ties() -> None:
    duplicates = reciprocal_rank_fusion([A, A, B], [A], k=10)
    by_id = {candidate.project_id: candidate for candidate in duplicates}
    assert by_id[A].vector_rank == 1
    assert by_id[A].rrf_score == pytest.approx(1 / 11 + 1 / 11)
    assert by_id[B].vector_rank == 3

    tied = reciprocal_rank_fusion([B], [A], k=60)
    assert [candidate.project_id for candidate in tied] == sorted(
        [A, B], key=lambda value: value.hex
    )
    assert tied[0].rrf_score == tied[1].rrf_score


def test_rrf_handles_empty_lists_and_rejects_non_positive_k() -> None:
    assert reciprocal_rank_fusion([], [], k=60) == []
    with pytest.raises(ValueError):
        reciprocal_rank_fusion([A], [], k=0)
