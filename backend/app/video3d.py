"""Programmatic video engine: AI script -> Light-Mode 3D Studio Motion -> Chromium -> FFmpeg + TTS/BGM."""

from __future__ import annotations

import asyncio
import base64
import functools
import importlib.util
import io
import json
import logging
import mimetypes
import os
import re
import secrets
import shutil
import subprocess
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

import aiohttp
from PIL import Image, ImageDraw, ImageOps

from . import config, tts
from .video3d_template import HOST_HTML, HOST_JS_TEMPLATE
from .provider import provider_client

log = logging.getLogger("studio.video3d")

DEFAULT_STYLE = "editorial"
_GITHUB_REPO_RE = re.compile(r"https?://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)")
_MD_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]+\)")
_HTML_TAG_RE = re.compile(r"<[^>]+>")


def normalize_style(style: str | None) -> str:
    """Normalize legacy or unknown style ids to the single pure-code 'editorial' style."""
    del style
    return DEFAULT_STYLE


@functools.lru_cache(maxsize=1)
def _font_faces_css() -> str:
    """Embed bundled Inter Variable woff2 subsets from STATIC_DIR/assets (zero network)."""
    assets = config.STATIC_DIR / "assets"
    if not assets.is_dir():
        return ""
    rules: list[str] = []
    subsets = (
        (
            "vietnamese",
            "U+0102-0103,U+0110-0111,U+0128-0129,U+0168-0169,U+01A0-01A1,U+01AF-01B0,"
            "U+0300-0301,U+0303-0304,U+0308-0309,U+0323,U+0329,U+1EA0-1EF9,U+20AB",
        ),
        (
            "latin-ext",
            "U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,"
            "U+0329,U+1D00-1DBF,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C0,"
            "U+2113,U+2C60-2C7F,U+A720-A7FF",
        ),
        (
            "latin",
            "U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,"
            "U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD",
        ),
    )
    for subset, urange in subsets:
        matches = sorted(assets.glob(f"inter-{subset}-wght-normal-*.woff2"))
        if matches:
            try:
                b64 = base64.b64encode(matches[0].read_bytes()).decode("ascii")
            except OSError:
                continue
            rules.append(
                f"@font-face {{ font-family: 'InterVar'; font-style: normal; font-weight: 100 900; "
                f"font-display: block; src: url('data:font/woff2;base64,{b64}') format('woff2'); unicode-range: {urange}; }}"
            )
    return "\n".join(rules)


async def _fetch_github_context(idea: str) -> str:
    """When the idea contains a GitHub repo URL, fetch repo metadata and README for grounded scripts."""
    match = _GITHUB_REPO_RE.search(idea or "")
    if not match:
        return ""
    owner, repo = match.group(1), match.group(2).removesuffix(".git").rstrip("/")
    headers = {"User-Agent": "WiseAI-Studio/1.0", "Accept": "application/vnd.github+json"}
    parts: list[str] = [f"GitHub Repository: https://github.com/{owner}/{repo}"]
    branch = "main"
    timeout = aiohttp.ClientTimeout(total=12)
    try:
        async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
            async with session.get(f"https://api.github.com/repos/{owner}/{repo}") as resp:
                if resp.status == 200:
                    meta = await resp.json(content_type=None)
                    if isinstance(meta, dict):
                        desc = str(meta.get("description") or "").strip()
                        stars = meta.get("stargazers_count")
                        lang = meta.get("language") or ""
                        branch = str(meta.get("default_branch") or "main").strip() or "main"
                        topics = meta.get("topics") or []
                        if desc:
                            parts.append(f"Description: {desc}")
                        if stars is not None:
                            parts.append(f"Stars: {stars} | Language: {lang or 'n/a'}")
                        if isinstance(topics, list) and topics:
                            parts.append(f"Topics: {', '.join(str(t) for t in topics[:10])}")
            for candidate_branch in (branch, "main", "master"):
                readme_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{candidate_branch}/README.md"
                async with session.get(readme_url) as rresp:
                    if rresp.status == 200:
                        raw_md = (await rresp.text(errors="replace"))[:12000]
                        cleaned = _MD_IMAGE_RE.sub("", raw_md)
                        cleaned = _HTML_TAG_RE.sub(" ", cleaned)
                        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
                        if cleaned:
                            parts.append("README excerpt:\n" + cleaned[:4500])
                        break
    except Exception as err:
        log.warning("Could not fetch GitHub context for %s/%s: %s", owner, repo, err)
    return "\n".join(parts) if len(parts) > 1 else ""


STYLE_PRESETS: dict[str, dict[str, str]] = {
    "editorial": {
        "id": "editorial",
        "label": "3D Studio Motion",
        "description": (
            "Pure-code light-mode 3D isometric studio motion graphics with directional lighting, "
            "an animated stickman narrator, MC voice & synced SFX ($0)."
        ),
        "direction": (
            "Bright, clean light-mode editorial motion graphics (#faf9f6 alabaster canvas, crisp white cards, indigo/emerald accents, Inter typography) "
            "hosted by an expressive animated stickman narrator with continuous motion and synced sound effects."
        ),
    },
}

ASPECT_DIMENSIONS: dict[str, tuple[int, int]] = {
    "9:16": (720, 1280),
    "1:1": (960, 960),
    "16:9": (1280, 720),
    "4:5": (768, 960),
}

EXPLAINER_SCRIPT_PROMPT = """You are a master documentary MC & storytelling video director (like VTV Tài liệu / Vox / Kurzgesagt / Fireship).
Turn the user's topic or GitHub repo into a riveting, crystal-clear, fast-paced storyboard that reads like a captivating MC narration with minimal, razor-sharp on-screen text.
Return ONLY valid JSON with NO markdown commentary outside the JSON:
{
  "scenes": [
    {
      "index": 1,
      "layout": "hook | architecture | steps | compare | example | chart | proof",
      "pose": "shock | point | compare | think | celebrate | wave",
      "eyebrow": "Short uppercase tag (2-4 words, e.g. 'BƯỚC NGOẶT MỚI', 'KIẾN TRÚC LÕI')",
      "title": "Short scene label (2-3 words)",
      "start": 0.0,
      "end": 3.5,
      "stat": "Optional short repo slug / core label / big metric (e.g. 'google-research/harness2', 'LLM CORE', '×37')",
      "caption": "Ultra-punchy headline (3-6 words MAX, readable in 0.5 seconds!)",
      "subtitle": "Optional ONE short line (<= 70 chars) — NEVER a paragraph!",
      "badge": "Optional crisp pill/CTA (<= 42 chars)",
      "voiceover": "Captivating documentary MC narration with natural pauses ('...', ',') — vivid, spoken, NEVER dry bullet reading!",
      "items": [
        { "label": "Short label", "detail": "Short description", "value": 11.5, "unit": "%", "good": true }
      ],
      "camera": "Smooth editorial push-in",
      "visual": "Concise visual note",
      "motion": "Crisp entrance",
      "svg": "<svg viewBox='0 0 600 400' xmlns='http://www.w3.org/2000/svg'>...bespoke flat-editorial vector illustration matching the EXACT object spoken in voiceover, using linearGradients and data-anim='float|bob|steam|pour|pulse|spin|tilt|pop|slide-up|sway' on <g> groups...</svg>"
    }
  ]
}
Storytelling & layout rules:
- VOICEOVER STYLE (MC / Kể chuyện lịch sử): Write like an engaging host speaking straight to one listener. Use short rhythmic sentences, rhetorical questions, vivid metaphors, and natural breathing pauses (`...`, `,`). Hook the ear in sentence 1 ("Bạn có biết...", "Khoan đã...", "Sự thật ít ai ngờ...").
- TOPIC-MATCHED ILLUSTRATION RULE ("Nói gì minh họa đúng cái đó"): EVERY scene MUST include a bespoke, clean `<svg viewBox="0 0 600 400">` in `"svg"` that visually depicts the EXACT product, object, or metaphor described in `voiceover` (e.g., coffee cup, espresso machine, coins, phone, book, chart, gauge — NEVER generic abstract cubes!). Keep backgrounds transparent, use soft gradients & clean shapes, and put `data-anim="float|bob|steam|pour|pulse|spin|tilt|pop|slide-up|sway"` (plus optional `data-delay="0.2"`) on `<g>` groups for smooth 30fps motion. Do NOT include `<script>`, `<foreignObject>`, or external images.
- ON-SCREEN TEXT DISCIPLINE: Keep every screen breathtakingly clean! `caption` MUST be 3-6 punchy words; the voiceover carries the explanation, NOT walls of text on screen.
- "hook" (first 2-3s scroll-stopper): pattern interrupt / bold contrarian claim / surprising number. Provide `stat` (short mega-stat like "×37", "0 GPU" OR repo slug with "/").
- "architecture": central core box (`stat`, e.g. 'LLM CORE') connected to 3-4 concise satellite `items` (`label` + short `detail`).
- "steps" or "proof": 3 stacked numbered cards (`items` with short `label` + short `detail`) + optional green takeaway `badge`.
- "compare": Before vs After split cards (2 items with `good: false` and `good: true`, `detail` separated by `|`).
- "chart": 3-4 horizontal bars (`items` with `label`, optional `detail`, numeric `value`, clean `unit` ONLY `"%"`, `"×"`, `"điểm"`, or `""` — NEVER write `"điểm %"`!).
- "example": clean spotlight card with 2-3 concise `items` (`label` + short `detail`) explaining a concrete mechanism or story beat.
- Match the user's language for ALL text fields.
- Keep `eyebrow` <= 30 chars, `caption` <= 36 chars, `subtitle` <= 72 chars, `badge` <= 48 chars, item `label` <= 36 chars, item `detail` <= 68 chars.
"""

EDITORIAL_SCENE_JS = """export function createScene({ THREE, scene, camera }) {
  scene.background = new THREE.Color(0xfaf9f6);
  camera.position.set(0, 0, 5);
  camera.lookAt(0, 0, 0);
  return function update() {};
}
"""
STICKMAN_BG_SCENE_JS = EDITORIAL_SCENE_JS


def list_presets() -> list[dict[str, str]]:
    return [{"id": p["id"], "label": p["label"], "description": p["description"]} for p in STYLE_PRESETS.values()]


def video_dimensions(aspect: str) -> tuple[int, int]:
    return ASPECT_DIMENSIONS.get(aspect, ASPECT_DIMENSIONS["9:16"])


def workspace_dir(project_id: str) -> Path:
    return config.VIDEO3D_DIR / project_id


def is_playwright_available() -> bool:
    return importlib.util.find_spec("playwright") is not None


def is_ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


def _strip_think_and_fences(text: str) -> str:
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json|javascript|js|mjs)?\s*\n?", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\n?```\s*$", "", cleaned)
    return cleaned.strip()


def _parse_json_object(raw: str) -> dict[str, Any]:
    cleaned = _strip_think_and_fences(raw)
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start < 0 or end < start:
        raise ValueError("LLM did not return a JSON object for the video script.")
    candidate = cleaned[start : end + 1]
    try:
        parsed = json.loads(candidate, strict=False)
    except json.JSONDecodeError:
        fixed = re.sub(r",\s*([}\]])", r"\1", candidate)
        parsed = json.loads(fixed, strict=False)
    if not isinstance(parsed, dict):
        raise ValueError("Storyboard JSON must be an object.")
    return parsed


_SVG_BLOCK_RE = re.compile(r"<svg\b[^>]*>.*</svg>", flags=re.IGNORECASE | re.DOTALL)
_SVG_BAD_TAGS_RE = re.compile(
    r"<\s*(script|foreignObject|iframe|object|embed)\b[^>]*>.*?<\s*/\s*\1\s*>|<\s*(script|foreignObject|iframe|object|embed)\b[^>]*/?\s*>",
    flags=re.IGNORECASE | re.DOTALL,
)
_SVG_EXT_IMAGE_RE = re.compile(r"<\s*image\b[^>]*>", flags=re.IGNORECASE | re.DOTALL)
_SVG_EVENT_ATTR_RE = re.compile(r"""\s+on[a-z]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)""", flags=re.IGNORECASE)
_SVG_JS_URI_RE = re.compile(r"""(?:href|xlink:href)\s*=\s*["']\s*(?:javascript:|data:text/html)[^"']*["']""", flags=re.IGNORECASE)


def sanitize_scene_svg(raw: str) -> str:
    """Validate and sanitize an inline scene SVG illustration for safe pure-code rendering."""
    text = (raw or "").strip()
    if not text:
        return ""
    match = _SVG_BLOCK_RE.search(text)
    if not match:
        return ""
    svg = match.group(0)
    if len(svg) > 24_000:
        return ""
    svg = _SVG_BAD_TAGS_RE.sub("", svg)
    svg = _SVG_EXT_IMAGE_RE.sub("", svg)
    svg = _SVG_EVENT_ATTR_RE.sub("", svg)
    svg = _SVG_JS_URI_RE.sub("", svg)
    return svg.strip()


def normalize_scenes(raw_scenes: list[dict[str, Any]] | Any, duration: float) -> list[dict[str, Any]]:
    dur = max(2.0, min(120.0, float(duration or 45.0)))
    items = raw_scenes if isinstance(raw_scenes, list) else []
    cleaned: list[dict[str, Any]] = []
    for idx, item in enumerate(items[:10], start=1):
        if not isinstance(item, dict):
            continue
        raw_start = item.get("start")
        raw_end = item.get("end")
        title = str(item.get("title") or f"Scene {idx}").strip()[:80]
        caption = str(item.get("caption") or "").strip()[:140]
        voiceover = str(item.get("voiceover") or caption or title).strip()[:420]
        visual_prompt = str(item.get("visualPrompt") or "").strip()[:480]
        eyebrow = str(item.get("eyebrow") or "").strip()[:80]
        subtitle = str(item.get("subtitle") or "").strip()[:220]
        badge = str(item.get("badge") or "").strip()[:120]
        image_key = str(item.get("imageKey") or "").strip()[:40]
        raw_items = item.get("items")
        scene_items: list[dict[str, Any]] = []
        if isinstance(raw_items, list):
            for entry in raw_items[:4]:
                if isinstance(entry, dict):
                    val = entry.get("value")
                    scene_items.append(
                        {
                            "label": str(entry.get("label") or "").strip()[:60],
                            "detail": str(entry.get("detail") or "").strip()[:160],
                            "value": float(val) if isinstance(val, (int, float)) else 0.0,
                            "unit": str(entry.get("unit") or "").strip()[:12],
                            "good": entry.get("good") if isinstance(entry.get("good"), bool) else None,
                        }
                    )
        raw_words = item.get("words")
        scene_words: list[dict[str, Any]] = []
        if isinstance(raw_words, list):
            for w in raw_words[:120]:
                if isinstance(w, dict):
                    w_text = str(w.get("text") or "").strip()[:48]
                    if w_text:
                        w_start = w.get("start")
                        w_end = w.get("end")
                        scene_words.append(
                            {
                                "text": w_text,
                                "start": round(float(w_start), 3) if isinstance(w_start, (int, float)) else 0.0,
                                "end": round(float(w_end), 3) if isinstance(w_end, (int, float)) else 0.0,
                            }
                        )
        cleaned.append(
            {
                "index": idx,
                "layout": str(item.get("layout") or "").strip()[:24],
                "pose": str(item.get("pose") or "").strip()[:24],
                "eyebrow": eyebrow,
                "stat": str(item.get("stat") or "").strip()[:48],
                "subtitle": subtitle,
                "badge": badge,
                "imageKey": image_key,
                "items": scene_items,
                "title": title,
                "start": float(raw_start) if isinstance(raw_start, (int, float)) else 0.0,
                "end": float(raw_end) if isinstance(raw_end, (int, float)) else dur,
                "camera": str(item.get("camera") or "Smooth editorial push-in").strip()[:240],
                "visual": str(item.get("visual") or "Editorial motion layout").strip()[:480],
                "caption": caption,
                "voiceover": voiceover,
                "visualPrompt": visual_prompt,
                "svg": sanitize_scene_svg(str(item.get("svg") or "")),
                "motion": str(item.get("motion") or "Staggered ease-out entrance").strip()[:240],
                "words": scene_words,
            }
        )
    if not cleaned:
        raise ValueError("Storyboard must include at least one scene.")
    step = dur / len(cleaned)
    cursor = 0.0
    for i, scene in enumerate(cleaned):
        start = round(cursor, 2)
        raw_end = scene["end"]
        end = round(dur if i == len(cleaned) - 1 else min(dur - 0.5 * (len(cleaned) - 1 - i), max(start + 0.5, raw_end)), 2)
        if end <= start or end > dur:
            end = round(dur if i == len(cleaned) - 1 else start + step, 2)
        scene["start"] = start
        scene["end"] = end
        cursor = end
    return cleaned


def extract_scene_code(raw: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
    fence = "```"
    if fence in text:
        candidates = re.findall(r"```(?:javascript|js|mjs)?\s*\n(.*?)```", text, flags=re.DOTALL | re.IGNORECASE)
        match = next((item.strip() for item in candidates if "createScene" in item), None)
        if match:
            text = match
    if not re.search(r"export\s+function\s+createScene\s*\(", text):
        raise ValueError("LLM response must contain `export function createScene(...)`.")
    if re.search(r"^\s*import\s+", text, flags=re.MULTILINE):
        raise ValueError("Generated scene.js must not contain import statements.")
    return text.strip()


def _format_asset_context(image_paths: list[Path]) -> str:
    if not image_paths:
        return "Attached visual assets: none."
    lines = ["Attached visual assets (reference context only):"]
    for i, p in enumerate(image_paths):
        try:
            with Image.open(p) as im:
                aspect = round(im.width / max(1, im.height), 3)
                dims = f"{im.width}x{im.height}, aspect={aspect}"
        except Exception:
            dims = "unknown size"
        lines.append(f"- img_{i} ({p.name}, {dims})")
    return "\n".join(lines)


async def generate_script(
    *,
    idea: str,
    style: str,
    aspect: str,
    duration: float,
    image_paths: list[Path],
) -> list[dict[str, Any]]:
    norm_style = normalize_style(style)
    preset = STYLE_PRESETS[norm_style]
    gh_context = await _fetch_github_context(idea)
    is_deep = float(duration) >= 30.0
    depth_instruction = (
        "DEEP-DIVE DOCUMENTARY MODE (target 35-55s, 8 fast-paced scenes, ~4-6s each):\n"
        "- Return EXACTLY 8 scenes in order: "
        "1='hook', 2='example', 3='architecture', 4='steps', 5='example', 6='compare', 7='chart', 8='proof'.\n"
        "- Write `voiceover` like a warm, dramatic documentary MC (14-24 vivid spoken words per scene with natural pauses '...' and ',').\n"
        "- Keep on-screen `caption` ultra-short (3-6 words MAX). Use real names & numbers from GitHub context when available."
        if is_deep
        else "SHORT FAST-PACED STORY MODE (target 18-26s, 6 scenes, ~3-4.5s each):\n"
        "- Return 6 scenes in order: 1='hook', 2='example', 3='architecture', 4='steps', 5='compare', 6='chart'.\n"
        "- Write `voiceover` like an engaging MC (9-15 spoken words with crisp rhythm and pauses)."
    )
    prompt = (
        f"Topic / idea: {idea.strip()}\n"
        f"Style: {preset['label']} — {preset['direction']}\n"
        f"Aspect ratio: {aspect}\n"
        f"Target duration: {duration:.1f} seconds\n"
        f"{depth_instruction}\n"
        f"{gh_context + chr(10) if gh_context else ''}"
        f"{_format_asset_context(image_paths)}\n\n"
        "Return ONLY the JSON storyboard."
    )
    raw = await provider_client.enhance(prompt, image_paths[:4], EXPLAINER_SCRIPT_PROMPT, max_tokens=4000)
    parsed = _parse_json_object(raw)
    return normalize_scenes(parsed.get("scenes"), duration)


async def generate_scene_code(
    *,
    idea: str,
    style: str,
    scenes: list[dict[str, Any]],
    width: int,
    height: int,
    fps: int,
    frames: int,
    image_paths: list[Path],
    repair_error: str | None = None,
    previous_code: str | None = None,
) -> str:
    del idea, style, scenes, width, height, fps, frames, image_paths, repair_error, previous_code
    return EDITORIAL_SCENE_JS


def write_scene_workspace(
    directory: Path,
    *,
    code: str,
    settings: dict[str, Any],
    scenes: list[dict[str, Any]],
    asset_paths: list[Path],
) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    case_dir = directory / "case"
    assets_dir = directory / "assets"
    case_dir.mkdir(parents=True, exist_ok=True)
    if assets_dir.exists():
        shutil.rmtree(assets_dir)
    assets_dir.mkdir(parents=True, exist_ok=True)

    manifest: list[dict[str, Any]] = []
    for i, src in enumerate(asset_paths):
        if not src.is_file():
            continue
        suffix = src.suffix.lower() if src.suffix.lower() in config.IMAGE_EXTENSIONS else ".png"
        dest_name = f"img_{i}{suffix}"
        dest = assets_dir / dest_name
        shutil.copy2(src, dest)
        aspect = 1.0
        try:
            with Image.open(dest) as im:
                if im.height:
                    aspect = round(im.width / im.height, 4)
        except Exception:
            aspect = 1.0
        manifest.append({"key": f"img_{i}", "url": f"../assets/{dest_name}", "aspect": aspect})

    norm_settings = {**settings, "style": normalize_style(settings.get("style"))}
    (directory / "settings.json").write_text(json.dumps(norm_settings, indent=2), encoding="utf-8")
    (directory / "scenes.json").write_text(json.dumps(scenes, ensure_ascii=False, indent=2), encoding="utf-8")
    html = HOST_HTML.replace("__FONTS__", _font_faces_css())
    (case_dir / "index.html").write_text(html, encoding="utf-8")
    host_js = (
        HOST_JS_TEMPLATE.replace("__SETTINGS__", json.dumps(norm_settings))
        .replace("__SCENES__", json.dumps(scenes, ensure_ascii=False))
        .replace("__ASSETS__", json.dumps(manifest))
    )
    (case_dir / "host.js").write_text(host_js, encoding="utf-8")
    (case_dir / "scene.js").write_text(code, encoding="utf-8")
    return directory


def _build_contact_sheet(frames: list[bytes], times: list[float], output: Path) -> None:
    if not frames:
        return
    tile_w, tile_h = 260, 320
    sheet = Image.new("RGB", (tile_w * len(frames), tile_h + 26), (7, 11, 20))
    draw = ImageDraw.Draw(sheet)
    for i, (raw, t) in enumerate(zip(frames, times, strict=False)):
        with Image.open(io.BytesIO(raw)) as frame:
            thumb = ImageOps.contain(frame.convert("RGB"), (tile_w - 8, tile_h - 6))
        x = tile_w * i + (tile_w - thumb.width) // 2
        y = 22 + (tile_h - thumb.height) // 2
        sheet.paste(thumb, (x, y))
        draw.text((tile_w * i + 8, 5), f"{t:.2f}s", fill=(165, 180, 252))
    sheet.save(output, "PNG")


def _srt_timestamp(seconds: float) -> str:
    ms = max(0, round(seconds * 1000))
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, millis = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{millis:03d}"


def write_srt(scenes: list[dict[str, Any]], path: Path) -> bool:
    blocks: list[str] = []
    idx = 1
    for scene in scenes:
        caption = str(scene.get("caption") or "").strip()
        if not caption:
            continue
        start = _srt_timestamp(float(scene.get("start") or 0.0))
        end = _srt_timestamp(float(scene.get("end") or 0.0))
        blocks.append(f"{idx}\n{start} --> {end}\n{caption}\n")
        idx += 1
    if not blocks:
        return False
    path.write_text("\n".join(blocks), encoding="utf-8")
    return True


def _probe_video(mp4_path: Path) -> dict[str, Any]:
    if not shutil.which("ffprobe"):
        return {}
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,codec_name,width,height,nb_frames,duration",
            "-of",
            "json",
            str(mp4_path),
        ],
        timeout=30,
    )
    data = json.loads(out.decode("utf-8", errors="replace"))
    streams = data.get("streams") or []
    vstream: dict[str, Any] = next((s for s in streams if isinstance(s, dict) and s.get("codec_type") == "video"), {})
    astream: dict[str, Any] | None = next((s for s in streams if isinstance(s, dict) and s.get("codec_type") == "audio"), None)
    if astream:
        return {**vstream, "audio_codec": astream.get("codec_name")}
    return vstream


def _postprocess_mp4(
    raw_mp4: Path,
    final_mp4: Path,
    *,
    scenes: list[dict[str, Any]] | None,
    captions: bool,
    hud: bool,
    voice_path: Path | None,
    bgm_path: Path | None,
    sfx_path: Path | None = None,
) -> None:
    if captions and scenes:
        srt_path = raw_mp4.with_suffix(".srt")
        if write_srt(scenes, srt_path):
            sub_mp4 = raw_mp4.with_name("render.sub.mp4")
            escaped = str(srt_path.resolve()).replace("\\", "/").replace(":", "\\:")
            style = "FontSize=20,PrimaryColour=&H00FFFFFF,OutlineColour=&H80000000,BorderStyle=3,Outline=2,MarginV=36"
            proc = subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-y",
                    "-i",
                    str(raw_mp4),
                    "-vf",
                    f"subtitles='{escaped}':force_style='{style}'",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    "-movflags",
                    "+faststart",
                    "-an",
                    str(sub_mp4),
                ],
                capture_output=True,
                text=True,
                check=False,
                timeout=120,
            )
            srt_path.unlink(missing_ok=True)
            if proc.returncode == 0 and sub_mp4.is_file():
                sub_mp4.replace(raw_mp4)
            else:
                sub_mp4.unlink(missing_ok=True)

    tts.mix_video_audio(raw_mp4, final_mp4, voice_path=voice_path, bgm_path=bgm_path, sfx_path=sfx_path)


def render_scene(
    directory: Path,
    mode: str = "preview",
    *,
    captions: bool = False,
    hud: bool = True,
    scenes: list[dict[str, Any]] | None = None,
    audio_path: Path | None = None,
    bgm_path: Path | None = None,
    sfx_path: Path | None = None,
    on_progress: Callable[[float], None] | None = None,
) -> dict[str, Any]:
    """Synchronously validate a 3D Studio Motion scene in headless Chromium and optionally encode MP4 via FFmpeg."""
    from playwright.sync_api import sync_playwright

    scene_dir = directory.resolve()
    settings = json.loads((scene_dir / "settings.json").read_text(encoding="utf-8"))
    w, h, fps, count = (int(settings[k]) for k in ("width", "height", "fps", "frames"))
    effective_hud = bool(hud and settings.get("hud", True))
    if w <= 0 or h <= 0 or fps <= 0 or count <= 0:
        raise ValueError("Render settings must be positive integers.")
    if w % 2 or h % 2:
        raise ValueError("H.264/yuv420p requires even width and height.")
    if mode == "video" and not is_ffmpeg_available():
        raise RuntimeError("FFmpeg is required to render MP4 videos.")

    indices = sorted({round((count - 1) * frac) for frac in (0.0, 0.25, 0.5, 0.75, 1.0)})
    token = secrets.token_urlsafe(24)
    allowed_suffixes = {".html", ".js", ".mjs", ".css", ".json", ".png", ".jpg", ".jpeg", ".webp"}
    vendor_file = (config.VENDOR_DIR / "three.module.js").resolve()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            name = unquote(urlsplit(self.path).path).lstrip("/") or "case/index.html"
            if self.headers.get("X-Render-Token") != token:
                self.send_error(403)
                return
            if name == "vendor/three.module.js":
                path = vendor_file
            else:
                path = (scene_dir / name).resolve()
                allowed_dir = any(path.is_relative_to(scene_dir / sub) for sub in ("case", "assets"))
                if not allowed_dir or path.suffix.lower() not in allowed_suffixes:
                    self.send_error(403)
                    return
            if not path.is_file():
                self.send_error(404)
                return
            body = path.read_bytes()
            content_type = "text/javascript" if path.suffix.lower() in {".js", ".mjs"} else mimetypes.guess_type(name)[0]
            self.send_response(200)
            self.send_header("Content-Type", content_type or "application/octet-stream")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args: Any) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    raw_mp4 = scene_dir / "render.raw.mp4"
    final_mp4 = scene_dir / "output.mp4"
    first_frame_path = scene_dir / "first_frame.png"
    sheet_path = scene_dir / "preview.png"

    try:
        with sync_playwright() as pw:
            launch_args = [
                "--disable-dev-shm-usage",
                "--no-sandbox",
                "--disable-crash-reporter",
                "--disable-gpu",
                "--disable-extensions",
                "--disable-background-networking",
                "--disable-sync",
                "--mute-audio",
                "--no-first-run",
                "--renderer-process-limit=1",
                "--js-flags=--max-old-space-size=256",
            ]
            launch_env = {**os.environ, "HOME": "/tmp", "XDG_CONFIG_HOME": "/tmp", "XDG_CACHE_HOME": "/tmp"}
            exec_path = os.environ.get("STUDIO_CHROMIUM_EXECUTABLE") or None
            browser = pw.chromium.launch(executable_path=exec_path, args=launch_args, env=launch_env)
            try:
                page = browser.new_page(
                    viewport={"width": w, "height": h},
                    device_scale_factor=1,
                    extra_http_headers={"X-Render-Token": token},
                )
                origin = f"http://127.0.0.1:{server.server_port}"
                page.route(
                    "**/*",
                    lambda route: route.continue_() if route.request.url.startswith(origin + "/") else route.abort(),
                )
                errors: list[str] = []
                page.on("pageerror", lambda err: errors.append(str(err)))
                page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)

                page.goto(origin + "/case/index.html", wait_until="networkidle", timeout=30000)
                if errors:
                    raise RuntimeError("; ".join(errors[:3]))
                page.wait_for_function(
                    "() => typeof window.reconstruction?.seek === 'function' && typeof window.reconstruction?.pause === 'function'",
                    timeout=15000,
                )
                page.evaluate("window.reconstruction.pause()")
                canvas = page.locator("canvas")
                if canvas.count() != 1:
                    raise ValueError("The video scene must mount exactly one <canvas>.")

                use_jpeg = mode == "video"

                def capture(t: float) -> bytes:
                    page.evaluate("async (ts) => { await window.reconstruction.seek(ts); }", t)
                    if errors:
                        raise RuntimeError("; ".join(errors[:3]))
                    if use_jpeg:
                        return bytes(page.screenshot(type="jpeg", quality=92, timeout=15000))
                    raw = page.screenshot(type="png", timeout=15000)
                    with Image.open(io.BytesIO(raw)) as img:
                        if img.size != (w, h):
                            raise ValueError(f"Viewport size {img.size} differs from expected ({w}, {h}).")
                    return bytes(raw)

                first = capture(0.0)
                with Image.open(io.BytesIO(first)) as img:
                    if img.size != (w, h):
                        raise ValueError(f"Viewport size {img.size} differs from expected ({w}, {h}).")
                    img.save(first_frame_path, "PNG")
                capture((count - 1) / fps)
                if mode == "preview":
                    frames_bytes = [capture(i / fps) for i in indices]
                    _build_contact_sheet(frames_bytes, [i / fps for i in indices], sheet_path)
                    return {"firstFrame": str(first_frame_path), "sheet": str(sheet_path), "validated": True}

                raw_threads = os.environ.get("STUDIO_FFMPEG_THREADS", "").strip()
                try:
                    ffmpeg_threads = max(1, min(16, int(raw_threads))) if raw_threads else max(1, min(2, os.cpu_count() or 2))
                except ValueError:
                    ffmpeg_threads = max(1, min(2, os.cpu_count() or 2))
                proc = subprocess.Popen(
                    [
                        "ffmpeg",
                        "-v",
                        "error",
                        "-y",
                        "-f",
                        "image2pipe",
                        "-vcodec",
                        "mjpeg" if use_jpeg else "png",
                        "-framerate",
                        str(fps),
                        "-i",
                        "pipe:0",
                        "-an",
                        "-c:v",
                        "libx264",
                        "-preset",
                        "veryfast",
                        "-crf",
                        "19",
                        "-threads",
                        str(ffmpeg_threads),
                        "-pix_fmt",
                        "yuv420p",
                        "-movflags",
                        "+faststart",
                        str(raw_mp4),
                    ],
                    stdin=subprocess.PIPE,
                )
                sample_frames: dict[int, bytes] = {}
                try:
                    if proc.stdin is None:
                        raise RuntimeError("FFmpeg stdin pipe unavailable")
                    for i in range(count):
                        frame_bytes = capture(i / fps)
                        proc.stdin.write(frame_bytes)
                        if i in indices:
                            sample_frames[i] = frame_bytes
                        if on_progress and (i == count - 1 or i % max(1, count // 24) == 0):
                            on_progress((i + 1) / count)
                    proc.stdin.close()
                    if proc.wait() != 0:
                        raise RuntimeError("FFmpeg failed to encode the video.")
                finally:
                    if proc.poll() is None:
                        proc.terminate()
                        proc.wait()
            finally:
                browser.close()

        ordered_samples = [sample_frames[i] for i in indices if i in sample_frames]
        _build_contact_sheet(ordered_samples, [i / fps for i in indices if i in sample_frames], sheet_path)
        _postprocess_mp4(
            raw_mp4,
            final_mp4,
            scenes=scenes,
            captions=captions,
            hud=effective_hud,
            voice_path=audio_path,
            bgm_path=bgm_path,
            sfx_path=sfx_path,
        )
        probe = _probe_video(final_mp4)
        return {
            "video": str(final_mp4),
            "firstFrame": str(first_frame_path),
            "sheet": str(sheet_path),
            "probe": probe,
            "validated": True,
        }
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        raw_mp4.unlink(missing_ok=True)


async def build_and_validate_scene(
    *,
    project_id: str,
    idea: str,
    style: str,
    scenes: list[dict[str, Any]],
    aspect: str,
    duration: float,
    fps: int,
    hud: bool = True,
    asset_paths: list[Path],
    max_repairs: int = 2,
    code_override: str | None = None,
) -> dict[str, Any]:
    """Write the pure-code 3D Studio Motion workspace and validate headless rendering."""
    w, h = video_dimensions(aspect)
    norm_style = normalize_style(style)
    clamped_fps = max(12, min(60, int(fps)))
    frames = max(clamped_fps, int(round(max(2.0, min(120.0, float(duration))) * clamped_fps)))
    settings: dict[str, Any] = {
        "width": w,
        "height": h,
        "fps": clamped_fps,
        "frames": frames,
        "hud": bool(hud),
        "style": norm_style,
    }
    ws = workspace_dir(project_id)

    code = code_override
    last_error: str | None = None
    attempts = 0
    while True:
        if code is None:
            code = await generate_scene_code(
                idea=idea,
                style=norm_style,
                scenes=scenes,
                width=w,
                height=h,
                fps=clamped_fps,
                frames=frames,
                image_paths=asset_paths,
                repair_error=last_error,
                previous_code=None
                if not last_error
                else (ws / "case/scene.js").read_text(encoding="utf-8")
                if (ws / "case/scene.js").is_file()
                else None,
            )
        write_scene_workspace(ws, code=code, settings=settings, scenes=scenes, asset_paths=asset_paths)

        if not is_playwright_available():
            return {"code": code, "validated": False, "warning": "Playwright unavailable; saved scene without headless validation."}

        try:
            res = await asyncio.to_thread(render_scene, ws, "preview", hud=hud)
            return {"code": code, **res}
        except Exception as err:
            last_error = str(err)[:800]
            log.warning("Video scene validation failed for %s (attempt %d): %s", project_id, attempts + 1, last_error)
            if code_override is not None or attempts >= max_repairs:
                raise RuntimeError(f"Video scene validation failed: {last_error}") from err
            attempts += 1
            code = None
