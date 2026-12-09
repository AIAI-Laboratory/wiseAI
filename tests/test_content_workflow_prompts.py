from wiseai.features.content_runs.store import ContentBrief
from wiseai.features.content_runs.workflow import (
    creative_plan_prompt,
    final_copy_prompt,
    selected_skills,
)


def make_brief(post_type: str = "single_image") -> ContentBrief:
    return ContentBrief.model_validate(
        {
            "product_name": "Product",
            "objective": "Introduce the product",
            "platforms": ["Instagram"],
            "post_type": post_type,
            "audience": "Adults",
            "language": "vi",
        }
    )


def test_marketing_skills_are_selected_for_task_and_loaded_into_prompts() -> None:
    brief = make_brief("paid_ad")

    assert "ad-creative" in selected_skills(brief)
    assert "copy-editing" not in selected_skills(brief)
    assert "ad-creative" in creative_plan_prompt(brief, [])
    assert "copy-editing" in final_copy_prompt(brief, _plan())


def _plan():
    from wiseai.features.content_runs.workflow import (
        CreativePlan,
        PlatformPlan,
    )

    return CreativePlan(
        summary="A product introduction",
        platform_plans=[
            PlatformPlan(
                platform="Instagram",
                angle="Daily use",
                caption_outline="Introduce the product.",
                image_concept="A clean product scene",
                image_prompt="A clean still life.",
            )
        ],
    )
