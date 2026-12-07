from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from content_pipeline.domain import contracts
from content_pipeline.domain.contracts import (
    GenerateImageInput,
    GenerateImagePromptsOutput,
    GeneratePostsOutput,
    ImagePrompt,
    ImagePromptFailure,
    InputBrief,
    NormalizedBrief,
    OptimizedBrief,
    PlatformPost,
)


def test_input_brief_requires_nonempty_bounded_brief() -> None:
    assert InputBrief(brief="Write an article").brief == "Write an article"
    for brief in ("", "   ", "x" * 20_001):
        with pytest.raises(ValidationError):
            InputBrief(brief=brief)


def test_normalized_brief_rejects_empty_required_strings() -> None:
    data = dict(
        topic="Topic",
        audience="Readers",
        objective="Inform",
        key_message="Key",
        visual_direction="Visual",
        constraints=[],
    )
    assert NormalizedBrief.model_validate(data).topic == "Topic"
    for field in ("topic", "audience", "objective", "key_message", "visual_direction"):
        with pytest.raises(ValidationError):
            NormalizedBrief.model_validate({**data, field: " "})


def test_optimized_brief_keeps_normalized_fields_and_requires_text() -> None:
    data = dict(
        topic="Topic",
        audience="Readers",
        objective="Inform",
        key_message="Key",
        visual_direction="Visual",
        constraints=[],
        optimized_brief="Use this",
    )
    assert OptimizedBrief.model_validate(data).optimized_brief == "Use this"


def test_prompt_output_requires_one_to_ten_unique_variant_prompts() -> None:
    prompts = [
        ImagePrompt(variant_id="hero", prompt="A product scene"),
        ImagePrompt(variant_id="square", prompt="A second scene"),
    ]
    assert GenerateImagePromptsOutput(prompts=prompts).prompts == prompts
    partial = GenerateImagePromptsOutput(
        prompts=[],
        failures=[
            ImagePromptFailure(
                platform="instagram",
                code="prompt_generation_failed",
                message="Image prompt generation failed",
                attempts=2,
            )
        ],
    )
    assert partial.failures[0].attempts == 2
    for invalid in (
        [],
        prompts * 6,
        [{"variant_id": "hero", "prompt": " "}],
    ):
        with pytest.raises(ValidationError):
            GenerateImagePromptsOutput.model_validate({"prompts": invalid})
    with pytest.raises(ValidationError):
        GenerateImagePromptsOutput(
            prompts=[
                ImagePrompt(variant_id="hero", prompt="First"),
                ImagePrompt(variant_id="hero", prompt="Duplicate"),
            ]
        )


def test_platform_post_exposes_actual_character_count_and_unique_outputs() -> None:
    post = PlatformPost(
        platform="facebook", format="feed", target_chars=1200, text="A complete post"
    )
    assert post.actual_chars == len(post.text)
    assert post.model_dump()["actual_chars"] == len(post.text)
    assert GeneratePostsOutput(posts=[post]).posts == [post]
    with pytest.raises(ValidationError):
        GeneratePostsOutput(posts=[post, post])


def test_image_input_requires_one_prompt_for_each_variant() -> None:
    variants = [
        contracts.ImageVariantSpec(
            variant_id="hero", width=1200, height=800, layout="Wide hero"
        ),
        contracts.ImageVariantSpec(
            variant_id="square", width=1024, height=1024, layout="Square"
        ),
    ]
    prompts = [
        ImagePrompt(variant_id="hero", prompt="Wide product scene"),
        ImagePrompt(variant_id="square", prompt="Centered product scene"),
    ]
    assert (
        GenerateImageInput(prompts=prompts, image_variants=variants).prompts == prompts
    )
    with pytest.raises(ValidationError):
        GenerateImageInput(prompts=prompts[:1], image_variants=variants)
    with pytest.raises(ValidationError):
        GenerateImageInput(prompts=prompts, image_variants=variants[:1])


@pytest.mark.parametrize("platform", ["facebook", "instagram", "tiktok", "linkedin"])
def test_post_target_accepts_supported_platform_and_length_goal(
    platform: str,
) -> None:
    target = contracts.PostTarget.model_validate(
        {"platform": platform, "format": "feed", "target_chars": 1200}
    )

    assert target.platform == platform
    assert target.target_chars == 1200


def test_post_target_rejects_unsupported_platform_format_and_length() -> None:
    valid = {"platform": "facebook", "format": "feed", "target_chars": 1200}
    invalid_targets = (
        {**valid, "platform": "snapchat"},
        {**valid, "format": "story"},
        {**valid, "target_chars": 0},
        {**valid, "target_chars": 20_001},
    )

    for target in invalid_targets:
        with pytest.raises(ValidationError):
            contracts.PostTarget.model_validate(target)


def test_image_variant_rejects_invalid_dimensions_and_blank_layout() -> None:
    valid = {"variant_id": "hero", "width": 1024, "height": 1024, "layout": "Hero"}
    invalid_variants = (
        {**valid, "width": 255},
        {**valid, "height": 2561},
        {**valid, "layout": " "},
        {**valid, "layout": "x" * 501},
    )

    for variant in invalid_variants:
        with pytest.raises(ValidationError):
            contracts.ImageVariantSpec.model_validate(variant)


def test_content_run_options_rejects_duplicate_channels_and_variant_ids() -> None:
    target = {"platform": "facebook", "format": "feed", "target_chars": 1200}
    variant = {"variant_id": "hero", "width": 1024, "height": 1024, "layout": "Hero"}

    with pytest.raises(ValidationError):
        contracts.ContentRunOptions.model_validate(
            {"platforms": [target, target], "image_variants": [variant]}
        )
    with pytest.raises(ValidationError):
        contracts.ContentRunOptions.model_validate(
            {"platforms": [target], "image_variants": [variant, variant]}
        )
    with pytest.raises(ValidationError):
        contracts.ContentRunOptions.model_validate(
            {"platforms": [target], "image_variants": []}
        )


def test_research_source_requires_citation_metadata_and_http_url() -> None:
    source = contracts.ResearchSource(
        source_id="source-1",
        title="Primary report",
        url="https://example.com/report",
        excerpt="A cited excerpt.",
        retrieved_at=datetime(2026, 12, 5, tzinfo=UTC),
    )
    assert source.url == "https://example.com/report"
    assert contracts.ResearchOutput(summary="Evidence summary", sources=[source])

    for invalid in (
        {"title": " "},
        {"excerpt": ""},
        {"url": "javascript:alert(1)"},
        {"url": "https://"},
        {"url": "https://example.com:bad"},
        {"source_id": ""},
    ):
        data = {
            "source_id": "source-1",
            "title": "Primary report",
            "url": "https://example.com/report",
            "excerpt": "A cited excerpt.",
            "retrieved_at": datetime(2026, 12, 5, tzinfo=UTC),
        }
        with pytest.raises(ValidationError):
            contracts.ResearchSource.model_validate({**data, **invalid})


def test_research_approval_contract_keeps_original_idea_and_research_together() -> None:
    research = contracts.ResearchOutput(summary="Evidence summary", sources=[])
    approved = contracts.ResearchApprovalOutput(
        approved=True,
        research=research,
    )
    analysis_input = contracts.AnalysisInput(
        idea=InputBrief(brief="Original campaign idea"),
        approved_research=approved,
    )
    assert analysis_input.idea.brief == "Original campaign idea"
    assert analysis_input.approved_research.research == research
