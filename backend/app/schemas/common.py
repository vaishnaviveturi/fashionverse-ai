"""Shared API response and pagination schemas."""

from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


class APIResponse(BaseModel, Generic[T]):
    model_config = ConfigDict(extra="forbid")

    ok: bool = True
    message: str = "OK"
    data: T


class HealthStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str
    app: str
    environment: str
    database_mode: str
    integrations: dict[str, bool]
    unresolved_requirements: list[str]
