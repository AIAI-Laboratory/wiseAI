"""Deterministic typography for banner images after CKEY renders a text-free background."""
from __future__ import annotations

import io
import unicodedata
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont, ImageOps


@lru_cache(maxsize=64)
def _font(size: int) -> ImageFont.FreeTypeFont:
    """Pillow's bundled scalable Aileron font needs no host-installed font package."""
    return ImageFont.load_default(size=max(1, size))


def _split_long_word(word: str, draw: ImageDraw.ImageDraw, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    """Break an unusually long token without dropping any Unicode combining marks."""
    clusters: list[str] = []
    for character in word:
        if clusters and unicodedata.combining(character):
            clusters[-1] += character
        else:
            clusters.append(character)

    chunks: list[str] = []
    current = ""
    for cluster in clusters:
        candidate = current + cluster
        if current and draw.textlength(candidate, font=font) > max_width:
            chunks.append(current)
            current = cluster
        else:
            current = candidate
    if current:
        chunks.append(current)
    return chunks or [word]


def _wrap(text: str, draw: ImageDraw.ImageDraw, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    lines: list[str] = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if current and draw.textlength(candidate, font=font) > max_width:
            lines.append(current)
            current = ""
            pieces = _split_long_word(word, draw, font, max_width)
            lines.extend(pieces[:-1])
            current = pieces[-1]
        elif not current and draw.textlength(word, font=font) > max_width:
            pieces = _split_long_word(word, draw, font, max_width)
            lines.extend(pieces[:-1])
            current = pieces[-1]
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def _line_height(draw: ImageDraw.ImageDraw, font: ImageFont.FreeTypeFont) -> int:
    box = draw.textbbox((0, 0), "AgĂệ", font=font, anchor="lt", stroke_width=1)
    return max(1, box[3] - box[1])


def _layout_copy(
    draw: ImageDraw.ImageDraw, width: int, height: int, headline: str, supporting: str,
) -> tuple[int, int, int, list[str], list[str], ImageFont.FreeTypeFont, ImageFont.FreeTypeFont | None, int]:
    margin = max(1, round(min(width, height) * 0.08))
    padding = max(8, round(min(width, height) * 0.027))
    max_panel_height = max(1, round(height * 0.56))
    start_size = max(18, round(height * 0.085))
    min_size = max(14, round(height * 0.022))

    for width_ratio in (0.58, 0.66, 0.74, 0.82):
        panel_width = min(width - 2 * margin, round(width * width_ratio))
        text_width = max(1, panel_width - 2 * padding)
        for headline_size in range(start_size, min_size - 1, -2):
            headline_font = _font(headline_size)
            support_font = _font(max(12, round(headline_size * 0.52))) if supporting else None
            headline_lines = _wrap(headline, draw, headline_font, text_width)
            support_lines = _wrap(supporting, draw, support_font, text_width) if support_font else []
            headline_gap = max(3, round(headline_size * 0.16))
            support_gap = max(2, round(support_font.size * 0.14)) if support_font else 0
            content_height = len(headline_lines) * (_line_height(draw, headline_font) + headline_gap)
            if support_font:
                content_height += max(0, round(headline_size * 0.12))
                content_height += len(support_lines) * (_line_height(draw, support_font) + support_gap)
            panel_height = content_height + 2 * padding
            if panel_height <= max_panel_height:
                return (
                    margin, panel_width, panel_height, headline_lines, support_lines,
                    headline_font, support_font, padding,
                )

    raise ValueError("Banner copy is too long to fit safely on the image")


def render_banner_copy(
    image_bytes: bytes,
    headline: str,
    supporting: str = "",
    *,
    target_size: tuple[int, int] | None = None,
) -> bytes:
    """Fit a background, then overlay the validated copy inside a safe lower-left panel."""
    headline = " ".join(headline.split()) if isinstance(headline, str) else ""
    supporting = " ".join(supporting.split()) if isinstance(supporting, str) else ""
    if not headline:
        raise ValueError("Banner headline cannot be blank")

    with Image.open(io.BytesIO(image_bytes)) as source:
        source.load()
        image = ImageOps.exif_transpose(source).convert("RGB")
        if target_size is not None:
            width, height = target_size
            if width <= 0 or height <= 0:
                raise ValueError("Banner target dimensions must be positive")
            image = ImageOps.fit(image, target_size, method=Image.Resampling.LANCZOS)

    width, height = image.size
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay, "RGBA")
    margin, panel_width, panel_height, headline_lines, support_lines, headline_font, support_font, padding = (
        _layout_copy(draw, width, height, headline, supporting)
    )
    bottom = max(1, round(height * 0.08))
    left, top = margin, height - bottom - panel_height
    radius = max(6, round(min(width, height) * 0.025))
    draw.rounded_rectangle(
        (left, top, left + panel_width, top + panel_height),
        radius=radius,
        fill=(255, 249, 242, 224),
        outline=(255, 255, 255, 246),
        width=max(1, round(min(width, height) * 0.003)),
    )

    text_x = left + padding
    text_y = top + padding
    ink = (55, 39, 31, 255)
    for line in headline_lines:
        draw.text((text_x, text_y), line, font=headline_font, fill=ink, anchor="lt", stroke_width=1, stroke_fill=ink)
        text_y += _line_height(draw, headline_font) + max(3, round(headline_font.size * 0.16))
    if support_font and support_lines:
        text_y += max(0, round(headline_font.size * 0.12))
        for line in support_lines:
            draw.text((text_x, text_y), line, font=support_font, fill=ink, anchor="lt", stroke_width=1, stroke_fill=ink)
            text_y += _line_height(draw, support_font) + max(2, round(support_font.size * 0.14))

    final = Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB")
    output = io.BytesIO()
    final.save(output, format="PNG", compress_level=6)
    return output.getvalue()
