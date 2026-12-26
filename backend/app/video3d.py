"""Programmatic 3D video engine: AI script -> director-grade Three.js + Kinetic HUD -> Chromium -> FFmpeg + TTS/BGM."""

from __future__ import annotations

import asyncio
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
from .provider import provider_client

log = logging.getLogger("studio.video3d")

DEFAULT_STYLE = "stickman_light"
_GITHUB_REPO_RE = re.compile(r"https?://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)")
_MD_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]+\)")
_HTML_TAG_RE = re.compile(r"<[^>]+>")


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
    "stickman_light": {
        "id": "stickman_light",
        "label": "Whiteboard",
        "description": "Hand-drawn Stickman Whiteboard explainer (B9/Rough.js style): organic inked strokes, sequential pen tip, marker highlights, charts, compare & proof steps.",
        "direction": (
            "Borderless warm-paper (#FEFEFC) Stickman Whiteboard explainer inspired by stickman-video-director B9 and Rough.js: "
            "organic black-ink stickman narrator, sequential one-pen stroke drawing with visible marker nib, highlighter yellow & marker blue accents, "
            "comparison cards, animated bar charts, numbered proof steps, and subtle marquee placement."
        ),
    },
}

ASPECT_DIMENSIONS: dict[str, tuple[int, int]] = {
    "9:16": (720, 1280),
    "1:1": (960, 960),
    "16:9": (1280, 720),
    "4:5": (768, 960),
}

EXPLAINER_SCRIPT_PROMPT = """You are a viral educational explainer & stickman video director (like stickman-video-director / MinutePhysics / Kurzgesagt).
Turn the user's topic into a crystal-clear, high-retention 5-scene storyboard:
HOOK -> GIẢI THÍCH / VÍ DỤ (example) -> SO SÁNH (compare) -> CHỨNG MINH / SỐ LIỆU (chart) -> KẾT LUẬN / PROOF (proof).
Return ONLY valid JSON with NO markdown commentary outside the JSON:
{
  "scenes": [
    {
      "index": 1,
      "layout": "hook | example | compare | chart | steps | proof",
      "pose": "wave | think | point | compare | celebrate | shock",
      "title": "Short badge (2-3 words, e.g. 'TẠI SAO?', 'VÍ DỤ THỰC TẾ', 'CHỨNG MINH')",
      "start": 0.0,
      "end": 3.0,
      "stat": "Short big number/highlight optional (e.g. '×37', '90%', '+1%')",
      "caption": "Crisp punchy headline (3-6 words)",
      "voiceover": "Natural, engaging spoken sentence in the user's language (9-13 words, clear explainer tone)",
      "items": [
        { "label": "Short label (2-5 words)", "value": 80, "good": true }
      ],
      "camera": "Stickman framing",
      "visual": "Concise diagram note",
      "motion": "Stroke draw & pop"
    }
  ]
}
Rules:
- Use 5 scenes with VARIED layouts in order: 1="hook", 2="example", 3="compare", 4="chart", 5="proof" (or "steps").
- Scene 1 ("hook"): include a surprising `stat` (e.g. "×37", "80%", "3×") and short curiosity question.
- Scene 2 ("example"): give 2-3 concrete short `items` explaining the mechanism or real-world example.
- Scene 3 ("compare"): give EXACTLY 2 `items`: first with `good: false` (the wrong/old way) and second with `good: true` (the right/smart way).
- Scene 4 ("chart"): give 3-4 numeric `items` (`value` from 5 to 100) proving the claim visually with a bar chart!
- Scene 5 ("proof"): give 3 short action/proof `items` forming a 1 -> 2 -> 3 takeaway sequence.
- Match the user's language for ALL text fields (natural Vietnamese if user writes Vietnamese).
- Keep every `label` <= 28 chars, `caption` <= 34 chars, and `voiceover` 8-13 words so the video stays crisp (~15-19s)!
"""

STICKMAN_BG_SCENE_JS = """export function createScene({ THREE, scene, camera }) {
  scene.background = new THREE.Color(0x0c1222);
  camera.position.set(0, 0, 5);
  camera.lookAt(0, 0, 0);
  return function update() {};
}
"""

SCRIPT_SYSTEM_PROMPT = """You are a viral short-form video director (TikTok / Instagram Reels / YouTube Shorts) and 3D motion designer.
Convert the user's idea into a high-retention storyboard JSON object following: HOOK -> VALUE -> SHOWCASE -> CTA.
Return ONLY valid JSON with NO markdown commentary outside the JSON:
{
  "scenes": [
    {
      "index": 1,
      "title": "Short punchy badge (2-4 words, e.g. 'HOOK', 'Tự động hóa', 'Dùng ngay')",
      "start": 0.0,
      "end": 2.5,
      "camera": "Dynamic camera move (e.g. zoom-punch into hero card, whip-pan orbit)",
      "visual": "Concrete 3D staging, lighting mood, hero object/image placement",
      "caption": "Short crisp headline (<= 6 words)",
      "voiceover": "Natural, energetic spoken sentence in the user's language (9-16 words, punchy social media tone)",
      "visualPrompt": "High-impact commercial photography prompt in English matching this scene (for optional AI image generation)",
      "motion": "Key object animation timing and easing"
    }
  ]
}
Rules:
- Create 3 to 5 scenes spanning seamlessly from 0.0 to the requested duration.
- Scene 1 MUST be an attention-grabbing HOOK! Final scene MUST include a clear CTA.
- Write `title`, `caption`, and `voiceover` in the SAME language as the user's idea (natural Vietnamese if user writes Vietnamese).
- Keep `voiceover` conversational, energetic, and concise so each scene speaks comfortably in 2-4 seconds.
- `visualPrompt` must always be a clean, brand-safe English commercial image prompt suitable for image generation.
"""

SCENE_SYSTEM_PROMPT = """You write runnable, deterministic procedural Three.js scenes for automated 3D video rendering.
Return ONLY JavaScript inside a single ```javascript code fence.
Export exactly this function:
export function createScene({ THREE, scene, camera, renderer, width, height, fps, frames, duration, textures, scenes }) {
  // Build geometry, lights, materials, CanvasTexture title cards, and image showcase frames.
  // Return a pure function update(t) that sets ALL animated state from time t (seconds).
  return function update(t) {
    // Absolute transforms only; always call camera.lookAt(...)
  };
}
Strict technical contract:
- THREE is the supplied local Three.js namespace (r160). Do NOT use import statements.
- The host owns the WebGLRenderer, canvas, animation loop, output size, 2D kinetic caption HUD, and video export.
- Do NOT create another renderer/canvas or call requestAnimationFrame, setInterval, setTimeout, fetch, or external URLs.
- Do NOT use Math.random(). Use deterministic formulas from indices for variation.
- Do NOT use deprecated Geometry or THREE.Math; use THREE.MathUtils and modern BufferGeometry classes.
- Do NOT change renderer size or pixel ratio.
- Do NOT rely on OrbitControls, EffectComposer, FontLoader, or any addons.
- Available `textures` is a dictionary mapping keys ("img_0", "img_1", ...) to loaded THREE.Texture objects (may be empty `{}`). Each loaded texture has `texture.userData.aspect` (width / height). Use `PlaneGeometry(h * aspect, h)` so aspect ratios are NEVER stretched!
- Available `scenes` is the storyboard array (`[{index, title, start, end, camera, visual, caption, voiceover, motion}]`).
- NOTE: Crisp subtitles/captions are already rendered by the host 2D HUD at bottom: 14% — keep the hero 3D focal subject centered slightly ABOVE middle (y > 0.2) so captions never cover the product or face!
- All update(t) assignments MUST depend ONLY on `t` and constants captured in createScene, NEVER accumulated deltas (`+=`).
- Keep code concise (under 280 lines), close every brace and parenthesis, and include NO explanation outside the code fence.
"""

SOCIAL_REEL_SCENE_JS = """export function createScene({ THREE, scene, camera, width, height, duration }) {
  const isVertical = height > width;
  // Subtle living WebGL backdrop: animated deep gradient + 3D drifting light streaks & energy dust
  const bgCanvas = document.createElement('canvas');
  bgCanvas.width = 512;
  bgCanvas.height = 512;
  const bgCtx = bgCanvas.getContext('2d');
  const grad = bgCtx.createLinearGradient(0, 0, 512, 512);
  grad.addColorStop(0.0, '#050b1f');
  grad.addColorStop(0.5, '#0e235c');
  grad.addColorStop(1.0, '#1e1b4b');
  bgCtx.fillStyle = grad;
  bgCtx.fillRect(0, 0, 512, 512);
  const glow = bgCtx.createRadialGradient(256, 200, 12, 256, 200, 290);
  glow.addColorStop(0.0, 'rgba(56, 189, 248, 0.42)');
  glow.addColorStop(0.45, 'rgba(139, 92, 246, 0.22)');
  glow.addColorStop(1.0, 'rgba(0, 0, 0, 0)');
  bgCtx.fillStyle = glow;
  bgCtx.fillRect(0, 0, 512, 512);
  const bgTex = new THREE.CanvasTexture(bgCanvas);
  bgTex.colorSpace = THREE.SRGBColorSpace;
  scene.background = bgTex;

  scene.add(new THREE.HemisphereLight(0xe0f2fe, 0x0f172a, 1.0));
  const key = new THREE.DirectionalLight(0xffffff, 1.6);
  key.position.set(4, 6, 6);
  scene.add(key);

  const halo = new THREE.Mesh(
    new THREE.TorusGeometry(isVertical ? 2.2 : 2.5, 0.028, 12, 96),
    new THREE.MeshBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.55 })
  );
  halo.position.set(0, 0.3, -1.6);
  scene.add(halo);

  const halo2 = new THREE.Mesh(
    new THREE.TorusGeometry(isVertical ? 2.9 : 3.3, 0.016, 12, 96),
    new THREE.MeshBasicMaterial({ color: 0xfde047, transparent: true, opacity: 0.35 })
  );
  halo2.position.set(0, 0.3, -2.1);
  scene.add(halo2);

  // Diagonal light streaks
  const streaks = [];
  for (let i = 0; i < 14; i++) {
    const mat = new THREE.MeshBasicMaterial({
      color: i % 3 === 0 ? 0xfde047 : i % 2 === 0 ? 0x38bdf8 : 0xa78bfa,
      transparent: true,
      opacity: 0.16 + (i % 4) * 0.06,
    });
    const m = new THREE.Mesh(new THREE.BoxGeometry(0.035, 1.6 + (i % 4) * 0.9, 0.035), mat);
    m.rotation.z = -0.35;
    scene.add(m);
    streaks.push({
      m,
      x: ((i * 37) % 100) / 100 * 8 - 4,
      y0: ((i * 53) % 100) / 100 * 10 - 5,
      z: -1.8 - (i % 5) * 0.9,
      speed: 1.1 + (i % 5) * 0.35,
    });
  }

  // Bokeh orbs
  const orbs = [];
  const palette = [0x38bdf8, 0xfde047, 0xc084fc, 0x93c5fd, 0xf472b6];
  for (let i = 0; i < 32; i++) {
    const r = 0.04 + ((i * 19) % 10) * 0.018;
    const m = new THREE.Mesh(
      new THREE.SphereGeometry(r, 12, 12),
      new THREE.MeshBasicMaterial({ color: palette[i % palette.length], transparent: true, opacity: 0.25 + (i % 4) * 0.1 })
    );
    scene.add(m);
    orbs.push({ m, a: i * 2.39996, rad: 1.8 + ((i * 29) % 100) * 0.04, y0: ((i * 41) % 100) * 0.07 - 3.5, sp: 0.35 + (i % 6) * 0.1 });
  }

  camera.position.set(0, 0, isVertical ? 6.4 : 5.6);
  camera.lookAt(0, 0, 0);

  return function update(t) {
    const safeT = Math.max(0, Math.min(duration, t));
    halo.rotation.z = safeT * 0.4;
    halo.rotation.x = Math.sin(safeT * 0.7) * 0.32;
    halo.scale.setScalar(1 + Math.sin(safeT * 2.6) * 0.06);
    halo2.rotation.z = -safeT * 0.28;
    halo2.rotation.y = Math.cos(safeT * 0.55) * 0.4;
    for (const s of streaks) {
      const y = ((s.y0 + safeT * s.speed + 6) % 12) - 6;
      s.m.position.set(s.x, y, s.z);
    }
    for (const o of orbs) {
      const a = o.a + safeT * o.sp * 0.28;
      o.m.position.set(Math.cos(a) * o.rad, o.y0 + Math.sin(safeT * 1.1 + o.a) * 0.45, Math.sin(a) * o.rad * 0.6 - 1.5);
    }
    camera.position.set(Math.sin(safeT * 0.45) * 0.35, Math.cos(safeT * 0.38) * 0.2, isVertical ? 6.4 : 5.6);
    camera.lookAt(0, 0, 0);
  };
}
"""

HOST_HTML = """<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <style>
    * { box-sizing: border-box; }
    html, body {
      margin: 0; padding: 0; overflow: hidden;
      background: #050b1f; width: 100%; height: 100%;
      font-family: "Liberation Sans", "DejaVu Sans", system-ui, -apple-system, sans-serif;
    }
    canvas {
      position: fixed; inset: 0; z-index: 1;
      display: block; width: 100%; height: 100%; object-fit: cover;
    }
    #stickman-stage {
      position: fixed; inset: 0; z-index: 2; pointer-events: none;
      display: flex; align-items: center; justify-content: center;
      overflow: hidden;
      background: #faf8f5;
    }
    #stickman-svg {
      width: 100%; height: 100%; display: block;
    }
    .stk-light-bg { background: #faf8f5; }

    /* Shared Top Bar + High-Contrast Editorial Captions */
    #hud {
      position: fixed; inset: 0; z-index: 4; pointer-events: none;
      display: flex; flex-direction: column; justify-content: space-between;
      padding: 3.8% 5.5% 15.5%;
    }
    #hud.hidden { display: none; }
    .hud-top { display: flex; flex-direction: column; gap: 11px; }
    .hud-bar-track {
      width: 100%; height: 6px; border-radius: 999px;
      background: rgba(24,24,27,0.10); overflow: hidden;
    }
    .hud-bar-fill {
      height: 100%; width: 0%;
      background: linear-gradient(90deg, #4f46e5, #facc15);
      border-radius: 999px;
    }
    .hud-pill {
      align-self: flex-start;
      display: inline-flex; align-items: center; gap: 8px;
      padding: 7px 16px; border-radius: 999px;
      background: #faf8f5;
      border: 2.5px solid #18181b;
      color: #18181b; font-weight: 800; letter-spacing: 0.04em;
      text-transform: uppercase;
      font-size: clamp(12px, 2.3vw, 19px);
      box-shadow: 3px 3px 0 rgba(24, 24, 27, 0.14);
    }
    .hud-dot {
      width: 9px; height: 9px; border-radius: 999px;
      background: #4f46e5;
    }
    .hud-caption-wrap {
      display: flex; justify-content: center; text-align: center;
      padding: 0 2%;
    }
    .hud-caption {
      display: inline-flex; flex-wrap: wrap; justify-content: center; align-items: center; gap: 0.18em 0.24em;
      max-width: 96%;
      padding: 11px 18px;
      border-radius: 20px;
      background: rgba(24, 24, 27, 0.92);
      border: 2px solid #18181b;
      font-weight: 900;
      font-size: clamp(23px, 5.1vw, 42px);
      line-height: 1.18;
      color: #ffffff;
      box-shadow: 0 12px 28px rgba(24, 24, 27, 0.24);
    }
    .hud-word {
      display: inline-block;
      padding: 2px 6px;
      border-radius: 10px;
      transform-origin: center;
    }
    .hud-word.active {
      background: #facc15;
      color: #18181b;
      padding: 2px 10px;
      transform: scale(1.06);
    }
  </style>
</head>
<body class="stk-light-bg">
  <div id="stickman-stage"></div>
  <div id="hud">
    <div class="hud-top">
      <div class="hud-bar-track"><div class="hud-bar-fill" id="hud-progress"></div></div>
      <div class="hud-pill" id="hud-badge"><span class="hud-dot"></span><span id="hud-badge-text"></span></div>
    </div>
    <div class="hud-caption-wrap">
      <div class="hud-caption" id="hud-caption"></div>
    </div>
  </div>
  <script type="module" src="./host.js"></script>
</body>
</html>
"""

HOST_JS_TEMPLATE = """const settings = __SETTINGS__;
const scenes = __SCENES__;
const assetManifest = __ASSETS__;
const { width, height, fps, frames } = settings;
const hudEnabled = settings.hud !== false;
const duration = frames / fps;
const isStickman = true;
const isLightBoard = true;

const stickmanEl = document.getElementById('stickman-stage');
const hudEl = document.getElementById('hud');
const progressEl = document.getElementById('hud-progress');
const badgeEl = document.getElementById('hud-badge');
const badgeTextEl = document.getElementById('hud-badge-text');
const captionEl = document.getElementById('hud-caption');
if (!hudEnabled && hudEl) hudEl.classList.add('hidden');

let THREE = null;
let scene = null;
let renderer = null;
let camera = {
  position: { toArray: () => [0, 0, 6.4] },
  quaternion: { toArray: () => [0, 0, 0, 1] },
  fov: 44,
  updateMatrixWorld() {},
};
let update = () => {};

if (isStickman) {
  // Pure 2D SVG whiteboard mode: mount a 2x2 placeholder canvas (zero WebGL / SwiftShader RAM & CPU).
  const stub = document.createElement('canvas');
  stub.id = 'stage-canvas';
  stub.width = 2;
  stub.height = 2;
  stub.style.cssText = 'opacity:0;pointer-events:none;width:2px;height:2px;';
  document.body.appendChild(stub);
} else {
  THREE = await import('../vendor/three.module.js');
  const { createScene } = await import('./scene.js');
  scene = new THREE.Scene();
  scene.background = new THREE.Color(0xfefefc);
  camera = new THREE.PerspectiveCamera(44, width / height, 0.1, 2000);
  camera.position.set(0, 0, 6.4);
  camera.lookAt(0, 0, 0);

  renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(1);
  renderer.setSize(width, height, false);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  document.body.appendChild(renderer.domElement);

  const textures = await loadTextures();
  const created = createScene({ THREE, scene, camera, renderer, width, height, fps, frames, duration, textures, scenes });
  if (typeof created !== 'function') {
    throw new Error('createScene must return update(t)');
  }
  update = created;
}

async function loadTextures() {
  if (!THREE) return {};
  const loader = new THREE.TextureLoader();
  const textures = {};
  await Promise.all(
    assetManifest.map(
      (item) =>
        new Promise((resolve) => {
          loader.load(
            item.url,
            (tex) => {
              tex.colorSpace = THREE.SRGBColorSpace;
              const img = tex.image;
              const aspect = item.aspect || (img && img.height ? img.width / img.height : 1);
              tex.userData = { aspect, key: item.key, width: img?.width || 1, height: img?.height || 1 };
              textures[item.key] = tex;
              resolve();
            },
            undefined,
            () => resolve()
          );
        })
    )
  );
  return textures;
}

function easeOutCubic(x) { return 1 - Math.pow(1 - Math.max(0, Math.min(1, x)), 3); }
function easeOutBack(x) {
  const t = Math.max(0, Math.min(1, x));
  const c1 = 1.70158, c3 = c1 + 1;
  return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2);
}

const esc = (s) => String(s || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const seg = (t, start, dur) => Math.max(0, Math.min(1, (t - start) / Math.max(0.05, dur)));
function buildEditorialStage() {}
function updateEditorialStage() {}

function updateHud(t) {
  if (!hudEnabled || !hudEl) return;
  const pct = duration > 0 ? Math.max(0, Math.min(100, (t / duration) * 100)) : 0;
  if (progressEl) progressEl.style.width = pct.toFixed(2) + '%';
  if (!Array.isArray(scenes) || !scenes.length) {
    if (badgeEl) badgeEl.style.display = 'none';
    if (captionEl) captionEl.style.display = 'none';
    return;
  }
  let idx = 0;
  for (let i = 0; i < scenes.length; i++) {
    if (t >= (Number(scenes[i].start) || 0)) idx = i;
  }
  const sc = scenes[idx];
  const sStart = Number(sc.start) || 0;
  const sEnd = Math.max(sStart + 0.25, Number(sc.end) || duration);
  const localT = Math.max(0, t - sStart);
  const ratio = Math.max(0, Math.min(1, localT / (sEnd - sStart)));

  if (badgeEl && badgeTextEl) {
    const label = String(sc.title || ('Scene ' + (idx + 1))).trim();
    badgeTextEl.textContent = '#' + (idx + 1) + '  ' + label;
    const pop = Math.min(1, localT / 0.22);
    badgeEl.style.opacity = String(0.35 + 0.65 * pop);
    badgeEl.style.transform = 'translateY(' + ((1 - pop) * -10).toFixed(1) + 'px)';
  }

  if (captionEl) {
    const timed = Array.isArray(sc.words) && sc.words.length ? sc.words : null;
    const words = timed
      ? timed.map((w) => String((w && w.text) || '').trim()).filter(Boolean)
      : String(sc.voiceover || sc.caption || sc.title || '').trim().split(/\\s+/).filter(Boolean);
    if (!words.length) { captionEl.style.display = 'none'; return; }
    captionEl.style.display = 'inline-flex';
    const chunkSize = 4;
    let activeWordIdx = 0;
    if (timed && timed.length === words.length) {
      for (let i = 0; i < timed.length; i++) {
        if (localT >= (Number(timed[i].start) || 0)) activeWordIdx = i;
      }
      activeWordIdx = Math.max(0, Math.min(words.length - 1, activeWordIdx));
    } else {
      activeWordIdx = Math.min(words.length - 1, Math.floor(ratio * words.length));
    }
    const chunkStart = Math.floor(activeWordIdx / chunkSize) * chunkSize;
    const chunk = words.slice(chunkStart, chunkStart + chunkSize);
    captionEl.textContent = '';
    for (let i = 0; i < chunk.length; i++) {
      const span = document.createElement('span');
      span.className = 'hud-word' + (chunkStart + i === activeWordIdx ? ' active' : '');
      span.textContent = chunk[i];
      captionEl.appendChild(span);
    }
  }
}

// ---- Studio Editorial Stickman Whiteboard Explainer Engine ----
function stkPalette() {
  return {
    bg: '#faf8f5', grid: 'rgba(24,24,27,0.09)', ink: '#18181b', muted: '#52525b',
    accent: '#facc15', accentSoft: '#fef9c3', accent2: '#4f46e5', accent2Soft: '#eef2ff',
    card: '#ffffff', cardStroke: '#18181b', shadow: 'rgba(24,24,27,0.11)',
    bad: '#ef4444', badBg: '#fef2f2', good: '#10b981', goodBg: '#ecfdf5',
    badgeBg: 'rgba(24,24,27,0.06)', statText: '#18181b',
  };
}

function cleanItemLabel(str) {
  return String(str || '').trim().replace(/^(?:\\d+[.)]\\s*|[-•*]\\s*)/, '').trim();
}

function sketchRect(x, y, w, h, rx, fill, stroke, sw, extra) {
  const cx = x + w / 2;
  const cy = y + h / 2;
  const off = '<rect x="' + (x + 6) + '" y="' + (y + 6) + '" width="' + w + '" height="' + h + '" rx="' + rx + '" fill="rgba(24,24,27,0.10)"/>';
  const main = '<rect x="' + x + '" y="' + y + '" width="' + w + '" height="' + h + '" rx="' + rx + '" fill="' + fill + '" stroke="' + stroke + '" stroke-width="' + sw + '"' + (extra ? ' ' + extra : '') + '/>';
  const ghost = '<rect x="' + (x + 1.4) + '" y="' + (y - 1.2) + '" width="' + w + '" height="' + h + '" rx="' + rx + '" fill="none" stroke="' + stroke + '" stroke-width="1.6" opacity="0.18" transform="rotate(-0.3 ' + cx.toFixed(1) + ' ' + cy.toFixed(1) + ')"/>';
  return off + main + ghost;
}

function drawMarkerTip(x, y, angleDeg) {
  return '<g transform="translate(' + x.toFixed(1) + ',' + y.toFixed(1) + ') rotate(' + (angleDeg || -32) + ')">' +
    '<polygon points="0,0 -6,-14 6,-14" fill="#4f46e5" stroke="#18181b" stroke-width="2" stroke-linejoin="round"/>' +
    '<rect x="-7" y="-44" width="14" height="30" rx="3" fill="#facc15" stroke="#18181b" stroke-width="2.2"/>' +
    '<rect x="-7" y="-52" width="14" height="9" rx="2" fill="#4f46e5" stroke="#18181b" stroke-width="2"/>' +
    '</g>';
}

function drawMarqueeCursor(x, y, w, h, cursorX, cursorY) {
  const hw = w / 2, hh = h / 2;
  const pts = [[-hw,-hh],[0,-hh],[hw,-hh],[hw,0],[hw,hh],[0,hh],[-hw,hh],[-hw,0]];
  const handles = pts.map(([px, py]) =>
    '<rect x="' + (x + px - 5).toFixed(1) + '" y="' + (y + py - 5).toFixed(1) + '" width="10" height="10" rx="2" fill="#ffffff" stroke="#4f46e5" stroke-width="2.2"/>'
  ).join('');
  const arrow = '<g transform="translate(' + cursorX.toFixed(1) + ',' + cursorY.toFixed(1) + ')">' +
    '<path d="M0,0 L0,24 L6,18 L11,29 L15,27 L10,16 L18,16 Z" fill="#ffffff" stroke="#18181b" stroke-width="2.4" stroke-linejoin="round"/>' +
    '</g>';
  return '<g>' +
    '<rect x="' + (x - hw).toFixed(1) + '" y="' + (y - hh).toFixed(1) + '" width="' + w.toFixed(1) + '" height="' + h.toFixed(1) + '" rx="14" fill="none" stroke="#4f46e5" stroke-width="2.4" stroke-dasharray="8 6"/>' +
    handles + arrow + '</g>';
}

function wrapSvgLines(str, maxChars, maxLines) {
  const words = String(str || '').trim().split(/\\s+/).filter(Boolean);
  const out = [];
  let cur = '';
  for (const w of words) {
    const next = cur ? cur + ' ' + w : w;
    if (next.length > maxChars && cur) { out.push(cur); cur = w; }
    else cur = next;
  }
  if (cur) out.push(cur);
  return out.slice(0, maxLines || 3);
}

function drawStickmanSvg(cx, cy, scale, pose, t, P) {
  const bob = Math.sin(t * 3.8) * 3.5;
  const blink = (Math.floor(t * 1.15) % 5 === 0) && ((t * 1.15) % 1 > 0.87);
  const talkAmt = Math.abs(Math.sin(t * 11.5));
  const wave = Math.sin(t * 8.5) * 16;

  // Curved quadratic-Bezier limb definitions: [ctrlX, ctrlY, endX, endY]
  let la = [-36, -38, -48, -22], ra = [36, -38, 48, -22];
  let ll = [-18, 28, -26, 56], rl = [18, 28, 26, 56];
  let headTilt = Math.sin(t * 2.0) * 3.5;
  let prop = '';
  let brow = '<path d="M -16 -113 Q -10 -116 -5 -113" fill="none" stroke="' + P.ink + '" stroke-width="3.2" stroke-linecap="round"/>' +
             '<path d="M 5 -113 Q 10 -116 16 -113" fill="none" stroke="' + P.ink + '" stroke-width="3.2" stroke-linecap="round"/>';
  let mouth = talkAmt > 0.42
    ? '<path d="M -8 -85 Q 0 ' + (-75 - talkAmt * 4).toFixed(1) + ' 8 -85 Z" fill="' + P.ink + '"/>'
    : '<path d="M -9 -85 Q 0 -78 9 -85" fill="none" stroke="' + P.ink + '" stroke-width="3.4" stroke-linecap="round"/>';

  if (pose === 'wave') {
    la = [-40, -34, -50, -14];
    ra = [44, -84, 56 + wave * 0.35, -110 + wave * 0.25];
    headTilt = Math.sin(t * 3.2) * 5;
    prop = '<g transform="translate(' + ra[2].toFixed(1) + ',' + ra[3].toFixed(1) + ') rotate(-26)">' +
      '<rect x="-4" y="-30" width="9" height="30" rx="3" fill="' + P.accent2 + '" stroke="' + P.ink + '" stroke-width="2"/>' +
      '<polygon points="-4,-30 5,-30 0.5,-39" fill="' + P.accent + '"/></g>';
  } else if (pose === 'think') {
    la = [-34, -36, -24, -18];
    ra = [34, -68, 16, -90];
    headTilt = -7 + Math.sin(t * 2) * 2.5;
    const tb = Math.sin(t * 3.0) * 4;
    prop = '<circle cx="36" cy="-120" r="5.5" fill="' + P.accentSoft + '" stroke="' + P.ink + '" stroke-width="2.2"/>' +
           '<circle cx="49" cy="-133" r="8.5" fill="' + P.accent2Soft + '" stroke="' + P.ink + '" stroke-width="2.2"/>' +
           '<g transform="translate(69,' + (-146 + tb).toFixed(1) + ')">' +
           '<circle cx="0" cy="0" r="20" fill="#ffffff" stroke="' + P.ink + '" stroke-width="3"/>' +
           '<text x="0" y="9" text-anchor="middle" font-size="28" font-weight="900" fill="' + P.accent2 + '">?</text></g>';
    brow = '<path d="M -16 -114 Q -10 -111 -5 -112" fill="none" stroke="' + P.ink + '" stroke-width="3.2" stroke-linecap="round"/>' +
           '<path d="M 5 -116 Q 11 -120 16 -115" fill="none" stroke="' + P.ink + '" stroke-width="3.2" stroke-linecap="round"/>';
    mouth = '<path d="M -7 -83 Q 0 -86 7 -82" fill="none" stroke="' + P.ink + '" stroke-width="3.2" stroke-linecap="round"/>';
  } else if (pose === 'point') {
    la = [-34, -34, -40, -10];
    ra = [48, -68, 86, -88 + Math.sin(t * 5.2) * 4];
    headTilt = 4;
    prop = '<g transform="translate(' + ra[2].toFixed(1) + ',' + ra[3].toFixed(1) + ') rotate(42)">' +
      '<rect x="-4" y="-34" width="10" height="34" rx="3" fill="' + P.accent2 + '" stroke="' + P.ink + '" stroke-width="2.2"/>' +
      '<polygon points="-4,-34 6,-34 1,-44" fill="' + P.accent + '"/></g>';
  } else if (pose === 'compare') {
    la = [-48, -56, -74, -74 + Math.sin(t * 3.0) * 6];
    ra = [48, -56, 74, -74 - Math.sin(t * 3.0) * 6];
    prop = '<circle cx="' + la[2].toFixed(1) + '" cy="' + la[3].toFixed(1) + '" r="10" fill="' + P.bad + '" stroke="' + P.ink + '" stroke-width="2.4"/>' +
           '<circle cx="' + ra[2].toFixed(1) + '" cy="' + ra[3].toFixed(1) + '" r="10" fill="' + P.good + '" stroke="' + P.ink + '" stroke-width="2.4"/>';
  } else if (pose === 'celebrate') {
    la = [-46, -82, -56, -118 + Math.sin(t * 7.5) * 5];
    ra = [46, -82, 56, -118 - Math.sin(t * 7.5) * 5];
    ll = [-24, 26, -34, 54]; rl = [24, 26, 34, 54];
    const glowR = 26 + Math.sin(t * 5.5) * 3.5;
    const cf = Math.sin(t * 6.5) * 6;
    prop = '<g transform="translate(0,-174)">' +
      '<circle cx="0" cy="0" r="' + glowR.toFixed(1) + '" fill="' + P.accent + '" opacity="0.28"/>' +
      '<circle cx="0" cy="0" r="16" fill="' + P.accent + '" stroke="' + P.ink + '" stroke-width="3"/>' +
      '<rect x="-6" y="14" width="12" height="7" rx="2" fill="' + P.muted + '" stroke="' + P.ink + '" stroke-width="2"/>' +
      '<line x1="-28" y1="-12" x2="-36" y2="-18" stroke="' + P.accent + '" stroke-width="4" stroke-linecap="round"/>' +
      '<line x1="28" y1="-12" x2="36" y2="-18" stroke="' + P.accent + '" stroke-width="4" stroke-linecap="round"/>' +
      '<line x1="0" y1="-26" x2="0" y2="-36" stroke="' + P.accent + '" stroke-width="4" stroke-linecap="round"/>' +
      '<rect x="' + (-64 + cf).toFixed(1) + '" y="16" width="10" height="10" rx="2" fill="' + P.good + '" transform="rotate(24 -60 20)"/>' +
      '<rect x="' + (56 - cf).toFixed(1) + '" y="10" width="10" height="10" rx="2" fill="' + P.accent2 + '" transform="rotate(-22 60 15)"/>' +
      '</g>';
    mouth = '<path d="M -11 -86 Q 0 -72 11 -86 Z" fill="' + P.ink + '"/>';
  } else if (pose === 'shock') {
    la = [-44, -74, -60, -96];
    ra = [44, -74, 60, -96];
    const exS = (1 + Math.sin(t * 9) * 0.08).toFixed(2);
    prop = '<g transform="translate(66,-142) scale(' + exS + ')"><text x="0" y="14" text-anchor="middle" font-size="50" font-weight="900" fill="' + P.bad + '">!</text></g>' +
           '<g transform="translate(-68,-140) scale(' + exS + ')"><text x="0" y="14" text-anchor="middle" font-size="42" font-weight="900" fill="' + P.accent2 + '">!</text></g>';
    brow = '<path d="M -16 -119 Q -10 -122 -5 -116" fill="none" stroke="' + P.ink + '" stroke-width="3.2" stroke-linecap="round"/>' +
           '<path d="M 5 -116 Q 10 -122 16 -119" fill="none" stroke="' + P.ink + '" stroke-width="3.2" stroke-linecap="round"/>';
    mouth = '<ellipse cx="0" cy="-83" rx="6.5" ry="' + (6 + talkAmt * 3).toFixed(1) + '" fill="' + P.ink + '"/>';
  }

  const eyeY = -100;
  const eyes = blink
    ? '<path d="M -14 ' + eyeY + ' Q -10 ' + (eyeY + 3) + ' -6 ' + eyeY + '" fill="none" stroke="' + P.ink + '" stroke-width="3.4" stroke-linecap="round"/>' +
      '<path d="M 6 ' + eyeY + ' Q 10 ' + (eyeY + 3) + ' 14 ' + eyeY + '" fill="none" stroke="' + P.ink + '" stroke-width="3.4" stroke-linecap="round"/>'
    : '<circle cx="-10" cy="' + eyeY + '" r="4.6" fill="' + P.ink + '"/><circle cx="-8.6" cy="' + (eyeY - 1.5) + '" r="1.5" fill="#ffffff"/>' +
      '<circle cx="10" cy="' + eyeY + '" r="4.6" fill="' + P.ink + '"/><circle cx="11.4" cy="' + (eyeY - 1.5) + '" r="1.5" fill="#ffffff"/>';

  return '<g transform="translate(' + cx + ',' + (cy + bob) + ') scale(' + scale + ')">' +
    // Soft floor shadow
    '<ellipse cx="0" cy="60" rx="46" ry="8.5" fill="rgba(24,24,27,0.14)"/>' +
    // Curved legs
    '<path d="M 0 0 Q ' + ll[0] + ' ' + ll[1] + ' ' + ll[2] + ' ' + ll[3] + '" fill="none" stroke="' + P.ink + '" stroke-width="8.5" stroke-linecap="round"/>' +
    '<path d="M 0 0 Q ' + rl[0] + ' ' + rl[1] + ' ' + rl[2] + ' ' + rl[3] + '" fill="none" stroke="' + P.ink + '" stroke-width="8.5" stroke-linecap="round"/>' +
    // Rounded shoes
    '<ellipse cx="' + (ll[2] - 4) + '" cy="' + (ll[3] + 2) + '" rx="9" ry="5" fill="' + P.ink + '"/>' +
    '<ellipse cx="' + (rl[2] + 4) + '" cy="' + (rl[3] + 2) + '" rx="9" ry="5" fill="' + P.ink + '"/>' +
    // Torso jacket/shirt
    '<rect x="-15" y="-66" width="30" height="68" rx="14" fill="' + P.accent2 + '" stroke="' + P.ink + '" stroke-width="4.5"/>' +
    '<polygon points="-6,-66 6,-66 0,-46" fill="#ffffff"/>' +
    // Curved arms
    '<path d="M -12 -56 Q ' + la[0] + ' ' + la[1] + ' ' + la[2] + ' ' + la[3] + '" fill="none" stroke="' + P.ink + '" stroke-width="8" stroke-linecap="round"/>' +
    '<path d="M 12 -56 Q ' + ra[0] + ' ' + ra[1] + ' ' + ra[2] + ' ' + ra[3] + '" fill="none" stroke="' + P.ink + '" stroke-width="8" stroke-linecap="round"/>' +
    // Hands
    '<circle cx="' + la[2] + '" cy="' + la[3] + '" r="5" fill="#ffffff" stroke="' + P.ink + '" stroke-width="3"/>' +
    '<circle cx="' + ra[2] + '" cy="' + ra[3] + '" r="5" fill="#ffffff" stroke="' + P.ink + '" stroke-width="3"/>' +
    // Expressive Head
    '<g transform="rotate(' + headTilt.toFixed(1) + ' 0 -98)">' +
      '<circle cx="3" cy="-95" r="31" fill="rgba(24,24,27,0.09)"/>' +
      '<circle cx="0" cy="-98" r="31" fill="#ffffff" stroke="' + P.ink + '" stroke-width="6.5"/>' +
      '<ellipse cx="-16" cy="-89" rx="5.5" ry="3.2" fill="#fda4af" opacity="0.6"/>' +
      '<ellipse cx="16" cy="-89" rx="5.5" ry="3.2" fill="#fda4af" opacity="0.6"/>' +
      brow + eyes + mouth +
    '</g>' +
    prop +
    '</g>';
}

function drawStickmanFrame(t) {
  if (!isStickman || !stickmanEl || !Array.isArray(scenes) || !scenes.length) return;
  let activeIdx = 0;
  for (let i = 0; i < scenes.length; i++) {
    if (t >= (Number(scenes[i].start) || 0)) activeIdx = i;
  }
  const sc = scenes[activeIdx];
  const sStart = Number(sc.start) || 0;
  const localT = Math.max(0, t - sStart);
  const drawP = easeOutCubic(localT / 0.52);
  const popP = easeOutBack(localT / 0.40);
  const P = stkPalette();

  const rawLayout = String(sc.layout || (activeIdx === 0 ? 'hook' : activeIdx === scenes.length - 1 ? 'proof' : activeIdx === 1 ? 'example' : activeIdx === 2 ? 'compare' : 'chart'));
  const prevLayout = activeIdx > 0 ? String(scenes[activeIdx - 1].layout || '') : '';
  // Alternate repeated `example` scenes into a connected Process Flow diagram for rich visual variety.
  const layout = (rawLayout === 'example' && (prevLayout === 'example' || activeIdx === 3)) ? 'steps' : rawLayout;
  const pose = String(sc.pose || (layout === 'hook' ? 'shock' : layout === 'example' ? 'point' : layout === 'steps' ? 'point' : layout === 'compare' ? 'compare' : layout === 'chart' ? 'think' : 'celebrate'));
  const items = Array.isArray(sc.items) ? sc.items : [];
  const stat = String(sc.stat || '').trim();
  const captionLines = wrapSvgLines(sc.caption || sc.title || 'Giải thích nhanh', 20, 2);

  // Studio dot grid background
  let grid = '';
  for (let x = 36; x < 720; x += 48) {
    for (let y = 36; y < 1280; y += 48) {
      grid += '<circle cx="' + x + '" cy="' + y + '" r="2.0" fill="' + P.grid + '"/>';
    }
  }

  let body = '';
  let stickX = 165, stickY = 895, stickScale = 1.44;

  if (layout === 'hook') {
    stickX = 360; stickY = 890; stickScale = 1.66;
    const badgeScale = 0.5 + 0.5 * easeOutBack(seg(localT, 0.0, 0.4));
    const dragP = easeOutCubic(seg(localT, 0.42, 0.42));
    const isDragging = localT >= 0.42 && localT <= 0.98;
    const statY = 265 + (1 - dragP) * -28;
    const statX = 360 + (1 - dragP) * 18;
    if (stat) {
      const sweepW = Math.round(310 * easeOutCubic(seg(localT, 0.14, 0.38)));
      body += '<g transform="translate(' + statX.toFixed(1) + ',' + statY.toFixed(1) + ') scale(' + badgeScale.toFixed(3) + ')">' +
        '<rect x="-155" y="-66" width="' + sweepW + '" height="132" rx="28" fill="' + P.accentSoft + '" transform="rotate(-2)"/>' +
        sketchRect(-136, -58, 272, 116, 58, P.accent, P.ink, 5, '') +
        '<text x="0" y="21" text-anchor="middle" font-size="64" font-weight="900" fill="' + P.statText + '">' + esc(stat) + '</text>' +
        '</g>';
      if (isDragging) {
        body += drawMarqueeCursor(statX, statY, 294, 138, statX + 102, statY + 46);
      }
    }
    const hookLines = wrapSvgLines(sc.caption || sc.title || 'Giải thích nhanh', 15, 3);
    const ty = stat ? 430 : 340;
    hookLines.forEach((ln, idx) => {
      const e = easeOutBack(seg(localT, 0.12 + idx * 0.1, 0.36));
      body += '<text x="360" y="' + (ty + idx * 78) + '" text-anchor="middle" font-size="60" font-weight="900" fill="' + P.ink + '" opacity="' + Math.min(1, e * 1.2).toFixed(2) + '" transform="translate(0,' + ((1 - e) * 24).toFixed(1) + ')">' + esc(ln) + '</text>';
    });
    const underP = easeOutCubic(seg(localT, 0.34, 0.48));
    const underLen = 420;
    const underY = ty + hookLines.length * 78 - 34;
    body += '<path d="M 150 ' + underY + ' Q 360 ' + (underY + 24) + ' 570 ' + (underY - 4) + '" fill="none" stroke="' + P.accent2 + '" stroke-width="10" stroke-linecap="round" stroke-dasharray="' + underLen + '" stroke-dashoffset="' + ((1 - underP) * underLen).toFixed(1) + '"/>';
    if (underP > 0.02 && underP < 0.99) {
      const tipX = 150 + 420 * underP;
      const tipY = underY + 12 * Math.sin(Math.PI * underP);
      body += drawMarkerTip(tipX, tipY, -28);
    }
  } else if (layout === 'example') {
    stickX = 148; stickY = 900; stickScale = 1.36;
    const headLines = wrapSvgLines(sc.caption || sc.title || 'Ví dụ thực tế', 22, 2);
    const cardH = headLines.length > 1 ? 520 : 478;
    const listTop = headLines.length > 1 ? 450 : 408;
    const badgeLabel = esc(String(sc.title || 'VÍ DỤ THỰC TẾ').toUpperCase().slice(0, 22));
    body += '<g transform="translate(0,' + ((1 - popP) * 24).toFixed(1) + ')">' +
      sketchRect(66, 184, 588, cardH, 30, P.card, P.cardStroke, 4.5, '') +
      '<rect x="102" y="216" width="' + Math.max(176, Math.min(340, badgeLabel.length * 14 + 44)) + '" height="42" rx="21" fill="' + P.accent + '" stroke="' + P.ink + '" stroke-width="2.5"/>' +
      '<text x="124" y="245" font-size="20" font-weight="900" fill="' + P.statText + '">' + badgeLabel + '</text>';
    headLines.forEach((ln, idx) => {
      body += '<text x="102" y="' + (318 + idx * 50) + '" font-size="40" font-weight="900" fill="' + P.ink + '">' + esc(ln) + '</text>';
    });
    const exItems = items.length ? items.slice(0, 3) : [
      { label: 'Bắt đầu từ bước nhỏ mỗi ngày' },
      { label: 'Tích lũy đều đặn liên tục' },
      { label: 'Kết quả bùng nổ rõ rệt' },
    ];
    exItems.forEach((it, idx) => {
      const ep = easeOutBack((localT - 0.16 - idx * 0.20) / 0.34);
      const iy = listTop + idx * 80;
      const lbl = cleanItemLabel(it.label || '');
      body += '<g opacity="' + Math.max(0, Math.min(1, ep)).toFixed(2) + '" transform="translate(' + ((1 - ep) * 32).toFixed(1) + ',0)">' +
        '<rect x="100" y="' + (iy - 34) + '" width="520" height="62" rx="16" fill="' + (idx % 2 === 0 ? P.accent2Soft : P.bg) + '" stroke="rgba(24,24,27,0.08)" stroke-width="2"/>' +
        '<circle cx="136" cy="' + (iy - 3) + '" r="19" fill="' + P.accent2 + '"/>' +
        '<text x="136" y="' + (iy + 5) + '" text-anchor="middle" font-size="22" font-weight="900" fill="#ffffff">' + (idx + 1) + '</text>' +
        '<text x="172" y="' + (iy + 6) + '" font-size="28" font-weight="800" fill="' + P.ink + '">' + esc(lbl) + '</text>' +
        '</g>';
    });
    body += '<path d="M 278 768 Q 375 740 422 ' + (184 + cardH + 14) + '" fill="none" stroke="' + P.accent2 + '" stroke-width="5.5" stroke-linecap="round" stroke-dasharray="260" stroke-dashoffset="' + ((1 - drawP) * 260).toFixed(1) + '"/>';
    body += '</g>';
  } else if (layout === 'steps') {
    // Connected editorial Process Flow (e.g. Propose -> Probe -> Compose)
    stickX = 148; stickY = 910; stickScale = 1.28;
    const headLines = wrapSvgLines(sc.caption || sc.title || 'Quy trình hoạt động', 24, 2);
    headLines.forEach((ln, idx) => {
      body += '<text x="360" y="' + (212 + idx * 48) + '" text-anchor="middle" font-size="40" font-weight="900" fill="' + P.ink + '">' + esc(ln) + '</text>';
    });
    const flowTop = headLines.length > 1 ? 304 : 268;
    const flowItems = items.length ? items.slice(0, 3) : [
      { label: 'Đề xuất cải tiến' },
      { label: 'Chạy thử nghiệm' },
      { label: 'Ghép kết quả tốt nhất' },
    ];
    const nodeColors = [P.accent2, '#f59e0b', P.good];
    const nodeBgs = [P.accent2Soft, P.accentSoft, P.goodBg];
    flowItems.forEach((it, idx) => {
      const ep = easeOutBack((localT - idx * 0.22) / 0.36);
      const ny = flowTop + idx * 142;
      const lbl = cleanItemLabel(it.label || '');
      const col = nodeColors[idx % nodeColors.length];
      body += '<g opacity="' + Math.max(0, Math.min(1, ep)).toFixed(2) + '" transform="translate(' + ((1 - ep) * 44).toFixed(1) + ',0)">' +
        sketchRect(78, ny, 564, 96, 24, nodeBgs[idx % nodeBgs.length], P.ink, 4, '') +
        '<rect x="102" y="' + (ny + 22) + '" width="52" height="52" rx="16" fill="' + col + '" stroke="' + P.ink + '" stroke-width="2.5"/>' +
        '<text x="128" y="' + (ny + 58) + '" text-anchor="middle" font-size="28" font-weight="900" fill="#ffffff">' + (idx + 1) + '</text>' +
        '<text x="176" y="' + (ny + 58) + '" font-size="31" font-weight="900" fill="' + P.ink + '">' + esc(lbl) + '</text>' +
        '</g>';
      if (idx < flowItems.length - 1) {
        const ay1 = ny + 100, ay2 = ny + 138;
        body += '<path d="M 360 ' + ay1 + ' L 360 ' + (ay2 - 4) + '" fill="none" stroke="' + col + '" stroke-width="5.5" stroke-linecap="round" stroke-dasharray="50" stroke-dashoffset="' + ((1 - drawP) * 50).toFixed(1) + '"/>' +
          '<polygon points="350,' + (ay2 - 12) + ' 370,' + (ay2 - 12) + ' 360,' + ay2 + '" fill="' + col + '" opacity="' + drawP.toFixed(2) + '"/>';
      }
    });
  } else if (layout === 'compare') {
    stickX = 360; stickY = 915; stickScale = 1.26;
    const headLines = wrapSvgLines(sc.caption || sc.title || 'So sánh nhanh', 24, 2);
    headLines.forEach((ln, idx) => {
      body += '<text x="360" y="' + (214 + idx * 48) + '" text-anchor="middle" font-size="40" font-weight="900" fill="' + P.ink + '">' + esc(ln) + '</text>';
    });
    const cardTop = headLines.length > 1 ? 302 : 268;
    const badItem = items.find((x) => x && x.good === false) || items[0] || { label: 'Làm theo cảm tính' };
    const goodItem = items.find((x) => x && x.good === true) || items[1] || { label: 'Áp dụng công thức đúng' };
    const eL = easeOutBack((localT - 0.08) / 0.42);
    const eR = easeOutBack((localT - 0.24) / 0.42);
    // Bad card
    body += '<g transform="translate(' + ((1 - eL) * -70).toFixed(1) + ',0)" opacity="' + Math.max(0, Math.min(1, eL * 1.2)).toFixed(2) + '">' +
      sketchRect(50, cardTop, 294, 382, 26, P.badBg, P.bad, 4.5, '') +
      '<circle cx="197" cy="' + (cardTop + 76) + '" r="34" fill="' + P.bad + '" stroke="' + P.ink + '" stroke-width="2.5"/>' +
      '<text x="197" y="' + (cardTop + 91) + '" text-anchor="middle" font-size="40" font-weight="900" fill="#ffffff">✗</text>' +
      '<text x="197" y="' + (cardTop + 154) + '" text-anchor="middle" font-size="24" font-weight="900" fill="' + P.bad + '">CÁCH CŨ</text>';
    wrapSvgLines(cleanItemLabel(badItem.label || ''), 14, 3).forEach((ln, k) => {
      body += '<text x="197" y="' + (cardTop + 214 + k * 38) + '" text-anchor="middle" font-size="28" font-weight="800" fill="' + P.ink + '">' + esc(ln) + '</text>';
    });
    body += '</g>';
    // Good card
    body += '<g transform="translate(' + ((1 - eR) * 70).toFixed(1) + ',0)" opacity="' + Math.max(0, Math.min(1, eR * 1.2)).toFixed(2) + '">' +
      sketchRect(376, cardTop, 294, 382, 26, P.goodBg, P.good, 4.5, '') +
      '<circle cx="523" cy="' + (cardTop + 76) + '" r="34" fill="' + P.good + '" stroke="' + P.ink + '" stroke-width="2.5"/>' +
      '<text x="523" y="' + (cardTop + 91) + '" text-anchor="middle" font-size="40" font-weight="900" fill="#ffffff">✓</text>' +
      '<text x="523" y="' + (cardTop + 154) + '" text-anchor="middle" font-size="24" font-weight="900" fill="' + P.good + '">CÁCH MỚI</text>';
    wrapSvgLines(cleanItemLabel(goodItem.label || ''), 14, 3).forEach((ln, k) => {
      body += '<text x="523" y="' + (cardTop + 214 + k * 38) + '" text-anchor="middle" font-size="28" font-weight="800" fill="' + P.ink + '">' + esc(ln) + '</text>';
    });
    body += '</g>';
    // VS pill
    body += '<circle cx="360" cy="' + (cardTop + 190) + '" r="34" fill="' + P.accent + '" stroke="' + P.ink + '" stroke-width="4"/>' +
      '<text x="360" y="' + (cardTop + 201) + '" text-anchor="middle" font-size="26" font-weight="900" fill="' + P.statText + '">VS</text>';
  } else if (layout === 'chart') {
    stickX = 148; stickY = 918; stickScale = 1.24;
    const headLines = wrapSvgLines(sc.caption || sc.title || 'Chứng minh bằng số liệu', 24, 2);
    headLines.forEach((ln, idx) => {
      body += '<text x="360" y="' + (210 + idx * 46) + '" text-anchor="middle" font-size="38" font-weight="900" fill="' + P.ink + '">' + esc(ln) + '</text>';
    });
    const chartTop = headLines.length > 1 ? 320 : 284;
    const chartBottom = 646;
    const bars = items.length ? items.slice(0, 4) : [
      { label: 'Ngày 1', value: 18 },
      { label: 'Ngày 30', value: 36 },
      { label: 'Ngày 180', value: 64 },
      { label: 'Ngày 365', value: 98 },
    ];
    const maxVal = Math.max(1, ...bars.map((b) => Math.max(1, Number(b.value) || 10)));
    // Subtle card backing behind chart
    body += sketchRect(56, chartTop - 22, 608, chartBottom - chartTop + 114, 26, P.card, P.ink, 3.8, '');
    // Horizontal dashed grid lines
    for (let g = 1; g <= 3; g++) {
      const gy = chartBottom - ((chartBottom - chartTop - 36) * g / 3);
      body += '<line x1="94" y1="' + gy.toFixed(1) + '" x2="626" y2="' + gy.toFixed(1) + '" stroke="rgba(24,24,27,0.10)" stroke-width="2" stroke-dasharray="6 6"/>';
    }
    // Axes
    body += '<line x1="94" y1="' + chartBottom + '" x2="626" y2="' + chartBottom + '" stroke="' + P.ink + '" stroke-width="4.5" stroke-linecap="round"/>';
    const slotW = 500 / bars.length;
    const barColors = [P.accent2, P.good, '#8b5cf6', P.accent];
    bars.forEach((b, idx) => {
      const val = Math.max(0.5, Number(b.value) || 10);
      const frac = Math.min(1, val / maxVal);
      const grow = easeOutCubic((localT - idx * 0.14) / 0.56);
      const maxBarH = chartBottom - chartTop - 52;
      const bh = Math.max(16, frac * maxBarH * grow);
      const bw = Math.min(92, slotW * 0.62);
      const bx = 110 + idx * slotW + (slotW - bw) / 2;
      const by = chartBottom - bh;
      const fill = barColors[idx % barColors.length];
      const dispVal = Number.isInteger(val) ? String(Math.round(val * grow)) : (val * grow).toFixed(1);
      const valLabel = String(b.label || '').includes('%') ? dispVal + '%' : '+' + dispVal;
      body += '<rect x="' + (bx + 5).toFixed(1) + '" y="' + (by + 5).toFixed(1) + '" width="' + bw.toFixed(1) + '" height="' + Math.max(1, bh - 5).toFixed(1) + '" rx="14" fill="rgba(24,24,27,0.10)"/>';
      body += '<rect x="' + bx.toFixed(1) + '" y="' + by.toFixed(1) + '" width="' + bw.toFixed(1) + '" height="' + bh.toFixed(1) + '" rx="14" fill="' + fill + '" stroke="' + P.ink + '" stroke-width="3.2"/>';
      body += '<text x="' + (bx + bw / 2).toFixed(1) + '" y="' + (by - 12).toFixed(1) + '" text-anchor="middle" font-size="27" font-weight="900" fill="' + P.ink + '" opacity="' + Math.min(1, grow * 1.4).toFixed(2) + '">' + valLabel + '</text>';
      const axisLines = wrapSvgLines(cleanItemLabel(b.label || ''), 12, 2);
      axisLines.forEach((aln, k) => {
        body += '<text x="' + (bx + bw / 2).toFixed(1) + '" y="' + (chartBottom + 32 + k * 24) + '" text-anchor="middle" font-size="20" font-weight="800" fill="' + P.muted + '">' + esc(aln) + '</text>';
      });
    });
  } else {
    // proof / steps
    stickX = 148; stickY = 918; stickScale = 1.26;
    const headLines = wrapSvgLines(sc.caption || sc.title || 'Kết luận & áp dụng', 24, 2);
    headLines.forEach((ln, idx) => {
      body += '<text x="360" y="' + (210 + idx * 46) + '" text-anchor="middle" font-size="40" font-weight="900" fill="' + P.ink + '">' + esc(ln) + '</text>';
    });
    const proofTop = headLines.length > 1 ? 296 : 268;
    const steps = items.length ? items.slice(0, 3) : [
      { label: 'Chọn 1 thói quen nhỏ' },
      { label: 'Lặp lại đúng giờ mỗi ngày' },
      { label: 'Tận hưởng sức mạnh lãi kép' },
    ];
    steps.forEach((st, idx) => {
      const ep = easeOutBack((localT - idx * 0.22) / 0.38);
      const sy = proofTop + idx * 124;
      const lbl = cleanItemLabel(st.label || '');
      const isLast = idx === steps.length - 1;
      body += '<g opacity="' + Math.max(0, Math.min(1, ep)).toFixed(2) + '" transform="translate(' + ((1 - ep) * 48).toFixed(1) + ',0)">' +
        sketchRect(74, sy, 572, 92, 22, isLast ? P.accentSoft : P.card, P.ink, 4.2, '') +
        '<circle cx="132" cy="' + (sy + 46) + '" r="26" fill="' + (isLast ? P.accent : P.accent2) + '" stroke="' + P.ink + '" stroke-width="2.5"/>' +
        '<text x="132" y="' + (sy + 55) + '" text-anchor="middle" font-size="28" font-weight="900" fill="' + (isLast ? P.ink : '#ffffff') + '">' + (idx + 1) + '</text>' +
        '<text x="178" y="' + (sy + 56) + '" font-size="29" font-weight="900" fill="' + P.ink + '">' + esc(lbl) + '</text>' +
        '</g>';
      if (!isLast) {
        body += '<line x1="132" y1="' + (sy + 94) + '" x2="132" y2="' + (sy + 122) + '" stroke="' + P.accent2 + '" stroke-width="4.5" stroke-dasharray="36" stroke-dashoffset="' + ((1 - drawP) * 36).toFixed(1) + '"/>';
      }
    });
    const stampE = easeOutBack((localT - 0.52) / 0.35);
    body += '<g transform="translate(476,' + (proofTop + 420) + ') rotate(-5) scale(' + (0.4 + 0.6 * stampE).toFixed(3) + ')" opacity="' + Math.max(0, Math.min(1, stampE)).toFixed(2) + '">' +
      '<rect x="-148" y="-34" width="296" height="68" rx="16" fill="' + P.goodBg + '" stroke="' + P.good + '" stroke-width="4.5"/>' +
      '<text x="0" y="10" text-anchor="middle" font-size="26" font-weight="900" fill="' + P.good + '">✓ SẴN SÀNG ÁP DỤNG</text>' +
      '</g>';
  }

  const stkEnter = easeOutBack(localT / 0.34);
  const stkOffsetY = (1 - stkEnter) * 40;
  const sparkleFloat = Math.sin(t * 2.6) * 8;
  const sparkles = '<g opacity="0.45">' +
    '<text x="72" y="' + (182 + sparkleFloat).toFixed(1) + '" font-size="28" font-weight="900" fill="' + P.accent2 + '">✦</text>' +
    '<text x="628" y="' + (214 - sparkleFloat).toFixed(1) + '" font-size="22" font-weight="900" fill="' + P.accent + '">✦</text>' +
    '<text x="606" y="' + (826 + sparkleFloat * 0.7).toFixed(1) + '" font-size="26" font-weight="900" fill="' + P.good + '">✦</text>' +
    '</g>';
  const paperDefs =
    '<defs>' +
    '<radialGradient id="wbVig" cx="50%" cy="46%" r="76%">' +
    '<stop offset="72%" stop-color="#000000" stop-opacity="0"/>' +
    '<stop offset="100%" stop-color="#78350f" stop-opacity="0.05"/>' +
    '</radialGradient>' +
    '</defs>';

  stickmanEl.innerHTML =
    '<svg id="stickman-svg" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 1280" preserveAspectRatio="xMidYMid meet">' +
      paperDefs +
      '<rect width="720" height="1280" fill="' + P.bg + '"/>' +
      '<g>' + grid + '</g>' +
      '<rect width="720" height="1280" fill="url(#wbVig)"/>' +
      sparkles +
      '<g>' +
        '<line x1="56" y1="985" x2="664" y2="985" stroke="rgba(24,24,27,0.16)" stroke-width="3.5" stroke-dasharray="12 10" stroke-linecap="round"/>' +
        body +
      '</g>' +
      '<g transform="translate(0,' + stkOffsetY.toFixed(1) + ')">' +
        drawStickmanSvg(stickX, stickY, stickScale, pose, t, P) +
      '</g>' +
    '</svg>';
}

buildEditorialStage();

let time = 0;
let playing = false;
let last = 0;

function seek(t) {
  time = Math.max(0, Math.min(duration, Number(t) || 0));
  if (isStickman) {
    drawStickmanFrame(time);
    updateHud(time);
    return;
  }
  update(time);
  updateEditorialStage(time);
  updateHud(time);
  camera.updateMatrixWorld(true);
  renderer.render(scene, camera);
}

window.reconstruction = {
  pause() { playing = false; },
  play() { playing = true; last = performance.now(); },
  seek,
  getCameraState() {
    return { position: camera.position.toArray(), quaternion: camera.quaternion.toArray(), fov: camera.fov };
  },
  getMeta() {
    return { width, height, fps, frames, duration, time, playing };
  },
};

window.addEventListener('message', (event) => {
  const msg = event.data;
  if (!msg || typeof msg !== 'object') return;
  if (msg.type === 'seek') { playing = false; seek(msg.time); }
  else if (msg.type === 'play') { playing = true; last = performance.now(); }
  else if (msg.type === 'pause') { playing = false; }
});

let lastPosted = 0;
function tick(now) {
  if (playing) {
    const dt = (now - last) / 1000;
    const next = (time + Math.max(0, dt)) % Math.max(0.001, duration);
    seek(next);
    if (window.parent && window.parent !== window && now - lastPosted > 50) {
      lastPosted = now;
      window.parent.postMessage({ type: 'video3d:time', time }, '*');
    }
  }
  last = now;
  requestAnimationFrame(tick);
}

seek(0);
requestAnimationFrame(tick);
"""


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
        raise ValueError("LLM did not return a JSON object for the 3D script.")
    candidate = cleaned[start : end + 1]
    try:
        parsed = json.loads(candidate, strict=False)
    except json.JSONDecodeError:
        fixed = re.sub(r",\s*([}\]])", r"\1", candidate)
        parsed = json.loads(fixed, strict=False)
    if not isinstance(parsed, dict):
        raise ValueError("Storyboard JSON must be an object.")
    return parsed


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
        raw_items = item.get("items")
        scene_items: list[dict[str, Any]] = []
        if isinstance(raw_items, list):
            for entry in raw_items[:4]:
                if isinstance(entry, dict):
                    val = entry.get("value")
                    scene_items.append(
                        {
                            "label": str(entry.get("label") or "").strip()[:60],
                            "value": float(val) if isinstance(val, (int, float)) else 0.0,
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
                "stat": str(item.get("stat") or "").strip()[:24],
                "items": scene_items,
                "title": title,
                "start": float(raw_start) if isinstance(raw_start, (int, float)) else 0.0,
                "end": float(raw_end) if isinstance(raw_end, (int, float)) else dur,
                "camera": str(item.get("camera") or "Smooth slow orbit").strip()[:240],
                "visual": str(item.get("visual") or "Hero 3D composition").strip()[:480],
                "caption": caption,
                "voiceover": voiceover,
                "visualPrompt": visual_prompt,
                "motion": str(item.get("motion") or "Gentle eased floating").strip()[:240],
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
        return "Attached texture images: none (create rich procedural 3D geometry or stylized showcase cards)."
    lines = ["Attached texture images available inside createScene via `textures`:"]
    for i, p in enumerate(image_paths):
        try:
            with Image.open(p) as im:
                aspect = round(im.width / max(1, im.height), 3)
                dims = f"{im.width}x{im.height}, aspect={aspect}"
        except Exception:
            dims = "unknown size"
        lines.append(f"- textures.img_{i} ({p.name}, {dims})")
    return "\n".join(lines)


async def generate_script(
    *,
    idea: str,
    style: str,
    aspect: str,
    duration: float,
    image_paths: list[Path],
) -> list[dict[str, Any]]:
    del style
    preset = STYLE_PRESETS[DEFAULT_STYLE]
    gh_context = await _fetch_github_context(idea)
    is_deep = float(duration) >= 30.0
    depth_instruction = (
        "DEEP-DIVE EXPLAINER MODE (target 45-65s, 7 scenes):\n"
        "- Return EXACTLY 7 scenes in order: 1='hook', 2='example' (explain what it is using an everyday analogy), "
        "3='compare' (old way vs new way), 4='example' (step-by-step how the core loop/mechanism works), "
        "5='example' (concrete real-world walkthrough), 6='chart' (real benchmark/metric bars), 7='proof' (3 practical takeaways).\n"
        "- Each `voiceover` MUST be 22-34 clear, natural, conversational words so a beginner truly understands every step with zero rushing.\n"
        "- Use concrete names, mechanisms, and real numbers from the GitHub context when provided — NEVER give vague filler."
        if is_deep
        else "SHORT EXPLAINER MODE (target 15-25s, 5 scenes):\n"
        "- Return 5 scenes in order: hook -> example -> compare -> chart -> proof.\n"
        "- Keep each `voiceover` 10-15 crisp spoken words."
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
    return STICKMAN_BG_SCENE_JS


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

    (directory / "settings.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")
    (directory / "scenes.json").write_text(json.dumps(scenes, ensure_ascii=False, indent=2), encoding="utf-8")
    (case_dir / "index.html").write_text(HOST_HTML, encoding="utf-8")
    host_js = (
        HOST_JS_TEMPLATE.replace("__SETTINGS__", json.dumps(settings))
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
    sheet = Image.new("RGB", (tile_w * len(frames), tile_h + 26), (7, 17, 39))
    draw = ImageDraw.Draw(sheet)
    for i, (raw, t) in enumerate(zip(frames, times, strict=False)):
        with Image.open(io.BytesIO(raw)) as frame:
            thumb = ImageOps.contain(frame.convert("RGB"), (tile_w - 8, tile_h - 6))
        x = tile_w * i + (tile_w - thumb.width) // 2
        y = 22 + (tile_h - thumb.height) // 2
        sheet.paste(thumb, (x, y))
        draw.text((tile_w * i + 8, 5), f"{t:.2f}s", fill=(226, 232, 240))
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
    if not hud and captions and scenes:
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
    """Synchronously validate a Three.js + HUD scene in headless Chromium and optionally encode MP4 via FFmpeg."""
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
                    raise ValueError("The 3D scene must render to exactly one <canvas>.")

                use_jpeg = mode == "video"

                def capture(t: float) -> bytes:
                    page.evaluate("async (ts) => { await window.reconstruction.seek(ts); }", t)
                    if errors:
                        raise RuntimeError("; ".join(errors[:3]))
                    if use_jpeg:
                        return bytes(page.screenshot(type="jpeg", quality=85, timeout=15000))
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
                    ffmpeg_threads = max(1, min(16, int(raw_threads))) if raw_threads else max(1, min(4, os.cpu_count() or 2))
                except ValueError:
                    ffmpeg_threads = max(1, min(4, os.cpu_count() or 2))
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
                        "22",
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
                        raise RuntimeError("FFmpeg failed to encode the 3D video.")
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
    """Generate (or save overridden) Three.js scene code, write workspace, validate & auto-repair via LLM."""
    w, h = video_dimensions(aspect)
    clamped_fps = max(12, min(60, int(fps)))
    frames = max(clamped_fps, int(round(max(2.0, min(120.0, float(duration))) * clamped_fps)))
    settings: dict[str, Any] = {"width": w, "height": h, "fps": clamped_fps, "frames": frames, "hud": bool(hud), "style": DEFAULT_STYLE}
    ws = workspace_dir(project_id)

    code = code_override
    last_error: str | None = None
    attempts = 0
    while True:
        if code is None:
            code = await generate_scene_code(
                idea=idea,
                style=style,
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
            log.warning("3D scene validation failed for %s (attempt %d): %s", project_id, attempts + 1, last_error)
            if code_override is not None or attempts >= max_repairs:
                raise RuntimeError(f"3D scene validation failed: {last_error}") from err
            attempts += 1
            code = None
