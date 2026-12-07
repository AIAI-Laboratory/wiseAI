from collections.abc import Mapping
from typing import Literal, cast

from pydantic import BaseModel, ConfigDict, Field

from content_pipeline.application.steps.base import StepDefinition, StepExecutor
from content_pipeline.application.steps.registry import StepRegistry
from content_pipeline.domain.contracts import (
    AnalysisInput,
    GenerateImageInput,
    GenerateImagePromptsInput,
    GenerateImagePromptsOutput,
    GeneratePostsInput,
    GeneratePostsOutput,
    InputBrief,
    NormalizedBrief,
    OptimizedBrief,
    ResearchApprovalInput,
    ResearchApprovalOutput,
    ResearchOutput,
)
from content_pipeline.domain.pipeline import StepField
from content_pipeline.domain.runs import ArtifactRef


class EmptyConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BriefOutput(InputBrief):
    pass


class ImageVariantError(BaseModel):
    code: str
    message: str


class ImageVariantResult(BaseModel):
    variant_id: str
    width: int
    height: int
    layout: str
    status: Literal["succeeded", "failed"]
    prompt: str
    artifact: ArtifactRef | None = None
    crop_applied: bool | None = None
    error: ImageVariantError | None = None
    attempt: int = 1
    platform: Literal["facebook", "instagram", "tiktok", "linkedin"] | None = None


class ImageOutput(BaseModel):
    variants: list[ImageVariantResult] = Field(min_length=1, max_length=40)


STEP_IDS = (
    "input",
    "research_web",
    "approve_research",
    "normalize_brief",
    "optimize_input",
    "generate_posts",
    "generate_image_prompts",
    "generate_image",
)
STEP_LABELS = (
    "Input",
    "Research web",
    "Approve research",
    "Normalize brief",
    "Optimize input",
    "Generate posts",
    "Generate image prompts",
    "Generate image",
)


def build_default_registry(executors: Mapping[str, StepExecutor]) -> StepRegistry:
    missing = set(STEP_IDS) - executors.keys()
    extra = executors.keys() - set(STEP_IDS)
    if missing or extra:
        problems = []
        if missing:
            problems.append(f"missing: {', '.join(sorted(missing))}")
        if extra:
            problems.append(f"unknown: {', '.join(sorted(extra))}")
        raise ValueError(f"invalid step executors ({'; '.join(problems)})")

    definitions = (
        (
            "input",
            "input",
            InputBrief,
            BriefOutput,
            (
                StepField(
                    name="brief",
                    label="Brief",
                    kind="textarea",
                    required=True,
                    default=None,
                ),
            ),
        ),
        ("research_web", "research", InputBrief, ResearchOutput, ()),
        (
            "approve_research",
            "approval",
            ResearchApprovalInput,
            ResearchApprovalOutput,
            (),
        ),
        ("normalize_brief", "llm", AnalysisInput, NormalizedBrief, ()),
        ("optimize_input", "transform", NormalizedBrief, OptimizedBrief, ()),
        ("generate_posts", "llm", GeneratePostsInput, GeneratePostsOutput, ()),
        (
            "generate_image_prompts",
            "llm",
            GenerateImagePromptsInput,
            GenerateImagePromptsOutput,
            (),
        ),
        (
            "generate_image",
            "image",
            GenerateImageInput,
            ImageOutput,
            (
                StepField(
                    name="size",
                    label="Size",
                    kind="select",
                    required=True,
                    default="1024x1024",
                    options=("1024x1024",),
                ),
                StepField(
                    name="n", label="Images", kind="number", required=True, default=1
                ),
            ),
        ),
    )
    registry = StepRegistry()
    for position, (step_id, step_type, input_model, output_model, fields) in enumerate(
        definitions, 1
    ):
        registry.register(
            StepDefinition(
                step_id=step_id,
                label=STEP_LABELS[position - 1],
                position=position,
                step_type=step_type,
                version=1,
                input_model=cast(type[BaseModel], input_model),
                output_model=cast(type[BaseModel], output_model),
                config_model=EmptyConfig,
                fields=fields,
                execute=executors[step_id],
            )
        )
    return registry
