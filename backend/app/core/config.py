import json
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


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
        return self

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

    @field_validator("cors_origins", mode="before")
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
