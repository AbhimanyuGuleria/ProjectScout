from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    service: str
    version: str
    environment: str


class ReadinessChecks(BaseModel):
    database: Literal["ok", "unavailable"]
    pgvector: Literal["ok", "unavailable"]


class ReadyResponse(BaseModel):
    status: Literal["ready", "not_ready"]
    checks: ReadinessChecks
    pgvector_version: str | None = None
    detail: str | None = None
