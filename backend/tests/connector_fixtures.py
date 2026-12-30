"""Offline connector fixtures and mock HTTP helpers for tests."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx

from app.connectors.base import ConnectorHttpClient
from tests.conftest import build_test_settings

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "connectors"

MockHandler = Callable[[httpx.Request], Awaitable[httpx.Response]]


def fixture_text(name: str) -> str:
    return (FIXTURE_DIR / name).read_text(encoding="utf-8")


def fixture_json(name: str) -> Any:
    return json.loads(fixture_text(name))


def fixture_response(name: str) -> httpx.Response:
    if name.endswith(".json"):
        return httpx.Response(200, json=fixture_json(name))
    return httpx.Response(
        200,
        text=fixture_text(name),
        headers={"content-type": "application/atom+xml"},
    )


@asynccontextmanager
async def mock_connector_http(
    handler: MockHandler,
    *,
    sleeps: list[float] | None = None,
    **setting_overrides: object,
) -> AsyncIterator[tuple[ConnectorHttpClient, list[float]]]:
    values: dict[str, object] = {
        "connector_http_timeout_seconds": 1.0,
        "connector_http_max_retries": 2,
        "connector_http_backoff_base_seconds": 1.0,
        "connector_http_max_backoff_seconds": 4.0,
        "connector_http_max_response_bytes": 5 * 1024 * 1024,
    }
    values.update(setting_overrides)
    settings = build_test_settings(**values)
    recorded_sleeps = sleeps if sleeps is not None else []

    async def fake_sleep(delay: float) -> None:
        recorded_sleeps.append(delay)

    raw_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    http = ConnectorHttpClient.from_settings(
        settings,
        client=raw_client,
        sleep=fake_sleep,
    )
    try:
        yield http, recorded_sleeps
    finally:
        await http.aclose()
