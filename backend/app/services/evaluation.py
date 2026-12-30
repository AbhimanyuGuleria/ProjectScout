"""Pure retrieval and ranking evaluation metrics (Recall@k, Precision@k, MRR, nDCG@k)."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence


def recall_at_k(ranked_ids: Sequence[str], relevance: Mapping[str, int], k: int) -> float:
    relevant = {doc_id for doc_id, grade in relevance.items() if grade > 0}
    if not relevant or k <= 0:
        return 0.0
    hits = sum(1 for doc_id in ranked_ids[:k] if doc_id in relevant)
    return hits / len(relevant)


def precision_at_k(ranked_ids: Sequence[str], relevance: Mapping[str, int], k: int) -> float:
    if k <= 0:
        return 0.0
    top = ranked_ids[:k]
    if not top:
        return 0.0
    hits = sum(1 for doc_id in top if relevance.get(doc_id, 0) > 0)
    return hits / len(top)


def reciprocal_rank(ranked_ids: Sequence[str], relevance: Mapping[str, int]) -> float:
    for idx, doc_id in enumerate(ranked_ids, start=1):
        if relevance.get(doc_id, 0) > 0:
            return 1.0 / idx
    return 0.0


def ndcg_at_k(ranked_ids: Sequence[str], relevance: Mapping[str, int], k: int) -> float:
    if k <= 0:
        return 0.0

    def _dcg(grades: Sequence[int]) -> float:
        return sum((2**grade - 1) / math.log2(idx + 1) for idx, grade in enumerate(grades, start=1))

    actual_grades = [max(0, relevance.get(doc_id, 0)) for doc_id in ranked_ids[:k]]
    ideal_grades = sorted((max(0, g) for g in relevance.values() if g > 0), reverse=True)[:k]
    idcg = _dcg(ideal_grades)
    if idcg == 0.0:
        return 0.0
    return _dcg(actual_grades) / idcg


def mean(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    return sum(values) / len(values)
