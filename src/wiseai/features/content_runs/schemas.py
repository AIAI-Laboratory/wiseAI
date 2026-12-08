from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from wiseai.features.common import RequestModel


class Phase2Request(RequestModel):
    approve_phase_1: Literal[True] = Field(
        title="Duyệt giai đoạn 1", description="Phải là true để xác nhận đã duyệt."
    )
    authorize_text_model: Literal[True] = Field(
        title="Cho phép gọi mô hình văn bản",
        description="Phải là true để cho phép tạo kế hoạch bằng mô hình văn bản.",
    )


class Phase3Request(RequestModel):
    approve_plan: Literal[True] = Field(
        title="Duyệt kế hoạch",
        description="Phải là true để xác nhận đã duyệt kế hoạch.",
    )
    authorize_provider_calls: Literal[True] = Field(
        title="Cho phép gọi nhà cung cấp",
        description="Phải là true để cho phép tạo nội dung và hình ảnh.",
    )
    image_platforms: list[str] = Field(
        min_length=1,
        max_length=3,
        title="Nền tảng cần tạo ảnh",
        description="Chọn từ 1 đến 3 nền tảng có trong kế hoạch đã duyệt.",
    )

    @field_validator("image_platforms")
    @classmethod
    def validate_image_platforms(cls, platforms: list[str]) -> list[str]:
        if len(set(platforms)) != len(platforms) or any(
            not platform.strip() or len(platform) > 50 for platform in platforms
        ):
            raise ValueError("image_platforms must be unique non-blank names")
        return platforms


class ContentRunResponse(BaseModel):
    run_id: str
    phase: int
    status: str
    error_code: str | None = None
    created_at: str
    expires_at: str
    warnings: list[str]
    phase_statuses: dict[str, str] = Field(default_factory=dict)
    phase_metadata: dict[str, dict[str, str]] = Field(default_factory=dict)
    caller_intent: dict[str, Any] = Field(default_factory=dict)
    brief: dict[str, Any]
    artifacts: list[str]
    sources: list[dict[str, Any]] = Field(default_factory=list)
    facts: list[dict[str, Any]] = Field(default_factory=list)
    assets: list[dict[str, Any]] = Field(default_factory=list)
    creative_plan: dict[str, Any] | None = None
    generated_copy: list[dict[str, Any]] = Field(default_factory=list)
    generated_images: list[dict[str, Any]] = Field(default_factory=list)
