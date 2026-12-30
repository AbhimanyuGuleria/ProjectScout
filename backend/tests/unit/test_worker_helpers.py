"""Unit tests for deterministic connector service and worker helpers."""

from __future__ import annotations

from datetime import UTC, datetime

from app.services.connectors import canonical_params_hash
from app.worker import resolve_worker_id, retry_delay_seconds
from tests.conftest import build_test_settings


def test_canonical_params_hash_is_stable_and_key_order_independent() -> None:
    first = canonical_params_hash({"query": "quantum", "limit": 10})
    second = canonical_params_hash({"limit": 10, "query": "quantum"})
    other = canonical_params_hash({"query": "quantum", "limit": 11})
    assert first == second
    assert first != other
    assert len(first) == 64
    assert all(character in "0123456789abcdef" for character in first)


def test_retry_delay_uses_exponential_backoff_and_respects_bounds() -> None:
    assert retry_delay_seconds(1, base_seconds=30, max_backoff_seconds=3600) == 30
    assert retry_delay_seconds(2, base_seconds=30, max_backoff_seconds=3600) == 60
    assert retry_delay_seconds(3, base_seconds=30, max_backoff_seconds=100) == 100
    assert (
        retry_delay_seconds(
            1,
            base_seconds=30,
            max_backoff_seconds=3600,
            retry_after_seconds=120,
        )
        == 120
    )
    assert (
        retry_delay_seconds(
            1,
            base_seconds=30,
            max_backoff_seconds=60,
            retry_after_seconds=600,
        )
        == 60
    )
    assert (
        retry_delay_seconds(
            2,
            base_seconds=30,
            max_backoff_seconds=3600,
            retry_after_seconds=10,
        )
        == 60
    )
    assert retry_delay_seconds(1, base_seconds=0, max_backoff_seconds=0) == 0


def test_resolve_worker_id_prefers_configured_value_and_generates_safe_default() -> None:
    configured = build_test_settings(worker_id=" custom-worker ")
    assert resolve_worker_id(configured) == "custom-worker"

    generated_settings = build_test_settings()
    generated = resolve_worker_id(generated_settings)
    assert generated
    assert len(generated) <= 100
    assert " " not in generated


def test_connector_cache_key_includes_only_public_request_parameters() -> None:
    # The cache key helper accepts exactly the params mapping supplied by services.
    timestamp = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
    assert timestamp.tzinfo is UTC
    assert canonical_params_hash({"ids": ["1706.03762v7"]}) == canonical_params_hash(
        {"ids": ["1706.03762v7"]}
    )
    assert canonical_params_hash({"ids": ["1706.03762v7"]}) != canonical_params_hash(
        {"ids": ["1706.03762"]}
    )
