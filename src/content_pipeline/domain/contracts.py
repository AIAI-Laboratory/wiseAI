from datetime import datetime
from typing import Literal
from urllib.parse import urlsplit

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    computed_field,
    field_validator,
    model_validator,
)

from content_pipeline.domain.runs import ArtifactRef


class ResearchSource(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    source_id: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=500)
    url: str = Field(min_length=1, max_length=4_000)
    excerpt: str = Field(min_length=1, max_length=20_000)
    retrieved_at: datetime

    @field_validator("source_id", "title", "url", "excerpt")
    @classmethod
    def citation_text_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("citation fields must not be blank")
        return value

    @field_validator("url")
    @classmethod
    def citation_url_must_be_http(cls, value: str) -> str:
        try:
            parsed = urlsplit(value)
            parsed.port
        except ValueError as error:
            raise ValueError(
                "citation URL must be a valid absolute HTTP(S) URL"
            ) from error
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("citation URL must be a valid absolute HTTP(S) URL")
        return value


class ResearchOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    summary: str = Field(min_length=1, max_length=20_000)
    sources: list[ResearchSource]

    @field_validator("summary")
    @classmethod
    def summary_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("summary must not be blank")
        return value


class ResearchApprovalInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    research: ResearchOutput


class ResearchApprovalOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    approved: bool
    research: ResearchOutput
    rejection_reason: str | None = Field(default=None, max_length=2_000)
    resource_artifact: ArtifactRef | None = None

    @field_validator("rejection_reason")
    @classmethod
    def rejection_reason_not_blank(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("rejection_reason must not be blank")
        return value


class InputBrief(BaseModel):
    model_config = ConfigDict(extra="forbid")
    brief: str = Field(min_length=1, max_length=20_000)

    @field_validator("brief")
    @classmethod
    def brief_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("brief must not be blank")
        return value


class AnalysisInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    idea: InputBrief
    approved_research: ResearchApprovalOutput

    @field_validator("approved_research")
    @classmethod
    def research_must_be_approved(
        cls, value: ResearchApprovalOutput
    ) -> ResearchApprovalOutput:
        if not value.approved:
            raise ValueError("analysis requires explicitly approved research")
        return value


class NormalizedBrief(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topic: str
    audience: str
    objective: str
    key_message: str
    visual_direction: str
    constraints: list[str]

    @field_validator(
        "topic", "audience", "objective", "key_message", "visual_direction"
    )
    @classmethod
    def required_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("value must not be blank")
        return value


class OptimizedBrief(NormalizedBrief):
    optimized_brief: str

    @field_validator("optimized_brief")
    @classmethod
    def optimized_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("optimized_brief must not be blank")
        return value


class PostTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")

    platform: Literal["facebook", "instagram", "tiktok", "linkedin"]
    format: Literal["feed", "carousel"]
    target_chars: int = Field(ge=1, le=20_000, strict=True)


class ImageVariantSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    variant_id: str = Field(min_length=1, max_length=100)
    width: int = Field(ge=256, le=2560, strict=True)
    height: int = Field(ge=256, le=2560, strict=True)
    layout: str = Field(min_length=1, max_length=500)
    platform: Literal["facebook", "instagram", "tiktok", "linkedin"] | None = None

    @field_validator("variant_id", "layout")
    @classmethod
    def text_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("value must not be blank")
        return value


class ContentRunOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    platforms: list[PostTarget] = Field(min_length=1, max_length=4)
    image_variants: list[ImageVariantSpec] = Field(min_length=1, max_length=40)

    @model_validator(mode="after")
    def require_unique_targets(self) -> "ContentRunOptions":
        if len({target.platform for target in self.platforms}) != len(self.platforms):
            raise ValueError("platforms must be unique")
        variant_ids = [variant.variant_id for variant in self.image_variants]
        if len(set(variant_ids)) != len(variant_ids):
            raise ValueError("image variant IDs must be unique")
        return self


class GeneratePostsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    optimized_brief: OptimizedBrief
    platforms: list[PostTarget] = Field(max_length=4)

    @model_validator(mode="after")
    def require_unique_platforms(self) -> "GeneratePostsInput":
        platforms = [target.platform for target in self.platforms]
        if len(set(platforms)) != len(platforms):
            raise ValueError("platforms must be unique")
        return self


class PlatformCopyDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    caption: str = Field(min_length=1, max_length=20_000)
    hashtags: list[str] = Field(max_length=30)
    cta: str | None = Field(default=None, max_length=2_000)

    @field_validator("caption")
    @classmethod
    def caption_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("caption must not be blank")
        return value


class PlatformFailure(BaseModel):
    model_config = ConfigDict(extra="forbid")

    platform: Literal["facebook", "instagram", "tiktok", "linkedin"]
    code: str
    message: str
    attempts: int = Field(ge=1)


class PlatformPost(BaseModel):
    model_config = ConfigDict(extra="forbid")

    platform: Literal["facebook", "instagram", "tiktok", "linkedin"]
    format: Literal["feed", "carousel"]
    target_chars: int = Field(ge=1, le=20_000, strict=True)
    text: str = Field(min_length=1, max_length=20_000)

    @field_validator("text")
    @classmethod
    def post_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("text must not be blank")
        return value

    @computed_field  # type: ignore[prop-decorator]
    @property
    def actual_chars(self) -> int:
        return len(self.text)


class GeneratePostsOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    posts: list[PlatformPost] = Field(max_length=4)
    failures: list[PlatformFailure] = Field(default_factory=list, max_length=4)

    @model_validator(mode="after")
    def require_unique_platforms(self) -> "GeneratePostsOutput":
        platforms = [post.platform for post in self.posts]
        failed = [failure.platform for failure in self.failures]
        if len(set(platforms + failed)) != len(platforms) + len(failed):
            raise ValueError("posts and failures must contain unique platforms")
        return self


class GenerateImagePromptsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    optimized_brief: OptimizedBrief
    posts: list[PlatformPost] = Field(max_length=4)
    image_variants: list[ImageVariantSpec] = Field(min_length=1, max_length=40)


class ImagePrompt(BaseModel):
    model_config = ConfigDict(extra="forbid")

    variant_id: str = Field(min_length=1, max_length=100)
    prompt: str = Field(min_length=1, max_length=20_000)
    platform: Literal["facebook", "instagram", "tiktok", "linkedin"] | None = None
    status: Literal["succeeded"] = "succeeded"
    attempts: int = Field(default=1, ge=1, le=10, strict=True)

    @field_validator("variant_id", "prompt")
    @classmethod
    def text_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("value must not be blank")
        return value


class ImagePromptFailure(BaseModel):
    model_config = ConfigDict(extra="forbid")

    platform: Literal["facebook", "instagram", "tiktok", "linkedin"]
    code: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1, max_length=500)
    attempts: int = Field(ge=1, le=10, strict=True)


class GenerateImagePromptsOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompts: list[ImagePrompt] = Field(max_length=40)
    failures: list[ImagePromptFailure] = Field(default_factory=list, max_length=4)

    @model_validator(mode="after")
    def require_unique_variants(self) -> "GenerateImagePromptsOutput":
        variant_ids = [item.variant_id for item in self.prompts]
        if len(set(variant_ids)) != len(variant_ids):
            raise ValueError("prompts must contain unique variant IDs")
        if not self.prompts and not self.failures:
            raise ValueError("output requires prompts or platform failures")
        return self


class GenerateImageInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompts: list[ImagePrompt] = Field(max_length=40)
    prompt_failures: list[ImagePromptFailure] = Field(
        default_factory=list, max_length=4
    )
    image_variants: list[ImageVariantSpec] = Field(min_length=1, max_length=40)

    @model_validator(mode="after")
    def require_matching_variants(self) -> "GenerateImageInput":
        prompt_ids = [item.variant_id for item in self.prompts]
        variant_ids = [item.variant_id for item in self.image_variants]
        failed_platforms = {item.platform for item in self.prompt_failures}
        covered_ids = set(prompt_ids) | {
            item.variant_id
            for item in self.image_variants
            if item.platform in failed_platforms
        }
        if len(set(prompt_ids)) != len(prompt_ids) or covered_ids != set(variant_ids):
            raise ValueError(
                "every image variant must have a prompt or platform failure"
            )
        if prompt_ids != [
            item.variant_id
            for item in self.image_variants
            if item.variant_id in set(prompt_ids)
        ]:
            raise ValueError("prompts must match image variants in order")
        return self
