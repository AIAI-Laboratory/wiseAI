from typing import Any

from pydantic import BaseModel, Field


class ContentRunResponse(BaseModel):
    run_id: str
    status: str
    error_code: str | None = None
    created_at: str
    expires_at: str
    warnings: list[str]
    brief: dict[str, Any]
    sources: list[dict[str, Any]] = Field(default_factory=list)
    facts: list[dict[str, Any]] = Field(default_factory=list)
    assets: list[dict[str, Any]] = Field(default_factory=list)
    creative_plan: dict[str, Any] | None = None
    generated_copy: list[dict[str, Any]] = Field(default_factory=list)
    generated_images: list[dict[str, Any]] = Field(default_factory=list)
