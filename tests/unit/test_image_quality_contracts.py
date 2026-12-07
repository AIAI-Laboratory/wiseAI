import pytest
from pydantic import ValidationError

from content_pipeline.domain.contracts import (
    ContentRunOptions,
    GenerateImagePromptsOutput,
    ImagePrompt,
    ImageVariantSpec,
    PostTarget,
)


def test_2k_image_specs_and_forty_variants_are_supported() -> None:
    target = PostTarget(platform="facebook", format="feed", target_chars=1200)
    variants = [
        ImageVariantSpec(
            variant_id=f"image-{index}",
            width=2560,
            height=1440,
            layout="Landscape",
            platform="facebook",
        )
        for index in range(40)
    ]
    options = ContentRunOptions(platforms=[target], image_variants=variants)
    prompts = GenerateImagePromptsOutput(
        prompts=[
            ImagePrompt(variant_id=variant.variant_id, prompt="Clear product image")
            for variant in variants
        ]
    )

    assert len(options.image_variants) == 40
    assert len(prompts.prompts) == 40
    with pytest.raises(ValidationError):
        ImageVariantSpec(
            variant_id="too-wide",
            width=2561,
            height=1440,
            layout="Landscape",
            platform="facebook",
        )
    with pytest.raises(ValidationError):
        ContentRunOptions(platforms=[target], image_variants=[*variants, variants[0]])
