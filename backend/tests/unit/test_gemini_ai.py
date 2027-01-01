"""Unit tests for Gemini structured output, context truncation, errors, and repair retry."""

from __future__ import annotations

import json

import httpx
import pytest

from app.core.config import Settings
from app.services.ai import (
    AiError,
    AiGenerationOutput,
    GeminiAiProvider,
    _extract_json_object,
    _friendly_http_error,
    _serialize_bounded_context,
    ai_status,
    build_project_improvement_prompts,
    generate_and_validate_project_improvement,
)


def test_serialize_bounded_context_always_emits_valid_json() -> None:
    huge = {
        "project": {
            "title": "Long Research Paper",
            "summary": "A" * 5000,
            "description": "B" * 12000,
            "technologies": ["Python", "PyTorch"],
        }
    }
    serialized = _serialize_bounded_context(huge, max_context_chars=600)
    assert len(serialized) <= 600
    parsed = json.loads(serialized)
    assert isinstance(parsed, dict)
    assert "project" in parsed


def test_extract_json_object_handles_fences_and_intro_prose() -> None:
    valid = {"overview": "Great project.", "suggested_features": ["Add tests"]}
    chatty = f"Here are the suggestions:\n```json\n{json.dumps(valid)}\n```\nHope this helps!"
    assert _extract_json_object(chatty, provider="gemini", model="gemini-2.5-flash") == valid

    prose = f"Sure, here you go: {json.dumps(valid)} Done."
    assert _extract_json_object(prose, provider="gemini", model="gemini-2.5-flash") == valid


def test_ai_status_reports_unavailable_when_gemini_key_missing() -> None:
    cfg = Settings.model_construct(
        ai_provider="gemini",
        gemini_model="gemini-2.5-flash",
        gemini_api_key=None,
    )
    status = ai_status(cfg)
    assert status.available is False
    assert status.provider == "gemini"
    assert "Gemini" in status.message


def test_friendly_gemini_http_errors() -> None:
    err_401 = _friendly_http_error("gemini", "gemini-2.5-flash", 401)
    assert err_401.status_code == 503
    assert "GEMINI_API_KEY" in err_401.message

    err_404 = _friendly_http_error("gemini", "gemini-bad", 404)
    assert err_404.status_code == 503
    assert "gemini-bad" in err_404.message

    err_429 = _friendly_http_error("gemini", "gemini-2.5-flash", 429)
    assert err_429.status_code == 429
    assert err_429.code == "RATE_LIMITED"


@pytest.mark.asyncio
async def test_generate_and_validate_improvement_repairs_once() -> None:
    class _RepairStub:
        name = "gemini"
        model = "gemini-2.5-flash"

        def __init__(self) -> None:
            self.calls = 0

        async def generate_json(
            self, *, system_prompt: str, user_prompt: str
        ) -> AiGenerationOutput:
            self.calls += 1
            if self.calls == 1:
                # Invalid: contains forbidden URL in prose.
                raw = json.dumps(
                    {
                        "overview": "Visit https://bad.example for ideas.",
                        "suggested_features": ["Add benchmark suite"],
                        "improvements": ["Improve documentation"],
                        "suggested_technologies": ["PyTorch"],
                    }
                )
            else:
                assert "failed strict validation" in user_prompt
                raw = json.dumps(
                    {
                        "overview": (
                            "Solid base for a sharper benchmark-driven student project."
                        ),
                        "standout_tip": "Add an interactive failure-mode explorer.",
                        "what_it_lacks": [
                            {
                                "title": "No baseline comparison",
                                "detail": (
                                    "The listing doesn't mention comparing against a simple "
                                    "baseline model."
                                ),
                            }
                        ],
                        "improvements": [
                            "Benchmarking: Compare accuracy and latency on a held-out split."
                        ],
                        "build_your_own": [
                            {
                                "step": "Baseline pipeline",
                                "deliverable": "Train a fast linear baseline end to end.",
                                "tip": "Lock your train/test split before tuning models.",
                            }
                        ],
                        "related_project_ideas": [
                            {
                                "title": "Exam Error Analyzer",
                                "field": "EdTech",
                                "pitch": (
                                    "Groups common student mistakes into targeted review tips."
                                ),
                                "twist": "Swap the input pipeline to graded quiz transcripts.",
                            }
                        ],
                        "suggested_features": [
                            "Error Explorer: Filter predictions by failure type."
                        ],
                        "suggested_technologies": ["PyTorch"],
                    }
                )
            return AiGenerationOutput(raw_text=raw, provider=self.name, model=self.model)

    stub = _RepairStub()
    sys_prompt, usr_prompt = build_project_improvement_prompts(
        project_context={"project": {"title": "Test Paper"}},
        max_context_chars=2000,
    )
    validated = await generate_and_validate_project_improvement(
        stub,
        system_prompt=sys_prompt,
        user_prompt=usr_prompt,
    )
    assert stub.calls == 2
    assert validated.provider == "gemini"
    assert validated.content.suggested_features == [
        "Error Explorer: Filter predictions by failure type."
    ]
    assert validated.content.what_it_lacks[0].title == "No baseline comparison"
    assert validated.content.build_your_own[0].step == "Baseline pipeline"
    assert validated.content.related_project_ideas[0].field == "EdTech"
    assert validated.content.standout_tip == "Add an interactive failure-mode explorer."


def test_improvement_validation_rejects_url_in_nested_blueprint_fields() -> None:
    from app.services.ai import validate_project_improvement

    output = AiGenerationOutput(
        raw_text=json.dumps(
            {
                "overview": "A strong starting project to remix with clearer metrics.",
                "what_it_lacks": [
                    {
                        "title": "No benchmarks",
                        "detail": "Check https://fake-bench.example for results.",
                    }
                ],
                "improvements": ["Add confusion matrix breakdown."],
                "suggested_features": ["Side-by-side comparison mode."],
                "suggested_technologies": ["Python"],
            }
        ),
        provider="gemini",
        model="gemini-3.5-flash-lite",
    )
    with pytest.raises(AiError, match="failed strict validation"):
        validate_project_improvement(output)


@pytest.mark.asyncio
async def test_gemini_provider_sends_schema_and_header_not_query_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    def _handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["key_header"] = request.headers.get("x-goog-api-key")
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {
                            "parts": [
                                {"thought": True, "text": "internal reasoning"},
                                {
                                    "text": json.dumps(
                                        {
                                            "overview": (
                                                "Good foundation for student capstone work."
                                            ),
                                            "suggested_features": ["Add ablation scripts"],
                                            "improvements": ["Document dataset splits"],
                                            "suggested_technologies": ["Python"],
                                        }
                                    )
                                },
                            ]
                        },
                    }
                ]
            },
        )

    orig_client = httpx.AsyncClient

    def _mock_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(_handler)
        return orig_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", _mock_client)
    settings = Settings(
        ai_provider="gemini",
        gemini_model="gemini-2.5-flash",
        gemini_api_key="test-secret-key",
    )
    provider = GeminiAiProvider(settings)
    sys_prompt, usr_prompt = build_project_improvement_prompts(
        project_context={"project": {"title": "Test"}},
        max_context_chars=2000,
    )
    out = await provider.generate_json(
        system_prompt=sys_prompt,
        user_prompt=usr_prompt,
        response_schema={"type": "OBJECT"},
    )
    assert "test-secret-key" not in str(captured["url"])
    assert captured["key_header"] == "test-secret-key"
    body = captured["body"]
    assert isinstance(body, dict)
    assert body["generationConfig"]["responseSchema"] == {"type": "OBJECT"}
    assert "Good foundation" in out.raw_text


@pytest.mark.asyncio
async def test_gemini_provider_handles_max_tokens_truncation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "finishReason": "MAX_TOKENS",
                        "content": {"parts": [{"text": '{"overview": "cut off'}]},
                    }
                ]
            },
        )

    orig_client = httpx.AsyncClient

    def _mock_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(_handler)
        return orig_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", _mock_client)
    settings = Settings(
        ai_provider="gemini",
        gemini_model="gemini-2.5-flash",
        gemini_api_key="test-secret-key",
    )
    provider = GeminiAiProvider(settings)
    with pytest.raises(AiError, match="truncated"):
        await provider.generate_json(system_prompt="sys", user_prompt="usr")
