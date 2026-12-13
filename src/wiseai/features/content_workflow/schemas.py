from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from wiseai.features.common import RequestModel
from wiseai.features.intake.schemas import NormalizedInput

ContentPlatform = Literal["Instagram", "Facebook", "TikTok", "LinkedIn"]


class ResearchSource(RequestModel):
    source_id: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=500)
    url: str = Field(min_length=1, max_length=2048)
    content: str = Field(max_length=4000)


class ResearchContext(RequestModel):
    summary: str | None = Field(default=None, max_length=20000)
    sources: list[ResearchSource] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def source_ids_are_unique(self) -> "ResearchContext":
        source_ids = [source.source_id for source in self.sources]
        if len(source_ids) != len(set(source_ids)):
            raise ValueError("Research source identifiers must be unique.")
        return self


class PostBrief(RequestModel):
    objective: str = Field(min_length=1, max_length=2000)
    platform: ContentPlatform
    language: str = Field(min_length=1, max_length=100)
    product_name: str | None = Field(default=None, max_length=500)
    audience: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=3000)
    normalized_input: NormalizedInput | None = None
    research: ResearchContext | None = None

    @model_validator(mode="after")
    def context_size_is_bounded(self) -> "PostBrief":
        if len(self.model_dump_json(exclude_none=True)) > 100000:
            raise ValueError("The post brief exceeds the supported context size.")
        return self


class ContentPlanRequest(RequestModel):
    brief: PostBrief


class GeneratedOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ClaimForReview(GeneratedOutput):
    text: str = Field(min_length=1, max_length=1000)
    source_ids: list[str] = Field(default_factory=list, max_length=20)


class CreativePlan(GeneratedOutput):
    angle: str = Field(min_length=1, max_length=1000)
    key_message: str = Field(min_length=1, max_length=2000)
    outline: list[str] = Field(min_length=1, max_length=8)
    visual_direction: str = Field(min_length=1, max_length=2000)
    call_to_action: str | None = Field(default=None, max_length=500)
    claims_for_review: list[ClaimForReview] = Field(default_factory=list, max_length=20)
    unresolved_risks: list[str] = Field(default_factory=list, max_length=20)


class ContentDraftRequest(RequestModel):
    brief: PostBrief
    plan: CreativePlan

    @model_validator(mode="after")
    def context_size_is_bounded(self) -> "ContentDraftRequest":
        context_size = len(self.brief.model_dump_json(exclude_none=True))
        context_size += len(self.plan.model_dump_json(exclude_none=True))
        if context_size > 120000:
            raise ValueError(
                "The post draft request exceeds the supported context size."
            )
        return self


class PostDraft(GeneratedOutput):
    caption: str = Field(min_length=1, max_length=5000)
    call_to_action: str | None = Field(default=None, max_length=500)
    hashtags: list[str] = Field(default_factory=list, max_length=20)
    on_image_text: str | None = Field(default=None, max_length=500)
    claims_for_review: list[ClaimForReview] = Field(default_factory=list, max_length=20)
    unresolved_risks: list[str] = Field(default_factory=list, max_length=20)
