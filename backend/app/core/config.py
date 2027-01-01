import json
from functools import lru_cache
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

RANKING_COMPONENT_KEYS: tuple[str, ...] = (
    "semantic",
    "keyword",
    "branch",
    "domain",
    "technology",
    "difficulty",
    "duration",
    "hardware",
    "project_type",
    "source_quality",
)

DEFAULT_RANKING_WEIGHTS: dict[str, float] = {
    "semantic": 0.28,
    "keyword": 0.08,
    "branch": 0.14,
    "domain": 0.10,
    "technology": 0.14,
    "difficulty": 0.07,
    "duration": 0.05,
    "hardware": 0.04,
    "project_type": 0.03,
    "source_quality": 0.07,
}


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "ProjectScout API"
    app_version: str = "0.1.0"
    app_env: Literal["development", "test", "production"] = "development"
    debug: bool = False
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"
    database_url: str = "postgresql+asyncpg://projectscout:projectscout@localhost:5432/projectscout"
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )

    # Session and auth-token lifetimes (seconds).
    cookie_secure: bool = True
    session_idle_ttl_seconds: int = Field(default=7 * 24 * 60 * 60, ge=60)
    session_absolute_ttl_seconds: int = Field(default=30 * 24 * 60 * 60, ge=60)
    email_verification_ttl_seconds: int = Field(default=24 * 60 * 60, ge=60)
    password_reset_ttl_seconds: int = Field(default=60 * 60, ge=60)
    # Development convenience only: logs raw verification/reset tokens. Refused
    # in production and off by default.
    auth_dev_log_tokens: bool = False
    # Optional Google OAuth 2.0 (Authorization Code + PKCE). Disabled when unset.
    google_client_id: str | None = Field(default=None, max_length=255)
    google_client_secret: SecretStr | None = None
    google_redirect_uri: str | None = Field(default=None, max_length=512)
    # Email delivery adapter for verification/password-reset links.
    email_provider: Literal["noop", "smtp"] = "noop"
    app_public_url: str = "http://localhost:3000"
    smtp_host: str | None = Field(default=None, max_length=255)
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str | None = Field(default=None, max_length=255)
    smtp_password: SecretStr | None = None
    smtp_from_email: str = Field(default="no-reply@projectscout.example", max_length=255)
    smtp_use_tls: bool = True
    # Number of trusted reverse proxies whose X-Forwarded-For entries may be
    # used to determine the client IP for rate limiting. Keep 0 when the API is
    # directly reachable without a trusted proxy.
    trusted_proxy_hops: int = Field(default=0, ge=0, le=5)

    # Rate-limit policies (fixed windows, per account or client IP).
    rate_limit_enabled: bool = True
    auth_rate_limit_window_seconds: int = Field(default=15 * 60, ge=1)
    login_rate_limit_account: int = Field(default=10, ge=1)
    login_rate_limit_ip: int = Field(default=60, ge=1)
    register_rate_limit_ip: int = Field(default=20, ge=1)
    verify_email_rate_limit_ip: int = Field(default=30, ge=1)
    password_reset_rate_limit_account: int = Field(default=5, ge=1)
    password_reset_rate_limit_ip: int = Field(default=20, ge=1)
    password_reset_confirm_rate_limit_ip: int = Field(default=20, ge=1)

    # Optional server-side source API tokens. Never expose these to the browser.
    github_token: SecretStr | None = None
    huggingface_token: SecretStr | None = None

    # Connector cache, bounded outbound HTTP, and per-source rate limits.
    connector_cache_enabled: bool = True
    connector_cache_ttl_seconds: int = Field(default=3600, ge=1)
    connector_http_timeout_seconds: float = Field(default=10.0, gt=0, le=120)
    connector_http_max_retries: int = Field(default=1, ge=0, le=10)
    connector_http_backoff_base_seconds: float = Field(default=1.0, ge=0, le=60)
    connector_http_max_backoff_seconds: float = Field(default=30.0, ge=0, le=300)
    connector_http_max_response_bytes: int = Field(
        default=5 * 1024 * 1024, ge=1024, le=50 * 1024 * 1024
    )
    connector_rate_limit_enabled: bool = True
    github_rate_limit_requests: int = Field(default=60, ge=1)
    github_rate_limit_window_seconds: int = Field(default=3600, ge=1)
    arxiv_rate_limit_requests: int = Field(default=1, ge=1)
    arxiv_rate_limit_window_seconds: int = Field(default=3, ge=1)
    huggingface_rate_limit_requests: int = Field(default=60, ge=1)
    huggingface_rate_limit_window_seconds: int = Field(default=60, ge=1)

    # Worker claiming, leasing, heartbeat, and retry backoff.
    worker_poll_interval_seconds: float = Field(default=0.5, ge=0.1, le=60)
    worker_lease_seconds: int = Field(default=120, ge=10, le=3600)
    worker_heartbeat_seconds: int = Field(default=30, ge=5, le=3600)
    worker_retry_backoff_seconds: int = Field(default=30, ge=0, le=3600)
    worker_retry_max_backoff_seconds: int = Field(default=3600, ge=0, le=86400)
    worker_id: str | None = Field(default=None, max_length=100)
    # Optional periodic catalog refresh scheduler inside the worker.
    # Disabled by default so tests/dev never call external APIs unexpectedly.
    catalog_auto_refresh_enabled: bool = False
    catalog_auto_refresh_interval_hours: float = Field(default=24.0, ge=0.25, le=168.0)
    catalog_auto_refresh_limit: int = Field(default=15, ge=5, le=30)
    catalog_auto_refresh_topics: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "machine learning python",
            "computer vision pytorch",
            "rag llm chatbot",
            "cybersecurity python",
            "fullstack web nextjs",
            "iot esp32",
            "mechanical cad",
            "civil structural analysis",
            "power grid solar",
            "vlsi fpga verilog",
            "biomedical ecg eeg",
            "remote sensing gis",
            "environmental climate",
            "blockchain solidity",
            "convex optimization",
            "healthcare medical ai",
            "fintech analytics python",
            "robotics ros2",
        ]
    )

    # Local embeddings and backfill (Phase 5). `sentence_transformers` is the
    # production/local model runtime; `hashing` is a deterministic offline
    # stand-in for tests and never allowed in production.
    embedding_provider: Literal["sentence_transformers", "hashing"] = "sentence_transformers"
    embedding_model: str = Field(default="BAAI/bge-small-en-v1.5", min_length=1, max_length=120)
    embedding_model_revision: str = Field(default="main", min_length=1, max_length=64)
    embedding_device: str = Field(default="cpu", min_length=1, max_length=32)
    embedding_batch_size: int = Field(default=32, ge=1, le=256)
    embedding_max_document_chars: int = Field(default=6000, ge=500, le=20000)

    # Hybrid retrieval, RRF, and weighted ranking (Phase 5).
    search_vector_candidates: int = Field(default=100, ge=1, le=200)
    search_keyword_candidates: int = Field(default=100, ge=1, le=200)
    search_candidate_pool_limit: int = Field(default=150, ge=1, le=200)
    search_rrf_k: int = Field(default=60, ge=1, le=1000)
    search_rate_limit_requests: int = Field(default=30, ge=1)
    search_rate_limit_window_seconds: int = Field(default=60, ge=1)
    ranking_freshness_horizon_days: int = Field(default=730, ge=1, le=3650)
    ranking_weights: Annotated[dict[str, float], NoDecode] = Field(
        default_factory=lambda: dict(DEFAULT_RANKING_WEIGHTS)
    )

    # Saved projects, comparisons, and optional grounded AI summaries (Phase 6).
    project_view_rate_limit_requests: int = Field(default=120, ge=1)
    project_view_rate_limit_window_seconds: int = Field(default=60, ge=1)
    comparison_rate_limit_requests: int = Field(default=30, ge=1)
    comparison_rate_limit_window_seconds: int = Field(default=60, ge=1)
    summary_rate_limit_requests: int = Field(default=10, ge=1)
    summary_rate_limit_window_seconds: int = Field(default=3600, ge=1)

    # One provider seam for optional AI narratives. Disabled by default so no
    # network or model dependency exists unless explicitly configured.
    ai_provider: Literal["disabled", "ollama", "openai_compatible", "gemini"] = "disabled"
    ai_timeout_seconds: float = Field(default=30.0, gt=0, le=120)
    ai_max_retries: int = Field(default=1, ge=0, le=3)
    ai_max_output_tokens: int = Field(default=2048, ge=128, le=8192)
    ai_max_context_chars: int = Field(default=12000, ge=1000, le=50000)
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = Field(default="llama3.2", max_length=120)
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = Field(default="", max_length=120)
    openai_api_key: SecretStr | None = None
    gemini_model: str = Field(default="gemini-3.5-flash-lite", max_length=120)
    gemini_api_key: SecretStr | None = None

    @model_validator(mode="after")
    def validate_auth_settings(self) -> "Settings":
        if self.session_idle_ttl_seconds > self.session_absolute_ttl_seconds:
            raise ValueError(
                "SESSION_IDLE_TTL_SECONDS must not exceed SESSION_ABSOLUTE_TTL_SECONDS"
            )
        if self.app_env == "production" and self.auth_dev_log_tokens:
            raise ValueError("AUTH_DEV_LOG_TOKENS must be disabled in production")
        if self.app_env == "production" and not self.cookie_secure:
            raise ValueError("COOKIE_SECURE must be enabled in production")
        if self.email_provider == "smtp" and not (self.smtp_host and self.smtp_host.strip()):
            raise ValueError("SMTP_HOST must be set when EMAIL_PROVIDER=smtp")
        if self.app_env == "production" and self.email_provider != "smtp":
            raise ValueError("EMAIL_PROVIDER=smtp and SMTP_HOST must be configured in production")
        return self

    @model_validator(mode="after")
    def validate_connector_and_worker_settings(self) -> "Settings":
        if self.connector_http_max_backoff_seconds < self.connector_http_backoff_base_seconds:
            raise ValueError(
                "CONNECTOR_HTTP_MAX_BACKOFF_SECONDS must be at least "
                "CONNECTOR_HTTP_BACKOFF_BASE_SECONDS"
            )
        if self.worker_retry_max_backoff_seconds < self.worker_retry_backoff_seconds:
            raise ValueError(
                "WORKER_RETRY_MAX_BACKOFF_SECONDS must be at least WORKER_RETRY_BACKOFF_SECONDS"
            )
        return self

    @model_validator(mode="after")
    def validate_retrieval_settings(self) -> "Settings":
        if self.app_env == "production" and self.embedding_provider == "hashing":
            raise ValueError("EMBEDDING_PROVIDER=hashing is not allowed in production")
        total_weight = sum(self.ranking_weights.values())
        if abs(total_weight - 1.0) > 1e-6:
            raise ValueError("RANKING_WEIGHTS must sum to 1.0")
        return self

    @field_validator("ranking_weights", mode="before")
    @classmethod
    def parse_ranking_weights(cls, value: object) -> object:
        if isinstance(value, str):
            text = value.strip()
            if not text:
                return dict(DEFAULT_RANKING_WEIGHTS)
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    "RANKING_WEIGHTS must be a JSON object of component weights"
                ) from exc
            value = parsed
        if not isinstance(value, dict):
            return value
        merged: dict[str, object] = dict(DEFAULT_RANKING_WEIGHTS)
        for key, raw_weight in value.items():
            if not isinstance(key, str) or key not in RANKING_COMPONENT_KEYS:
                raise ValueError(f"Unknown ranking weight component: {key!r}")
            if isinstance(raw_weight, bool) or not isinstance(raw_weight, (int, float)):
                raise ValueError(f"Ranking weight for {key!r} must be a number")
            weight = float(raw_weight)
            if not 0.0 <= weight <= 1.0:
                raise ValueError(f"Ranking weight for {key!r} must be between 0 and 1")
            merged[key] = weight
        return merged

    @model_validator(mode="after")
    def validate_ai_settings(self) -> "Settings":
        if self.app_env == "production" and self.ai_provider == "disabled":
            return self
        if self.ai_provider == "ollama" and not self.ollama_model.strip():
            raise ValueError("OLLAMA_MODEL must be set when AI_PROVIDER=ollama")
        if self.ai_provider == "openai_compatible" and not self.openai_model.strip():
            raise ValueError("OPENAI_MODEL must be set when AI_PROVIDER=openai_compatible")
        if self.ai_provider == "gemini":
            if not self.gemini_model.strip():
                raise ValueError("GEMINI_MODEL must be set when AI_PROVIDER=gemini")
            if self.gemini_api_key is None:
                raise ValueError("GEMINI_API_KEY must be set when AI_PROVIDER=gemini")
        return self

    @field_validator(
        "github_token",
        "huggingface_token",
        "openai_api_key",
        "gemini_api_key",
        "smtp_password",
        "google_client_secret",
        mode="before",
    )
    @classmethod
    def normalize_optional_token(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @field_validator("google_client_id", "google_redirect_uri", mode="before")
    @classmethod
    def normalize_optional_google_string(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @field_validator("ollama_base_url", "openai_base_url")
    @classmethod
    def validate_ai_base_url(cls, value: str) -> str:
        url = value.strip()
        parsed = urlsplit(url)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                "AI base URLs must be http(s) URLs without credentials, query, or fragment"
            )
        return url.rstrip("/")

    @field_validator("worker_id", mode="before")
    @classmethod
    def normalize_worker_id(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        url = value.strip()
        if url.startswith("postgres://"):
            return "postgresql+asyncpg://" + url.removeprefix("postgres://")
        if url.startswith("postgresql://"):
            return "postgresql+asyncpg://" + url.removeprefix("postgresql://")
        if url.startswith("postgresql+asyncpg://"):
            return url
        raise ValueError("DATABASE_URL must be a PostgreSQL connection URL")

    @field_validator("cors_origins", "catalog_auto_refresh_topics", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        text = value.strip()
        if text.startswith("["):
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    "CORS_ORIGINS must be a JSON array or a comma-separated list"
                ) from exc
            return parsed
        return [origin.strip() for origin in text.split(",") if origin.strip()]

    @field_validator("log_level")
    @classmethod
    def normalize_log_level(cls, value: str) -> str:
        level = value.strip().upper()
        if level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError("LOG_LEVEL must be DEBUG, INFO, WARNING, ERROR, or CRITICAL")
        return level


@lru_cache
def get_settings() -> Settings:
    return Settings()
