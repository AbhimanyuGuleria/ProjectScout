import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from argon2 import PasswordHasher
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import AsyncEngine

from app.api.v1.endpoints import health
from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.core.security import build_password_hasher, hash_password
from app.db.session import create_engine_from_settings, create_session_factory
from app.schemas.health import HealthResponse, ReadyResponse
from app.services.token_delivery import AuthTokenDelivery, build_token_delivery

_DUMMY_PASSWORD = "projectscout-dummy-password-for-timing"
_logger = structlog.get_logger("projectscout.startup")


async def _prewarm_embeddings(settings: Settings) -> None:
    """Warm up local BGE model in the background so first search never times out."""
    try:
        from app.services.embeddings import get_embedding_provider

        provider = get_embedding_provider(settings)
        await asyncio.to_thread(provider.embed_query, "warmup")
        _logger.info("embeddings.prewarm_completed", model=provider.config_key)
    except Exception as exc:  # pragma: no cover - best-effort startup warmup
        _logger.warning("embeddings.prewarm_skipped", error=type(exc).__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    warmup_task: asyncio.Task[None] | None = None
    settings: Settings = app.state.settings
    if settings.app_env != "test" and settings.embedding_provider == "sentence_transformers":
        warmup_task = asyncio.create_task(_prewarm_embeddings(settings))
    try:
        yield
    finally:
        if warmup_task is not None and not warmup_task.done():
            warmup_task.cancel()
        engine = app.state.engine
        if isinstance(engine, AsyncEngine):
            await engine.dispose()


def create_app(
    settings: Settings | None = None,
    *,
    password_hasher: PasswordHasher | None = None,
    token_delivery: AuthTokenDelivery | None = None,
) -> FastAPI:
    resolved_settings = settings or get_settings()
    configure_logging(resolved_settings)

    app = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
        debug=resolved_settings.debug,
        docs_url="/docs",
        redoc_url=None,
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings

    engine = create_engine_from_settings(resolved_settings)
    app.state.engine = engine
    app.state.session_factory = create_session_factory(engine)

    hasher = password_hasher or build_password_hasher()
    app.state.password_hasher = hasher
    app.state.dummy_password_hash = hash_password(hasher, _DUMMY_PASSWORD)
    app.state.token_delivery = token_delivery or build_token_delivery(resolved_settings)

    # RequestContextMiddleware is added first so CORS wraps it and handles preflights.
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-Request-ID", "X-CSRF-Token"],
        expose_headers=["X-Request-ID"],
    )

    app.include_router(api_router, prefix=resolved_settings.api_v1_prefix)

    # Convenience aliases for container/platform probes; hidden from OpenAPI.
    app.add_api_route(
        "/health",
        health.health_check,
        methods=["GET"],
        response_model=HealthResponse,
        include_in_schema=False,
    )
    app.add_api_route(
        "/ready",
        health.readiness_check,
        methods=["GET"],
        response_model=ReadyResponse,
        responses={
            503: {"model": ReadyResponse, "description": "A required dependency is not ready"}
        },
        include_in_schema=False,
    )

    register_exception_handlers(app)
    return app


app = create_app()
