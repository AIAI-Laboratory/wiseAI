"""Pure request mapping for CKEY's OpenAI-compatible Images API."""
import math
from typing import Any

SIZES: dict[str, dict[str, tuple[int, int]]] = {
    "1k": {
        "1:1": (1024, 1024), "4:3": (1184, 896), "3:4": (896, 1184), "4:5": (1024, 1280),
        "3:2": (1248, 832), "2:3": (832, 1248), "16:9": (1376, 768), "9:16": (768, 1376),
    },
    "2k": {
        "1:1": (2048, 2048), "4:3": (2400, 1792), "3:4": (1792, 2400), "4:5": (2048, 2560),
        "3:2": (2528, 1696), "2:3": (1696, 2528), "16:9": (2560, 1440), "9:16": (1440, 2560),
    },
}
QUALITY = {"fast": "low", "standard": "medium", "best": "high"}
IMAGE_LIMIT = 10


def _matched_size(width: int, height: int, size: str) -> str:
    width, height = max(width, 1), max(height, 1)
    ratio = width / height
    if ratio < 1 / 3 or ratio > 3:
        return "auto"
    cap = 2560 if size == "2k" else 1536
    target_pixels = 4_194_304 if size == "2k" else 1_048_576
    scale = min(math.sqrt(target_pixels / (width * height)), cap / max(width, height))
    output_width = min(cap, max(16, round(width * scale / 16) * 16))
    output_height = min(cap, max(16, round(height * scale / 16) * 16))
    return f"{output_width}x{output_height}"


def image_size(aspect: str, size: str, first_input_size: tuple[int, int] | None = None) -> str:
    """Map the UI's aspect and resolution choices to an API-supported custom pixel size."""
    if aspect == "auto":
        if first_input_size:
            return _matched_size(*first_input_size, size)
        return "2048x2048" if size == "2k" else "1024x1024"
    if aspect not in SIZES["1k"]:
        raise ValueError("Unsupported aspect ratio")
    width, height = SIZES["2k" if size == "2k" else "1k"][aspect]
    return f"{width}x{height}"


def image_endpoint(image_count: int, allow_multiple: bool) -> str:
    """Pick the documented CKEY image route and guard unverified multi-image edits."""
    if image_count < 0 or image_count > IMAGE_LIMIT:
        raise ValueError(f"Use at most {IMAGE_LIMIT} input images")
    if image_count > 1 and not allow_multiple:
        raise ValueError(
            "CKEY docs only confirm one image per edit request. Enable CKEY_IMAGE_EDIT_MULTI_IMAGE only if the selected model supports repeated image fields."
        )
    return "/images/edits" if image_count else "/images/generations"


def build_chat_request(model: str, prompt: str, image_urls: list[str], instructions: str) -> dict[str, Any]:
    """Build a CKEY Chat Completions request with optional vision context."""
    content: list[dict[str, Any]] = [{"type": "text", "text": prompt.strip()}]
    content.extend({"type": "image_url", "image_url": {"url": image}} for image in image_urls)
    return {
        "model": model,
        "messages": [
            {"role": "system", "content": instructions},
            {"role": "user", "content": content},
        ],
        "stream": False,
    }


def build_image_request(
    *, model: str, prompt: str, aspect: str, size: str, quality: str,
    count: int, transparent: bool, avoid: str,
    first_input_size: tuple[int, int] | None = None,
) -> dict[str, Any]:
    """Build shared JSON/form fields for CKEY image generation or edit requests."""
    text = prompt.strip()
    if avoid.strip():
        text = f"{text}\n\nAvoid: {avoid.strip()}"
    body: dict[str, Any] = {
        "model": model,
        "prompt": text,
        "size": image_size(aspect, size, first_input_size),
        "quality": QUALITY.get(quality, "medium"),
        "n": max(1, min(4, int(count))),
        "output_format": "png",
        "background": "transparent" if transparent else "opaque",
    }
    return body
