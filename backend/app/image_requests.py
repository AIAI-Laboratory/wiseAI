"""Pure request mapping for multi-provider image generation and editing."""

import math

SIZES: dict[str, dict[str, tuple[int, int]]] = {
    "1k": {
        "1:1": (1024, 1024),
        "4:3": (1184, 896),
        "3:4": (896, 1184),
        "4:5": (1024, 1280),
        "3:2": (1248, 832),
        "2:3": (832, 1248),
        "16:9": (1376, 768),
        "9:16": (768, 1376),
    },
    "2k": {
        "1:1": (2048, 2048),
        "4:3": (2400, 1792),
        "3:4": (1792, 2400),
        "4:5": (2048, 2560),
        "3:2": (2528, 1696),
        "2:3": (1696, 2528),
        "16:9": (2560, 1440),
        "9:16": (1440, 2560),
    },
}

QUALITY: dict[str, str] = {
    "fast": "low",
    "standard": "medium",
    "best": "high",
}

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
    """Map the UI's aspect and resolution choices to a custom pixel size string."""
    if aspect == "auto":
        if first_input_size:
            return _matched_size(*first_input_size, size)
        return "2048x2048" if size == "2k" else "1024x1024"
    table = SIZES["2k" if size == "2k" else "1k"]
    if aspect not in table:
        raise ValueError(f"Unsupported aspect ratio: {aspect}")
    width, height = table[aspect]
    return f"{width}x{height}"


def format_prompt(prompt: str, avoid: str = "") -> str:
    """Combine a prompt with optional negative/avoidance instructions."""
    text = prompt.strip()
    if avoid.strip():
        text = f"{text}\n\nAvoid: {avoid.strip()}"
    return text


def quality_level(quality: str) -> str:
    """Map UI quality labels to provider quality values."""
    return QUALITY.get(quality, "medium")
