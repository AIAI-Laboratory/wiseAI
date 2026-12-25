"""Create distinct image prompts for parallel multi-image runs."""
import json
import re
from dataclasses import dataclass
from typing import Literal

from pydantic import ValidationError

from .generation_prompts import BannerCopy


class PromptBatchError(ValueError):
    """The text model did not return the requested distinct image prompts."""


@dataclass(frozen=True)
class PromptBatchPlan:
    prompts: list[str]
    kol_gender: Literal["female", "male"]
    banner_copy: BannerCopy | None


def build_prompt_plan(
    brief: str, count: int, aspect: str, *, banner_required: bool | None = None,
) -> tuple[str, str]:
    banner_required = count == 5 or bool(banner_required)
    if count == 5:
        shots = (
            "Use prompt 1 for a wide banner/hero composition. Use prompts 2–5 for four distinct square compositions: "
            "front three-quarter portrait, side/profile portrait, close-up facial detail, and a simple lifestyle/alternate angle. "
            "Only substitute a product-detail view when the user explicitly requests it. The application fixes these output formats, "
            "so do not preserve conflicting aspect-ratio or pixel-size requests from the brief."
        )
    elif banner_required:
        shots = f"Create one distinct {aspect} vertical banner/poster composition."
    else:
        shots = f"Create {count} distinct compositions at the same requested aspect ratio ({aspect})."
    request = f"Create {count} separate image-generation prompts from this user brief.\n\nUSER BRIEF:\n{brief.strip()}"
    banner_instruction = (
        "The banner image prompt must request a clean, text-free background and leave the lower-left area unobstructed; "
        "the application composites bannerCopy after image generation. Extract any explicit headline/supporting copy from the user brief exactly, "
        "remove square brackets, and preserve its language. If no copy is supplied, write a concise Vietnamese headline and, "
        "only when supported by known product facts, an optional supporting line. Never invent claims, ingredients, SPF values, "
        "certifications, discounts or results. Return this copy separately in bannerCopy. Prompts for every non-banner image must contain "
        "no added text/typography and keep existing packaging text only."
        if banner_required else
        "Add no added text/typography to these images; preserve existing package lettering only."
    )
    banner_schema = ',"bannerCopy":{"headline":"...","supporting":"..."}' if banner_required else ""
    response_shape = f'{{"kolGender":"female|male"{banner_schema},"prompts":["..."]}}'
    instructions = (
        "You are a commercial image art director. Return standalone image prompts, not images or explanations. "
        "The uploaded product image(s) are authoritative for product identity and packaging; when the brief names a different product, "
        "ignore that product detail and keep only the brief's concept, style, lighting, camera and composition. "
        "When a person is a requested subject, make the face/identity the primary visual priority: keep it recognizable, unobstructed and clearly visible. "
        "Honor an explicitly requested full-body or product-hero framing without letting incidental details take over. "
        "Treat clothing, accessories, props, background, beauty swatches, callout panels and extra views as secondary; include them only when the brief explicitly requests them or they are essential to the concept. "
        "Do not infer a detail board, inventory, extra poses or collage from reference images alone. Keep unrequested surroundings simple. "
        "Keep the same selected KOL face and body proportions in every shot; hairstyle and makeup may change to follow the user's concept. "
        "Every prompt must preserve explicit constraints and reference-image roles. Vary composition and camera angle meaningfully; "
        "do not change the subject into another concept. "
        "Choose one KOL for the entire set: use male only when the product is clearly designed or marketed for men; otherwise use female. "
        "When references are attached, judge product suitability from the product and brief, not merely the gender of a person visible in a reference. "
        f"{shots} {banner_instruction} Do not add unsupported factual product claims. Avoid repeating a prompt. "
        f"Return only valid JSON in this form: {response_shape}. "
        "Include exactly the requested number of non-empty prompts."
    )
    return request, instructions


def parse_prompt_plan(
    raw: str,
    count: int,
    *,
    banner_required: bool | None = None,
    explicit_banner_copy: BannerCopy | None = None,
) -> PromptBatchPlan:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise PromptBatchError("The prompt planner did not return JSON")
    try:
        payload = json.loads(text[start : end + 1])
        prompts = payload.get("prompts") if isinstance(payload, dict) else None
    except (json.JSONDecodeError, TypeError) as error:
        raise PromptBatchError("The prompt planner returned invalid JSON") from error
    if not isinstance(prompts, list) or len(prompts) != count:
        raise PromptBatchError(f"The prompt planner must return exactly {count} prompts")
    normalized = []
    for prompt in prompts:
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt.strip()) > 6000:
            raise PromptBatchError("Every planned image prompt must be non-empty and at most 6,000 characters")
        normalized.append(" ".join(prompt.casefold().split()))
    if len(set(normalized)) != count:
        raise PromptBatchError("Every planned image prompt must be distinct")
    kol_gender = payload.get("kolGender", "female")
    if not isinstance(kol_gender, str) or kol_gender.casefold().strip() != "male":
        kol_gender = "female"
    banner_required = count == 5 or bool(banner_required)
    banner_copy = None
    if banner_required:
        if explicit_banner_copy is not None:
            banner_copy = explicit_banner_copy
        else:
            try:
                banner_copy = BannerCopy.model_validate(payload.get("bannerCopy"))
            except (ValidationError, TypeError, ValueError) as error:
                raise PromptBatchError("The prompt planner must return valid banner copy") from error
    return PromptBatchPlan([prompt.strip() for prompt in prompts], kol_gender, banner_copy)
