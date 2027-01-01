"""Integration tests for optional AI status and project improvement suggestions."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.v1.endpoints.projects import get_ai_provider_dep
from app.models.enums import DifficultyLevel, DurationBucket, HardwareLevel, SourceName
from app.models.projects import Project, ProjectSource
from app.services.ai import AiGenerationOutput
from tests.integration.support import csrf_headers, register_and_login

pytestmark = pytest.mark.integration


class _StubAiProvider:
    name = "stub"
    model = "stub-model-v1"

    def __init__(self, raw_text: str) -> None:
        self._raw_text = raw_text

    async def generate_json(self, *, system_prompt: str, user_prompt: str) -> AiGenerationOutput:
        assert "<source_data>" in user_prompt
        assert "untrusted data" in system_prompt
        return AiGenerationOutput(
            raw_text=self._raw_text,
            provider=self.name,
            model=self.model,
        )


async def _seed_project(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    title: str = "Healthcare Imaging Assistant",
) -> UUID:
    now = datetime.now(UTC)
    external_id = f"repo-{uuid4().hex[:12]}"
    async with session_factory() as session:
        project = Project(
            title=title,
            summary="Helps students explore chest X-ray datasets.",
            description="A small Python project for medical image classification experiments.",
            primary_language="Python",
            license="MIT",
            stars_count=42,
            forks_count=4,
            source_created_at=now,
            source_updated_at=now,
            published_at=now,
            difficulty_level=DifficultyLevel.INTERMEDIATE,
            difficulty_confidence=0.8,
            estimated_duration=DurationBucket.ONE_TO_3_MONTHS,
            duration_confidence=0.7,
            hardware_level=HardwareLevel.BASIC,
            hardware_confidence=0.6,
            enrichment_method="heuristic-v1",
            enriched_at=now,
        )
        session.add(project)
        await session.flush()
        session.add(
            ProjectSource(
                project_id=project.id,
                source=SourceName.GITHUB,
                external_id=external_id,
                source_url=f"https://github.com/example/{external_id}",
                attribution={"owner": "example"},
                raw_payload={"fixture": True},
                source_created_at=now,
                source_updated_at=now,
                retrieved_at=now,
            )
        )
        await session.commit()
        return project.id


async def test_ai_status_reports_unavailable_and_configured_states(
    client: httpx.AsyncClient,
    client_factory,
) -> None:
    assert (await client.get("/api/v1/ai/status")).status_code == 401

    await register_and_login(client, email="ai-status-default@example.com")
    status_res = await client.get("/api/v1/ai/status")
    assert status_res.status_code == 200
    status = status_res.json()
    assert status["available"] is False
    assert status["provider"] == "disabled"
    assert "not set up" in status["message"]

    configured = await client_factory(ai_provider="ollama", ollama_model="llama3.2")
    await register_and_login(configured, email="ai-status-ollama@example.com")
    configured_res = await configured.get("/api/v1/ai/status")
    assert configured_res.status_code == 200
    configured_payload = configured_res.json()
    assert configured_payload["available"] is True
    assert configured_payload["provider"] == "ollama"
    assert configured_payload["model"] == "llama3.2"


async def test_improve_project_disabled_returns_friendly_error(
    client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    project_id = await _seed_project(session_factory)
    await register_and_login(client, email="ai-disabled@example.com")

    assert (
        await client.post(f"/api/v1/projects/{project_id}/improve")
    ).status_code == 403

    response = await client.post(
        f"/api/v1/projects/{project_id}/improve",
        headers=csrf_headers(client),
    )
    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "AI_DISABLED"
    assert "not switched on" in error["message"]
    assert "Everything else still works" in error["message"]


async def test_improve_project_returns_validated_grounded_suggestions(
    app: FastAPI,
    client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    project_id = await _seed_project(session_factory)
    await register_and_login(client, email="ai-improve@example.com")

    validated_output = {
        "overview": "This project is a solid base for a healthcare imaging portfolio piece.",
        "standout_tip": "Pair Grad-CAM heatmaps with an honest out-of-distribution warning.",
        "what_it_lacks": [
            {
                "title": "No calibration metrics",
                "detail": (
                    "The listing doesn't mention checking whether confidence scores match "
                    "accuracy."
                ),
            }
        ],
        "improvements": [
            "Split Hygiene: Separate patients across train and validation sets to stop leakage",
            "Preprocessing Tests: Verify grayscale normalization and resizing shapes automatically",
        ],
        "build_your_own": [
            {
                "step": "Patient-level baseline",
                "deliverable": (
                    "Train a lightweight CNN with patient-grouped splits and baseline AUC."
                ),
                "tip": (
                    "Avoid random image splits on medical datasets or scores inflate artificially."
                ),
            }
        ],
        "related_project_ideas": [
            {
                "title": "Crop Leaf Triage",
                "field": "AgriTech",
                "pitch": "Lets farmers photograph diseased leaves and see likely issues offline.",
                "twist": (
                    "Swap X-ray preprocessing for color-space augmentation and mobile "
                    "quantization."
                ),
            }
        ],
        "suggested_features": [
            "Upload Flow: Add a drag-and-drop test page with side-by-side heatmap overlay",
            "Confidence Warning: Flag low-confidence predictions for human review",
        ],
        "suggested_technologies": ["Python", "PyTorch", "Gradio"],
    }
    app.dependency_overrides[get_ai_provider_dep] = lambda: _StubAiProvider(
        json.dumps(validated_output)
    )
    try:
        response = await client.post(
            f"/api/v1/projects/{project_id}/improve",
            headers=csrf_headers(client),
        )
    finally:
        app.dependency_overrides.pop(get_ai_provider_dep, None)

    assert response.status_code == 200
    payload = response.json()
    assert payload["project_id"] == str(project_id)
    assert payload["provider"] == "stub"
    assert payload["model"] == "stub-model-v1"
    assert payload["content"]["overview"] == validated_output["overview"]
    assert payload["content"]["standout_tip"] == validated_output["standout_tip"]
    assert payload["content"]["what_it_lacks"] == validated_output["what_it_lacks"]
    assert payload["content"]["build_your_own"] == validated_output["build_your_own"]
    assert (
        payload["content"]["related_project_ideas"]
        == validated_output["related_project_ideas"]
    )
    assert payload["content"]["suggested_features"] == validated_output["suggested_features"]
    assert payload["content"]["improvements"] == validated_output["improvements"]
    assert (
        payload["content"]["suggested_technologies"]
        == validated_output["suggested_technologies"]
    )

    # Unknown project IDs still return a clear 404.
    missing = await client.post(
        f"/api/v1/projects/{uuid4()}/improve",
        headers=csrf_headers(client),
    )
    assert missing.status_code == 404


async def test_improve_project_rejects_invented_links(
    app: FastAPI,
    client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    project_id = await _seed_project(session_factory)
    await register_and_login(client, email="ai-links@example.com")
    malicious_output = {
        "overview": "Try this great project from https://invented.example.com.",
        "suggested_features": ["Add a dashboard"],
        "improvements": ["Read more at https://invented.example.com/paper"],
        "suggested_technologies": ["Python"],
    }
    app.dependency_overrides[get_ai_provider_dep] = lambda: _StubAiProvider(
        json.dumps(malicious_output)
    )
    try:
        response = await client.post(
            f"/api/v1/projects/{project_id}/improve",
            headers=csrf_headers(client),
        )
    finally:
        app.dependency_overrides.pop(get_ai_provider_dep, None)

    assert response.status_code == 502
    error = response.json()["error"]
    assert error["code"] == "AI_INVALID_OUTPUT"
    assert "failed strict validation" in error["message"]
