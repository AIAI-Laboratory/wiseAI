"""Shared product-reference and typography rules for generated shot prompts."""
import re

from pydantic import BaseModel, ConfigDict, Field, field_validator


class BannerCopy(BaseModel):
    """Short, validated copy to render on a banner image."""

    model_config = ConfigDict(extra="ignore")

    headline: str = Field(min_length=1, max_length=120)
    supporting: str = Field(default="", max_length=160)

    @field_validator("headline", "supporting", mode="before")
    @classmethod
    def normalize_copy(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("banner copy must be text")
        return " ".join(value.replace("[", "").replace("]", "").split())


def extract_explicit_banner_copy(brief: str) -> BannerCopy | None:
    """Extract explicitly labeled headline/supporting text without relying on planner paraphrase."""
    def value_for(labels: str) -> str:
        match = re.search(
            rf"(?im)^\s*(?:{labels})\s*:\s*(?:\[([^]\n]+)\]|\"([^\"\n]+)\"|'([^'\n]+)'|([^\n]+))\s*$",
            brief,
        )
        if not match:
            return ""
        return next((value for value in match.groups() if value is not None), "").strip()

    headline = value_for(r"main\s+text|main\s+headline|headline|tiêu đề chính")
    if not headline:
        return None
    supporting = value_for(r"supporting\s+text|supporting\s+copy|subheadline|tagline|text phụ")
    try:
        return BannerCopy(headline=headline, supporting=supporting)
    except ValueError:
        return None


def apply_generation_rules(
    prompt: str,
    *,
    product_reference_count: int,
    banner_copy: BannerCopy | None = None,
    is_banner: bool = False,
) -> str:
    """Append authoritative product and visible-text constraints to one shot prompt."""
    if product_reference_count < 0:
        raise ValueError("product_reference_count cannot be negative")
    if is_banner and banner_copy is None:
        raise ValueError("banner prompts require validated banner copy")

    rules: list[str] = []
    if product_reference_count:
        last_product = product_reference_count
        rules.append(
            "PRODUCT REFERENCE LOCK: The original user-uploaded product input image(s) "
            f"1–{last_product} are the authoritative source of truth for product identity, packaging and any worn garment. "
            "If the written brief names or describes a different product, ignore conflicting product names, "
            "category, brand, package shape, cap, label, colors, and printed details; use the uploaded item instead. "
            "For apparel, preserve its exact silhouette, cut, coverage, color, fabric appearance, pattern, straps, seams, "
            "ruffle layers, trim, bow/closure type, and the count and placement of each detail. "
            "Do not add, remove, move, recolor, resize or simplify garment details; keep the same garment in every shot. "
            "Keep the user's concept, style, camera, lighting and setting, adapting them to the uploaded product. "
            "Do not invent product claims or alter the package. A separate KOL reference is for the person only."
        )

    if is_banner:
        assert banner_copy is not None
        rules.append(
            "BANNER BACKGROUND LOCK: Generate a clean, text-free background only. Leave the lower-left area uncluttered "
            "for a separate local typography pass. Do not draw letters, words, pseudo-text, captions, badges, logos, CTA, price, or watermark. "
            "The validated headline and supporting line are composited after image generation, so do not approximate or rewrite them. "
            "Keep the lower-left text area clear of the product and KOL; preserve text already printed on the packaging only as product detail."
        )
    else:
        rules.append(
            "NO ADDED TEXT: Do not add any new typography, headline, caption, badge, logo, CTA, price, or watermark. "
            "Preserve text already printed on the packaging as product detail; do not invent or rewrite packaging text."
        )

    return "\n\n".join([prompt.strip(), *rules])


def detect_requested_aspect(brief: str) -> str | None:
    """Return one unambiguous supported aspect ratio explicitly named in a brief."""
    ratios = re.findall(r"\b(1\s*:\s*1|4\s*:\s*3|3\s*:\s*4|4\s*:\s*5|3\s*:\s*2|2\s*:\s*3|16\s*:\s*9|9\s*:\s*16)\b", brief)
    normalized = {re.sub(r"\s+", "", ratio) for ratio in ratios}
    return next(iter(normalized)) if len(normalized) == 1 else None


def is_banner_brief(brief: str) -> bool:
    """Detect a single-output poster/banner brief that needs a copy-planning step."""
    return bool(re.search(
        r"\b(?:banner|poster|ad|advert(?:isement|ising)?|flyer|billboard|key visual)\b|"
        r"\b(?:áp phích|quảng cáo|banner|poster)\b|"
        r"^\s*(?:main text|headline|supporting text|tagline)\s*:",
        brief,
        re.IGNORECASE | re.MULTILINE,
    ))
