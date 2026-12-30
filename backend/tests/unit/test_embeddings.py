"""Unit tests for local embedding providers, documents, and vector validation."""

from __future__ import annotations

import hashlib
import math
import types
from collections.abc import Sequence
from typing import Any

import pytest

from app.core.config import Settings
from app.services.embeddings import (
    BGE_MODEL_ID,
    BGE_QUERY_PREFIX,
    EMBEDDING_DIMENSIONS,
    BgeSmallEmbeddingProvider,
    EmbeddingError,
    HashingEmbeddingProvider,
    build_embedding_provider,
    clear_embedding_provider_cache,
    compose_project_document,
    get_embedding_provider,
    normalize_vector,
)
from tests.conftest import build_test_settings


def _unit_vector(index: int = 0) -> list[float]:
    values = [0.0] * EMBEDDING_DIMENSIONS
    values[index] = 1.0
    return values


def test_normalize_vector_validates_dimensions_finiteness_and_zero_vector() -> None:
    raw = [0.0] * EMBEDDING_DIMENSIONS
    raw[0] = 3.0
    raw[1] = 4.0
    normalized = normalize_vector(raw, context="Test")
    assert normalized[0] == pytest.approx(0.6)
    assert normalized[1] == pytest.approx(0.8)
    assert len(normalized) == EMBEDDING_DIMENSIONS

    with pytest.raises(EmbeddingError, match="expected 384") as wrong_dimensions:
        normalize_vector([1.0, 2.0], context="Test")
    assert wrong_dimensions.value.code == "EMBEDDING_INVALID_VECTOR"

    non_finite = [0.0] * EMBEDDING_DIMENSIONS
    non_finite[0] = math.inf
    with pytest.raises(EmbeddingError):
        normalize_vector(non_finite, context="Test")

    with pytest.raises(EmbeddingError):
        normalize_vector(["text"], context="Test")

    with pytest.raises(EmbeddingError):
        normalize_vector([0.0] * EMBEDDING_DIMENSIONS, context="Test")

    with pytest.raises(EmbeddingError):
        normalize_vector([True] + [0.0] * (EMBEDDING_DIMENSIONS - 1), context="Test")


def test_hashing_provider_is_deterministic_normalized_and_case_insensitive() -> None:
    provider = HashingEmbeddingProvider()
    first = provider.embed_documents(["Machine Learning Vision"])
    second = provider.embed_documents(["machine learning vision"])
    assert len(first) == 1
    assert len(first[0]) == EMBEDDING_DIMENSIONS
    assert first[0] == second[0]
    assert math.isclose(math.sqrt(sum(value * value for value in first[0])), 1.0, rel_tol=1e-6)
    assert provider.embed_query("machine learning vision") == first[0]
    assert provider.embed_documents(["different topic"])[0] != first[0]
    assert provider.dimensions == EMBEDDING_DIMENSIONS
    assert provider.config_key == "projectscout/hashing-embedding-v1"
    assert provider.config_version == "hash-v1"


def test_compose_project_document_is_sorted_labeled_and_truncated() -> None:
    document = compose_project_document(
        title="  Vision Project  ",
        summary="A summary",
        description=None,
        primary_language="Python",
        technologies=["PyTorch", "python", "PyTorch"],
        domains=["Computer Vision", "Machine Learning"],
        categories=["Research", "Application"],
        max_chars=1000,
    )
    assert document.text == (
        "Title: Vision Project\n"
        "Summary: A summary\n"
        "Primary language: Python\n"
        "Technologies: python, PyTorch\n"
        "Domains: Computer Vision, Machine Learning\n"
        "Project types: Application, Research"
    )
    assert document.content_hash == hashlib.sha256(document.text.encode("utf-8")).hexdigest()

    optional_omitted = compose_project_document(
        title="Minimal",
        summary="   ",
        description=None,
        primary_language=None,
        technologies=[],
        domains=[],
        categories=[],
        max_chars=1000,
    )
    assert optional_omitted.text == "Title: Minimal"

    truncated = compose_project_document(
        title="A very long project title",
        summary="A long summary",
        description="Description text",
        primary_language=None,
        technologies=[],
        domains=[],
        categories=[],
        max_chars=20,
    )
    assert len(truncated.text) <= 20
    assert truncated.text == "Title: A very long p"
    assert truncated.content_hash == hashlib.sha256(truncated.text.encode("utf-8")).hexdigest()
    assert truncated.content_hash != document.content_hash


def test_provider_factory_and_cache() -> None:
    clear_embedding_provider_cache()
    try:
        bge_settings = build_test_settings(embedding_provider="sentence_transformers")
        provider = build_embedding_provider(bge_settings)
        assert isinstance(provider, BgeSmallEmbeddingProvider)
        assert provider.model_id == BGE_MODEL_ID
        assert provider.config_key == "BAAI/bge-small-en-v1.5@main#doc-v1+query-v1"
        assert provider.config_version == "doc-v1+query-v1"
        assert provider.dimensions == EMBEDDING_DIMENSIONS

        hashing_settings = build_test_settings(embedding_provider="hashing")
        assert isinstance(build_embedding_provider(hashing_settings), HashingEmbeddingProvider)
        assert get_embedding_provider(hashing_settings) is get_embedding_provider(hashing_settings)
        assert get_embedding_provider(hashing_settings) is not get_embedding_provider(
            build_test_settings(embedding_provider="hashing", embedding_model="other")
        )
    finally:
        clear_embedding_provider_cache()


def test_bge_provider_degrades_truthfully_when_runtime_is_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import app.services.embeddings as embeddings_module

    def missing_module(name: str) -> Any:
        raise ImportError(name)

    monkeypatch.setattr(embeddings_module.importlib, "import_module", missing_module)
    provider = BgeSmallEmbeddingProvider()
    with pytest.raises(EmbeddingError) as error:
        provider.embed_documents(["hello"])
    assert error.value.code == "EMBEDDING_DEPENDENCY_MISSING"
    assert error.value.retryable is False
    assert "keyword-only" in error.value.message


def test_bge_provider_applies_query_prefix_with_fake_runtime(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import app.services.embeddings as embeddings_module

    captured: dict[str, Any] = {"init": None, "encode_calls": []}

    class FakeSentenceTransformer:
        def __init__(self, model_id: str, **kwargs: Any) -> None:
            captured["init"] = (model_id, kwargs)

        def encode(self, texts: Sequence[str], **kwargs: Any) -> list[list[float]]:
            captured["encode_calls"].append((list(texts), kwargs))
            return [_unit_vector(0) for _ in texts]

    fake_module = types.SimpleNamespace(SentenceTransformer=FakeSentenceTransformer)
    monkeypatch.setattr(
        embeddings_module.importlib,
        "import_module",
        lambda name: fake_module,
    )
    provider = BgeSmallEmbeddingProvider(
        revision="rev1",
        device="cpu",
        batch_size=4,
    )
    document_vector = provider.embed_documents(["plain document"])
    query_vector = provider.embed_query("find vision projects")

    assert document_vector == [_unit_vector(0)]
    assert query_vector == _unit_vector(0)
    assert captured["init"] == (
        BGE_MODEL_ID,
        {"revision": "rev1", "device": "cpu", "trust_remote_code": False},
    )
    calls = captured["encode_calls"]
    assert calls[0][0] == ["plain document"]
    assert calls[1][0] == [f"{BGE_QUERY_PREFIX}find vision projects"]
    assert calls[0][1]["normalize_embeddings"] is True
    assert calls[0][1]["batch_size"] == 4


def test_settings_default_embedding_provider_is_sentence_transformers() -> None:
    settings = Settings(_env_file=None, cookie_secure=True)  # type: ignore[call-arg]
    assert settings.embedding_provider == "sentence_transformers"
