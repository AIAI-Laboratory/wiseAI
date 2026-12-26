"""HTML/CSS/JS templates for the pure-code Light-Mode 3D Studio Motion video engine.

Separated from ``video3d.py`` so orchestration and rendering templates evolve independently (SRP).
Uses a deterministic, CPU-friendly 3D isometric/perspective Canvas engine with directional studio
lighting, Painter's-algorithm depth sorting, contact shadows, and an expressive animated stickman narrator.
"""

from __future__ import annotations

HOST_HTML = """<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <style>
    __FONTS__
    * { box-sizing: border-box; margin: 0; padding: 0; }
    html, body {
      width: 100%; height: 100%; overflow: hidden;
      background: #faf9f6; color: #0f172a;
      font-family: 'InterVar', 'Liberation Sans', 'DejaVu Sans', system-ui, -apple-system, sans-serif;
      -webkit-font-smoothing: antialiased;
    }
    .mono {
      font-family: 'Liberation Mono', 'DejaVu Sans Mono', ui-monospace, monospace;
      font-variant-numeric: tabular-nums;
    }

    /* Warm Light Mode Studio Backdrop + Subtle Grid */
    #bg {
      position: fixed; inset: 0; z-index: 1;
      background:
        radial-gradient(circle at var(--gx, 24%) var(--gy, 18%), rgba(99, 102, 241, 0.13), transparent 52%),
        radial-gradient(circle at var(--gx2, 78%) var(--gy2, 70%), rgba(16, 185, 129, 0.11), transparent 48%),
        radial-gradient(circle at var(--gx3, 62%) var(--gy3, 28%), rgba(251, 191, 36, 0.09), transparent 42%),
        #faf9f6;
    }
    #grid {
      position: fixed; inset: 0; z-index: 2; pointer-events: none;
      background-image:
        linear-gradient(rgba(15,23,42,0.038) 1px, transparent 1px),
        linear-gradient(90deg, rgba(15,23,42,0.038) 1px, transparent 1px);
      background-size: 44px 44px;
      mask-image: radial-gradient(ellipse 90% 84% at 50% 46%, #000 35%, transparent 100%);
      -webkit-mask-image: radial-gradient(ellipse 90% 84% at 50% 46%, #000 35%, transparent 100%);
    }
    #vignette {
      position: fixed; inset: 0; z-index: 3; pointer-events: none;
      background: radial-gradient(ellipse 94% 92% at 50% 48%, transparent 64%, rgba(15,23,42,0.04) 100%);
    }
    #sparkles-layer {
      position: fixed; inset: 0; z-index: 4; pointer-events: none; overflow: hidden;
    }
    .spark {
      position: absolute; font-weight: 900; pointer-events: none; user-select: none;
      opacity: 0.36;
    }

    /* Clean 3-Zone Studio Stage (no top timeline, no bottom subtitles) */
    #stage {
      position: fixed; z-index: 10;
      inset: 44px 44px 214px 44px;
      display: flex; flex-direction: column; justify-content: center; gap: 18px;
      transform-origin: center center;
    }
    body.square #stage {
      inset: 34px 44px 174px 44px;
      gap: 14px;
    }
    body.landscape #stage {
      inset: 36px 46px 36px 48px;
      display: grid;
      grid-template-columns: minmax(0, 1fr) minmax(0, 1.08fr);
      grid-template-rows: auto auto;
      grid-template-areas:
        "header viewport"
        "footer viewport";
      align-content: center;
      align-items: center;
      column-gap: 34px;
      row-gap: 18px;
    }

    #stage-header {
      position: relative;
      display: flex; flex-direction: column; align-items: flex-start;
      z-index: 12;
      flex-shrink: 0;
    }
    body.landscape #stage-header { grid-area: header; align-self: end; }

    /* Dedicated High-DPI 3D Studio Viewport (ZERO text overlapping 3D art) */
    #viewport-3d {
      position: relative;
      width: 100%;
      height: 430px;
      flex-shrink: 0;
      border-radius: 30px;
      background:
        radial-gradient(ellipse 76% 62% at 50% 42%, #ffffff 0%, #f4f6fb 68%, #ebeef6 100%);
      border: 1.5px solid rgba(15, 23, 42, 0.08);
      box-shadow:
        inset 0 1px 0 rgba(255, 255, 255, 0.92),
        0 20px 44px rgba(15, 23, 42, 0.07),
        0 3px 8px rgba(15, 23, 42, 0.04);
      overflow: hidden;
    }
    body.square #viewport-3d { height: 350px; border-radius: 26px; }
    body.landscape #viewport-3d {
      grid-area: viewport;
      height: 446px;
      align-self: start;
      margin-top: 8px;
    }

    canvas#stage-canvas {
      display: block;
      width: 100%;
      height: 100%;
    }

    #svg-stage {
      position: absolute;
      inset: 0;
      display: none;
      align-items: center;
      justify-content: center;
      padding: 8px 10px;
      z-index: 3;
    }
    #svg-stage svg {
      width: 100%;
      height: 100%;
      max-width: 100%;
      max-height: 100%;
      display: block;
      overflow: visible;
    }

    #stage-footer {
      position: relative;
      z-index: 12;
      flex-shrink: 0;
    }
    body.landscape #stage-footer { grid-area: footer; align-self: start; }

    /* Dedicated Animated Stickman Narrator Dock */
    #stickman-dock {
      position: fixed; z-index: 15; pointer-events: none;
      left: 50%; bottom: 12px; width: 210px; height: 196px;
      transform: translateX(-50%);
      display: flex; align-items: flex-end; justify-content: center;
    }
    body.square #stickman-dock {
      bottom: 6px; width: 172px; height: 162px;
    }
    body.landscape #stickman-dock {
      left: auto; right: 26px; bottom: 14px; width: 168px; height: 166px;
      transform: none;
    }
    #stickman-dock svg { width: 100%; height: 100%; overflow: visible; }

    /* Scroll-stopping Hook Shockwave Burst & Mega Stat */
    .hook-burst {
      position: absolute; left: 50%; top: 50%; width: 460px; height: 460px;
      border-radius: 999px; pointer-events: none; z-index: 0;
      border: 3px solid rgba(79, 70, 229, 0.30);
      background: radial-gradient(circle, rgba(250, 204, 21, 0.22) 0%, rgba(99, 102, 241, 0.14) 40%, transparent 70%);
      transform: translate(-50%, -50%) scale(0.75);
    }
    .eyebrow-row {
      display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
      margin-bottom: 10px;
    }
    .eyebrow {
      display: inline-flex; align-items: center; gap: 7px; width: fit-content;
      padding: 6px 14px; border-radius: 999px;
      background: #eef2ff; border: 1.5px solid #c7d2fe;
      color: #4338ca; font-size: 13px; font-weight: 800;
      letter-spacing: 0.055em; text-transform: uppercase;
      box-shadow: 0 3px 10px rgba(79,70,229,0.08);
    }
    .eyebrow.emerald { background: #ecfdf5; border-color: #a7f3d0; color: #047857; }
    .eyebrow.amber { background: #fef9c3; border-color: #fde047; color: #a16207; }

    .hook-mega-stat {
      display: inline-flex; align-items: center; width: fit-content;
      padding: 5px 14px; border-radius: 12px;
      background: linear-gradient(135deg, #4f46e5, #059669);
      border: 2px solid #0f172a;
      color: #ffffff;
      font-size: 22px; font-weight: 900; letter-spacing: -0.03em; line-height: 1.1;
      box-shadow: 4px 4px 0 rgba(15, 23, 42, 0.14);
    }

    .hero-title {
      font-size: 46px; font-weight: 900; line-height: 1.06;
      letter-spacing: -0.04em; color: #0f172a;
      text-wrap: balance;
    }
    body.square .hero-title { font-size: 42px; }
    body.landscape .hero-title { font-size: 44px; }

    .section-title {
      font-size: 40px; font-weight: 870; line-height: 1.08;
      letter-spacing: -0.035em; color: #0f172a;
      text-wrap: balance;
    }
    body.square .section-title { font-size: 36px; }
    body.landscape .section-title { font-size: 36px; }

    .hl {
      background: linear-gradient(120deg, #4f46e5, #0284c7 52%, #059669);
      -webkit-background-clip: text; background-clip: text; color: transparent;
    }
    .highlight-bar { position: relative; display: inline-block; }
    .highlight-sweep {
      position: absolute; left: -6px; right: -6px; bottom: 2px; height: 14px;
      background: rgba(250, 204, 21, 0.54); border-radius: 6px; z-index: -1;
      transform-origin: left center;
    }

    .section-sub {
      font-size: 18px; font-weight: 550; color: #475569;
      line-height: 1.4; margin-top: 8px; max-width: 96%;
      text-wrap: balance;
    }
    body.square .section-sub { font-size: 16.5px; }
    body.landscape .section-sub { font-size: 17px; }

    /* Compact High-Contrast Footer Cards */
    .glass-card {
      background: #ffffff;
      border: 1.5px solid #e2e8f0;
      border-radius: 22px;
      padding: 16px 20px;
      box-shadow: 0 12px 30px rgba(15, 23, 42, 0.06), 0 2px 5px rgba(15, 23, 42, 0.03);
    }

    .repo-card { display: flex; flex-direction: column; gap: 10px; border-color: #c7d2fe; }
    .repo-head { display: flex; align-items: center; gap: 12px; }
    .repo-avatar {
      width: 44px; height: 44px; border-radius: 13px; flex-shrink: 0;
      background: linear-gradient(135deg, #4f46e5, #0284c7);
      display: grid; place-items: center; font-size: 18px; font-weight: 900; color: #fff;
      box-shadow: 0 8px 18px rgba(79,70,229,0.24);
    }
    .repo-path { font-size: 18px; font-weight: 800; color: #0f172a; word-break: break-word; }
    .repo-org { font-size: 13px; color: #64748b; font-weight: 600; }
    .repo-desc { font-size: 15.5px; line-height: 1.38; color: #334155; font-weight: 500; }
    .stat-row { display: flex; gap: 8px; flex-wrap: wrap; }
    .stat-chip {
      display: inline-flex; align-items: center; gap: 7px;
      padding: 7px 13px; border-radius: 11px;
      background: #ffffff; border: 1.5px solid #e2e8f0;
      font-size: 14px; font-weight: 700; color: #1e293b;
      box-shadow: 0 4px 12px rgba(15,23,42,0.04);
    }
    .stat-chip .dot { width: 8px; height: 8px; border-radius: 999px; background: #4f46e5; }
    .stat-chip .dot.py { background: #0284c7; }
    .stat-chip .dot.em { background: #10b981; }

    /* Architecture 2x2 Legend Strip */
    .legend-grid {
      display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px;
    }
    .legend-item {
      display: flex; align-items: center; gap: 10px;
      padding: 11px 13px; border-radius: 16px;
      background: #ffffff; border: 1.5px solid #e2e8f0;
      box-shadow: 0 6px 16px rgba(15,23,42,0.04);
    }
    .legend-item.lit {
      background: #ecfdf5; border-color: #10b981;
      box-shadow: 0 8px 20px rgba(16,185,129,0.14);
    }
    .legend-idx {
      width: 28px; height: 28px; border-radius: 9px; flex-shrink: 0;
      display: grid; place-items: center; font-size: 13px; font-weight: 900;
      background: #eef2ff; color: #4338ca;
    }
    .legend-item.lit .legend-idx { background: #059669; color: #fff; }
    .legend-copy { min-width: 0; }
    .legend-copy b { display: block; font-size: 15px; font-weight: 800; color: #0f172a; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .legend-copy span { display: block; font-size: 12.5px; color: #475569; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

    /* Steps Compact Strip */
    .steps-strip { display: flex; flex-direction: column; gap: 8px; }
    .step-pill {
      display: grid; grid-template-columns: 34px minmax(0, 1fr); align-items: center; gap: 12px;
      padding: 10px 14px; border-radius: 15px;
      background: #ffffff; border: 1.5px solid #e2e8f0;
    }
    .step-pill.active {
      border-color: var(--c, #4f46e5);
      box-shadow: 4px 4px 0 rgba(15,23,42,0.06), 0 8px 20px var(--glow, rgba(79,70,229,0.14));
    }
    .step-num {
      width: 34px; height: 34px; border-radius: 10px;
      display: grid; place-items: center; font-size: 14px; font-weight: 900;
      color: #fff; background: var(--c, #4f46e5);
    }
    .step-copy { min-width: 0; }
    .step-copy b { display: block; font-size: 15.5px; font-weight: 800; color: #0f172a; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .step-copy span { display: block; font-size: 13px; color: #475569; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

    .loop-badge {
      margin-top: 10px; padding: 10px 14px; border-radius: 13px;
      background: #ecfdf5; border: 1.5px solid #6ee7b7;
      color: #047857; font-size: 14.5px; font-weight: 800; text-align: center;
    }

    /* Compare Compact Split */
    .split { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
    .cmp-card {
      padding: 14px 16px; border-radius: 18px;
      border: 1.5px solid #e2e8f0;
      display: flex; flex-direction: column; gap: 7px;
    }
    .cmp-card.bad { background: #fff1f2; border-color: #fda4af; }
    .cmp-card.good { background: #ecfdf5; border-color: #6ee7b7; box-shadow: 0 10px 24px rgba(16,185,129,0.12); }
    .cmp-tag {
      display: inline-flex; align-items: center; width: fit-content;
      font-size: 11.5px; font-weight: 800; letter-spacing: 0.05em; text-transform: uppercase;
      padding: 4px 10px; border-radius: 999px;
    }
    .cmp-card.bad .cmp-tag { background: #ffe4e6; color: #be123c; }
    .cmp-card.good .cmp-tag { background: #d1fae5; color: #047857; }
    .cmp-title { font-size: 17px; font-weight: 850; color: #0f172a; line-height: 1.2; }
    .cmp-item { font-size: 13.5px; color: #334155; display: flex; align-items: flex-start; gap: 7px; font-weight: 600; line-height: 1.3; }
    .cmp-item b { font-weight: 900; width: 14px; text-align: center; flex-shrink: 0; }
    .cmp-card.bad .cmp-item b { color: #e11d48; }
    .cmp-card.good .cmp-item b { color: #059669; }

    /* Chart CTA Strip */
    .cta-strip {
      padding: 14px 18px; border-radius: 16px;
      background: linear-gradient(120deg, rgba(79,70,229,0.09), rgba(16,185,129,0.12));
      border: 1.5px solid #c7d2fe;
      display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap;
    }
    .cta-strip b { font-size: 16.5px; font-weight: 800; color: #0f172a; }
    .cta-strip span { font-size: 14px; font-weight: 800; color: #4338ca; }

    /* Example / Spotlight Rows */
    .spot-list { display: flex; flex-direction: column; gap: 8px; }
    .spot-item {
      display: flex; align-items: flex-start; gap: 10px;
      font-size: 14.5px; color: #334155; line-height: 1.34; font-weight: 550;
    }
    .spot-item b { color: #059669; font-weight: 900; flex-shrink: 0; }
    .spot-item strong { color: #0f172a; font-weight: 800; }
  </style>
</head>
<body>
  <div id="bg"></div>
  <div id="grid"></div>
  <div id="vignette"></div>
  <div id="sparkles-layer"></div>

  <div id="stage">
    <div id="stage-header"></div>
    <div id="viewport-3d">
      <div id="hook-burst-slot"></div>
      <div id="svg-stage"></div>
      <canvas id="stage-canvas"></canvas>
    </div>
    <div id="stage-footer"></div>
  </div>
  <div id="stickman-dock"></div>

  <script type="module" src="./host.js"></script>
</body>
</html>
"""

HOST_JS_TEMPLATE = """const settings = __SETTINGS__;
const scenes = __SCENES__;
const assetManifest = __ASSETS__;
const { width, height, fps, frames } = settings;
const duration = frames / fps;

if (width > height) document.body.classList.add('landscape');
else if (Math.abs(width - height) < 80) document.body.classList.add('square');
else document.body.classList.add('portrait');

const bgEl = document.getElementById('bg');
const stageEl = document.getElementById('stage');
const headerEl = document.getElementById('stage-header');
const viewportEl = document.getElementById('viewport-3d');
const hookBurstSlotEl = document.getElementById('hook-burst-slot');
const footerEl = document.getElementById('stage-footer');
const sparklesEl = document.getElementById('sparkles-layer');
const stickmanDockEl = document.getElementById('stickman-dock');
const svgStageEl = document.getElementById('svg-stage');
const canvas = document.getElementById('stage-canvas');
const ctx = canvas.getContext('2d');

const sceneCount = Math.max(1, Array.isArray(scenes) ? scenes.length : 1);

const clamp = (x) => Math.max(0, Math.min(1, x));
const lerp = (a, b, t) => a + (b - a) * clamp(t);
const seg = (t, s, d) => clamp((t - s) / Math.max(0.05, d));
const easeOut = (x) => 1 - Math.pow(1 - clamp(x), 3);
const easeOutQuint = (x) => 1 - Math.pow(1 - clamp(x), 5);
const easeInOut = (x) => {
  const t = clamp(x);
  return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
};
const easeSpring = (x) => {
  const t = clamp(x);
  if (t === 0 || t === 1) return t;
  return 1 - Math.pow(2, -8.5 * t) * Math.cos(t * Math.PI * 2.2);
};
const easeBack = (x) => {
  const c = 1.70158;
  const t = clamp(x);
  return 1 + (c + 1) * Math.pow(t - 1, 3) + c * Math.pow(t - 1, 2);
};
function smoothActive(lt, idx, count, stepDur, allAfter) {
  const ramp = 0.36;
  if (allAfter !== undefined && lt > allAfter - ramp) {
    const allIn = easeInOut(seg(lt, allAfter - ramp, ramp * 1.4));
    if (allIn >= 0.999) return 1;
    const cycle = Math.max(0.01, count * stepDur);
    const phase = (lt % cycle) / stepDur;
    const dist = Math.min(Math.abs(phase - (idx + 0.5)), count - Math.abs(phase - (idx + 0.5)));
    const localW = easeInOut(clamp(1 - Math.max(0, dist - 0.35) / 0.45));
    return Math.max(localW, allIn);
  }
  const start = idx * stepDur;
  const end = start + stepDur;
  const fadeIn = easeOutQuint(seg(lt, start - ramp * 0.5, ramp));
  const fadeOut = idx === count - 1 ? 1 : 1 - easeInOut(seg(lt, end - ramp * 0.45, ramp));
  return clamp(fadeIn * fadeOut);
}
const esc = (s) => String(s || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

// Keep canvas crisp while avoiding excessive backing-store RAM on high-DPI renders.
let cvW = 632;
let cvH = 430;
let canvasSized = false;
function syncCanvasSize() {
  const rect = viewportEl.getBoundingClientRect();
  const w = Math.max(240, Math.round(rect.width || 632));
  const h = Math.max(200, Math.round(rect.height || 430));
  const dpr = Math.min(1.5, Math.max(1, window.devicePixelRatio || 1.5));
  const targetW = Math.round(w * dpr);
  const targetH = Math.round(h * dpr);
  if (canvas.width !== targetW || canvas.height !== targetH) {
    canvas.width = targetW;
    canvas.height = targetH;
  }
  cvW = w;
  cvH = h;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  canvasSized = true;
}

// =========================================================================
// True 3D Isometric/Perspective Engine (Math3D, Lighting3D, Primitives3D)
// =========================================================================
const KEY_LIGHT = normalize3([0.52, 0.86, 0.62]);
const FILL_LIGHT = normalize3([-0.62, 0.28, 0.45]);

function normalize3(v) {
  const len = Math.hypot(v[0], v[1], v[2]) || 1;
  return [v[0] / len, v[1] / len, v[2] / len];
}
function sub3(a, b) { return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]; }
function cross3(a, b) {
  return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
}
function dot3(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }

function rotY3(p, a) {
  const c = Math.cos(a), s = Math.sin(a);
  return [p[0] * c + p[2] * s, p[1], -p[0] * s + p[2] * c];
}
function rotX3(p, a) {
  const c = Math.cos(a), s = Math.sin(a);
  return [p[0], p[1] * c - p[2] * s, p[1] * s + p[2] * c];
}
function rotZ3(p, a) {
  const c = Math.cos(a), s = Math.sin(a);
  return [p[0] * c - p[1] * s, p[0] * s + p[1] * c, p[2]];
}

function hexToRgb(hex) {
  const h = String(hex || '#4f46e5').replace('#', '');
  const full = h.length === 3 ? h[0] + h[0] + h[1] + h[1] + h[2] + h[2] : h;
  const n = parseInt(full, 16) || 0;
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}
function lerpHex(hexA, hexB, t) {
  const a = hexToRgb(hexA), b = hexToRgb(hexB);
  const k = clamp(t);
  const rr = Math.round(a[0] + (b[0] - a[0]) * k);
  const gg = Math.round(a[1] + (b[1] - a[1]) * k);
  const bb = Math.round(a[2] + (b[2] - a[2]) * k);
  return '#' + [rr, gg, bb].map((v) => v.toString(16).padStart(2, '0')).join('');
}
function shadeColor(hex, factor, alpha) {
  const [r, g, b] = hexToRgb(hex);
  const f = Math.max(0.28, Math.min(1.42, factor));
  const rr = Math.round(f > 1 ? r + (255 - r) * (f - 1) * 0.72 : r * f);
  const gg = Math.round(f > 1 ? g + (255 - g) * (f - 1) * 0.72 : g * f);
  const bb = Math.round(f > 1 ? b + (255 - b) * (f - 1) * 0.72 : b * f);
  return alpha !== undefined ? 'rgba(' + rr + ',' + gg + ',' + bb + ',' + alpha.toFixed(3) + ')' : 'rgb(' + rr + ',' + gg + ',' + bb + ')';
}

function makeCamera(cx, cy, scale, yaw, pitch, fov) {
  return { cx, cy, scale, yaw: yaw || 0, pitch: pitch || 0.48, fov: fov || 9.5 };
}
function toCam(p, cam) {
  const r1 = rotY3(p, cam.yaw);
  return rotX3(r1, cam.pitch);
}
function project(p, cam) {
  const cp = toCam(p, cam);
  // Right-handed camera at +Z looking toward -Z: larger cp[2] is CLOSER to viewer.
  const persp = cam.fov / Math.max(2.0, cam.fov - cp[2]);
  return { x: cam.cx + cp[0] * cam.scale * persp, y: cam.cy - cp[1] * cam.scale * persp, z: cp[2], s: persp };
}

function lightIntensity(normal, emissive) {
  const k = Math.max(0, dot3(normal, KEY_LIGHT));
  const f = Math.max(0, dot3(normal, FILL_LIGHT));
  const rim = Math.max(0, normal[1]) * 0.16;
  return 0.62 + k * 0.48 + f * 0.16 + rim + (emissive || 0);
}

function createDrawQueue(cam) {
  const items = [];
  function pushPoly(pts3, hex, opts) {
    const o = opts || {};
    const cp = pts3.map((p) => toCam(p, cam));
    const n = normalize3(cross3(sub3(cp[1], cp[0]), sub3(cp[2], cp[0])));
    if (!o.doubleSided && n[2] <= 0.02) return;
    const depth = cp.reduce((acc, v) => acc + v[2], 0) / cp.length + (o.zBias || 0);
    const screen = pts3.map((p) => project(p, cam));
    let minX = screen[0].x, maxX = screen[0].x, minY = screen[0].y, maxY = screen[0].y;
    for (let i = 1; i < screen.length; i++) {
      if (screen[i].x < minX) minX = screen[i].x;
      if (screen[i].x > maxX) maxX = screen[i].x;
      if (screen[i].y < minY) minY = screen[i].y;
      if (screen[i].y > maxY) maxY = screen[i].y;
    }
    const faceN = n[2] < 0 ? [-n[0], -n[1], -n[2]] : n;
    const intensity = lightIntensity(faceN, o.emissive);
    items.push({
      z: depth,
      draw(c) {
        c.beginPath();
        c.moveTo(screen[0].x, screen[0].y);
        for (let i = 1; i < screen.length; i++) c.lineTo(screen[i].x, screen[i].y);
        c.closePath();
        if (o.flat) {
          c.fillStyle = hex;
        } else {
          // Softbox directional linear gradient for smooth clay/glass studio shading.
          const g = c.createLinearGradient(minX, minY, maxX, maxY);
          g.addColorStop(0, shadeColor(hex, intensity * 1.12, o.alpha));
          g.addColorStop(1, shadeColor(hex, intensity * 0.86, o.alpha));
          c.fillStyle = g;
        }
        c.fill();
        if (o.stroke !== false) {
          const isGlass = o.alpha !== undefined && o.alpha < 0.85;
          c.strokeStyle = o.stroke || (isGlass ? 'rgba(255,255,255,0.75)' : (o.isTop ? 'rgba(255,255,255,0.48)' : 'rgba(15,23,42,0.055)'));
          c.lineWidth = o.lineWidth || (o.isTop || isGlass ? 1.25 : 0.85);
          c.lineJoin = 'round';
          c.stroke();
        }
      },
    });
  }

  function pushCustom(z, fn) {
    items.push({ z, draw: fn });
  }

  function flush(c) {
    // Painter's algorithm (right-handed +Z toward viewer): draw farthest (smallest z) first.
    items.sort((a, b) => a.z - b.z);
    for (let i = 0; i < items.length; i++) items[i].draw(c);
  }
  return { pushPoly, pushCustom, flush };
}

function drawStudioFloor(c, cam, radius, yLevel) {
  const y = yLevel === undefined ? -1.45 : yLevel;
  const gCenter = project([0, y, 0], cam);
  const rx = radius * cam.scale * 1.12;
  const ry = rx * Math.max(0.24, Math.sin(cam.pitch) * 0.72);

  // Soft studio platform ambient shadow
  const grad = c.createRadialGradient(gCenter.x, gCenter.y + 8, rx * 0.08, gCenter.x, gCenter.y + 8, rx * 1.15);
  grad.addColorStop(0, 'rgba(79,70,229,0.08)');
  grad.addColorStop(0.55, 'rgba(15,23,42,0.045)');
  grad.addColorStop(1, 'rgba(15,23,42,0)');
  c.save();
  c.fillStyle = grad;
  c.beginPath();
  c.ellipse(gCenter.x, gCenter.y + 8, rx * 1.15, ry * 1.15, 0, 0, Math.PI * 2);
  c.fill();
  c.restore();

  // Isometric grid lines on floor plane
  c.save();
  c.strokeStyle = 'rgba(15,23,42,0.055)';
  c.lineWidth = 1;
  const half = radius * 0.88;
  const steps = 6;
  for (let i = -steps / 2; i <= steps / 2; i++) {
    const v = (i / (steps / 2)) * half;
    const a1 = project([v, y, -half], cam), b1 = project([v, y, half], cam);
    const a2 = project([-half, y, v], cam), b2 = project([half, y, v], cam);
    c.beginPath(); c.moveTo(a1.x, a1.y); c.lineTo(b1.x, b1.y); c.stroke();
    c.beginPath(); c.moveTo(a2.x, a2.y); c.lineTo(b2.x, b2.y); c.stroke();
  }
  c.restore();
}

function drawContactShadow(c, cam, x, yFloor, z, rx3, rz3, alpha) {
  const p = project([x, yFloor, z], cam);
  const rx = rx3 * cam.scale * p.s;
  const ry = rz3 * cam.scale * p.s * Math.max(0.26, Math.sin(cam.pitch) * 0.78);
  const g = c.createRadialGradient(p.x, p.y, rx * 0.08, p.x, p.y, rx);
  const a = alpha === undefined ? 0.16 : alpha;
  g.addColorStop(0, 'rgba(15,23,42,' + a.toFixed(3) + ')');
  g.addColorStop(1, 'rgba(15,23,42,0)');
  c.save();
  c.fillStyle = g;
  c.beginPath();
  c.ellipse(p.x, p.y, rx, ry, 0, 0, Math.PI * 2);
  c.fill();
  c.restore();
}

function drawFloorRing(c, cam, x, y, z, radius, color, alpha, lineWidth) {
  const segs = 40;
  c.save();
  c.beginPath();
  for (let i = 0; i <= segs; i++) {
    const ang = (i / segs) * Math.PI * 2;
    const p = project([x + Math.cos(ang) * radius, y, z + Math.sin(ang) * radius], cam);
    if (i === 0) c.moveTo(p.x, p.y);
    else c.lineTo(p.x, p.y);
  }
  c.strokeStyle = color;
  c.globalAlpha = clamp(alpha);
  c.lineWidth = lineWidth || 2.4;
  c.stroke();
  c.restore();
}

function drawIsoBox(q, center, size, hex, opts) {
  const o = opts || {};
  const [cx, cy, cz] = center;
  const hx = size[0] / 2, hy = size[1] / 2, hz = size[2] / 2;
  const raw = [
    [-hx, -hy, -hz], [hx, -hy, -hz], [hx, hy, -hz], [-hx, hy, -hz],
    [-hx, -hy,  hz], [hx, -hy,  hz], [hx, hy,  hz], [-hx, hy,  hz],
  ];
  const verts = raw.map((v) => {
    let p = v;
    if (o.rotZ) p = rotZ3(p, o.rotZ);
    if (o.rotX) p = rotX3(p, o.rotX);
    if (o.rotY) p = rotY3(p, o.rotY);
    return [p[0] + cx, p[1] + cy, p[2] + cz];
  });
  const faces = [
    [4, 5, 6, 7], // front (+z)
    [1, 0, 3, 2], // back (-z)
    [5, 1, 2, 6], // right (+x)
    [0, 4, 7, 3], // left (-x)
    [7, 6, 2, 3], // top (+y)
    [0, 1, 5, 4], // bottom (-y)
  ];
  for (let i = 0; i < faces.length; i++) {
    const f = faces[i];
    const isTop = i === 4;
    q.pushPoly([verts[f[0]], verts[f[1]], verts[f[2]], verts[f[3]]], isTop && o.topHex ? o.topHex : hex, {
      alpha: o.alpha,
      isTop,
      emissive: isTop ? (o.emissive || 0) + 0.08 : o.emissive,
      stroke: o.stroke,
      lineWidth: o.lineWidth,
      doubleSided: o.alpha !== undefined && o.alpha < 0.85,
      zBias: o.zBias || 0,
    });
  }
}

function drawIsoGlassPlate(q, center, w, d, t, hex, alpha, rotY) {
  drawIsoBox(q, center, [w, t, d], hex, {
    alpha: alpha === undefined ? 0.56 : alpha,
    emissive: 0.14,
    rotY: rotY || 0,
    stroke: 'rgba(255,255,255,0.75)',
    lineWidth: 1.35,
  });
}

function drawIsoCylinder(q, baseCenter, radius, height, segs, hex, opts) {
  const o = opts || {};
  const [cx, cy, cz] = baseCenter;
  const bot = [], top = [];
  for (let i = 0; i < segs; i++) {
    const a = (i / segs) * Math.PI * 2 + (o.rotY || 0);
    const dx = Math.cos(a) * radius;
    const dz = Math.sin(a) * radius;
    bot.push([cx + dx, cy, cz + dz]);
    top.push([cx + dx, cy + height, cz + dz]);
  }
  for (let i = 0; i < segs; i++) {
    const j = (i + 1) % segs;
    // Right-handed outward winding: reverse angular step so cross product points radially outward.
    q.pushPoly([bot[j], bot[i], top[i], top[j]], hex, {
      alpha: o.alpha, emissive: o.emissive, stroke: o.stroke === undefined ? false : o.stroke,
    });
  }
  q.pushPoly([...top].reverse(), o.topHex || hex, {
    alpha: o.alpha, emissive: (o.emissive || 0) + 0.1, stroke: o.stroke || 'rgba(255,255,255,0.35)',
  });
}

function drawIsoSphere(q, cam, center, radius, hex, opts) {
  const o = opts || {};
  const p = project(center, cam);
  const r = Math.max(2, radius * cam.scale * p.s);
  q.pushCustom(p.z, (c) => {
    const g = c.createRadialGradient(p.x - r * 0.34, p.y - r * 0.36, r * 0.08, p.x, p.y, r);
    g.addColorStop(0, shadeColor(hex, 1.38));
    g.addColorStop(0.55, hex);
    g.addColorStop(1, shadeColor(hex, 0.56));
    c.save();
    if (o.glow) {
      c.shadowColor = hex;
      c.shadowBlur = o.glow;
    }
    c.fillStyle = g;
    c.beginPath();
    c.arc(p.x, p.y, r, 0, Math.PI * 2);
    c.fill();
    c.strokeStyle = 'rgba(255,255,255,0.45)';
    c.lineWidth = 1.2;
    c.stroke();
    c.restore();
  });
}

function drawIsoBeam(q, cam, p0, p1, color, progress, width, active) {
  const s0 = project(p0, cam);
  const s1 = project(p1, cam);
  const midZ = (s0.z + s1.z) * 0.5 + 0.2;
  q.pushCustom(midZ, (c) => {
    const drawP = clamp(progress === undefined ? 1 : progress);
    const ex = s0.x + (s1.x - s0.x) * drawP;
    const ey = s0.y + (s1.y - s0.y) * drawP;
    c.save();
    c.lineCap = 'round';
    if (active) {
      c.strokeStyle = shadeColor(color, 1.2, 0.28);
      c.lineWidth = (width || 3.5) + 7;
      c.beginPath(); c.moveTo(s0.x, s0.y); c.lineTo(ex, ey); c.stroke();
    }
    c.strokeStyle = active ? color : 'rgba(100,116,139,0.34)';
    c.lineWidth = width || 3.2;
    c.beginPath(); c.moveTo(s0.x, s0.y); c.lineTo(ex, ey); c.stroke();
    c.restore();
  });
}

function drawPill(c, x, y, text, opts) {
  const o = opts || {};
  c.save();
  c.font = (o.weight || '800') + ' ' + (o.size || 13) + 'px "InterVar", "Liberation Sans", sans-serif';
  const tw = c.measureText(text).width;
  const px = o.padX || 11, py = o.padY || 6;
  const w = tw + px * 2, h = (o.size || 13) + py * 2 - 1;
  const r = h / 2;
  if (o.shadow !== false) {
    c.shadowColor = 'rgba(15,23,42,0.12)';
    c.shadowBlur = 12;
    c.shadowOffsetY = 4;
  }
  c.fillStyle = o.bg || '#ffffff';
  c.beginPath();
  c.roundRect(x - w / 2, y - h / 2, w, h, r);
  c.fill();
  c.shadowColor = 'transparent';
  c.strokeStyle = o.border || '#cbd5e1';
  c.lineWidth = o.borderWidth || 1.5;
  c.stroke();
  c.fillStyle = o.color || '#0f172a';
  c.textAlign = 'center';
  c.textBaseline = 'middle';
  c.fillText(text, x, y + 0.5);
  c.restore();
}

function drawFloatingLabel(c, cam, anchor3, liftY, text, opts) {
  const p0 = project(anchor3, cam);
  const p1 = { x: p0.x, y: p0.y - (liftY || 32) };
  c.save();
  c.strokeStyle = (opts && opts.lineColor) || 'rgba(15,23,42,0.22)';
  c.lineWidth = 1.5;
  c.beginPath();
  c.moveTo(p0.x, p0.y - 4);
  c.lineTo(p1.x, p1.y + 8);
  c.stroke();
  c.restore();
  drawPill(c, p1.x, p1.y, text, opts);
}

// =========================================================================
// 6 Bespoke 3D Procedural Scenes (Scenes3D)
// =========================================================================
function render3DHook(sc, t, lt, c, W, H) {
  const s = Math.min(W, H) * 0.21;
  const enter = easeOutQuint(seg(lt + 0.16, 0.0, 0.56));
  const yaw = 0.62 + t * 0.55;
  const cam = makeCamera(W / 2, H * 0.54, s * (0.88 + 0.12 * enter), yaw, 0.46, 10.5);
  drawStudioFloor(c, cam, 3.0, -1.55);

  // Expanding floor shockwave ring on opening hook
  const ringP = (lt % 2.4) / 2.4;
  drawFloorRing(c, cam, 0, -1.53, 0, 1.0 + ringP * 1.9, '#4f46e5', (1 - ringP) * 0.42, 2.8);
  drawFloorRing(c, cam, 0, -1.53, 0, 1.45, '#10b981', 0.22, 1.8);

  const bob = Math.sin(t * 2.6) * 0.14;
  drawContactShadow(c, cam, 0, -1.52, 0, 1.45 - bob * 0.4, 1.45 - bob * 0.4, 0.18);

  const q = createDrawQueue(cam);
  // 3 stacked floating translucent glass layers beneath the monolith
  const spread = 0.34 + Math.sin(t * 1.9) * 0.06;
  drawIsoGlassPlate(q, [0, -0.78 + bob * 0.4, 0], 2.15, 2.15, 0.12, '#6366f1', 0.34, t * 0.15);
  drawIsoGlassPlate(q, [0, -0.78 + spread + bob * 0.6, 0], 1.72, 1.72, 0.10, '#0284c7', 0.36, -t * 0.22);

  // Central beveled hero monolith / crystal core
  drawIsoBox(q, [0, 0.18 + bob, 0], [1.05, 1.38, 1.05], '#4f46e5', { topHex: '#818cf8', emissive: 0.12 });
  drawIsoBox(q, [0, 0.18 + bob, 0], [1.22, 0.22, 1.22], '#059669', { topHex: '#34d399', emissive: 0.16 });
  drawIsoBox(q, [0, 1.02 + bob, 0], [0.46, 0.46, 0.46], '#facc15', { topHex: '#fef08a', rotY: -t * 1.1, rotX: 0.55, emissive: 0.24 });

  // 6 orbiting 3D micro-cubes
  const cubeCols = ['#4f46e5', '#0284c7', '#10b981', '#f59e0b', '#f43f5e', '#8b5cf6'];
  for (let i = 0; i < 6; i++) {
    const a = (i / 6) * Math.PI * 2 + t * 0.85;
    const rad = 1.95 + Math.sin(t * 2.1 + i) * 0.16;
    const py = 0.08 + Math.sin(t * 2.8 + i * 1.2) * 0.42;
    const px = Math.cos(a) * rad, pz = Math.sin(a) * rad;
    drawIsoBox(q, [px, py, pz], [0.30, 0.30, 0.30], cubeCols[i], { rotY: t * 1.3 + i, rotX: t * 0.8, emissive: 0.14 });
  }
  q.flush(c);

  const stat = String(sc.stat || '').trim();
  if (stat && !stat.includes('/') && stat.length <= 12) {
    drawFloatingLabel(c, cam, [0, 1.48 + bob, 0], 18, stat, {
      bg: '#0f172a', border: '#4f46e5', color: '#ffffff', size: 15, padX: 14, padY: 6,
    });
  }
}

function render3DArchitecture(sc, t, lt, c, W, H) {
  const s = Math.min(W, H) * 0.185;
  const yaw = 0.72 + Math.sin(t * 0.45) * 0.18;
  const cam = makeCamera(W / 2, H * 0.55, s, yaw, 0.52, 12.0);
  drawStudioFloor(c, cam, 3.6, -1.25);

  const items = Array.isArray(sc.items) && sc.items.length ? sc.items.slice(0, 4) : [
    { label: 'Input' }, { label: 'Memory' }, { label: 'Tools' }, { label: 'Eval' },
  ];
  const slots = [
    [-2.05, -0.55, -1.55],
    [ 2.05, -0.55, -1.55],
    [-2.05, -0.55,  1.55],
    [ 2.05, -0.55,  1.55],
  ];
  const coreBob = Math.sin(t * 2.1) * 0.08;
  const coreEnter = easeSpring(seg(lt + 0.14, 0.0, 0.55));

  drawContactShadow(c, cam, 0, -1.23, 0, 1.25, 1.25, 0.18);
  const q = createDrawQueue(cam);

  // Elevated glowing conduits + smooth traveling energy pulses
  for (let i = 0; i < items.length; i++) {
    const sp = slots[i];
    const w = smoothActive(lt, i, items.length, 0.78, 2.8);
    const elev = lerp(0, 0.24, w) + Math.sin(t * 3.8 + i) * 0.03 * w;
    const drawP = easeOutQuint(seg(lt, 0.06 + i * 0.09, 0.46));
    const pStart = [0, -0.15 + coreBob, 0];
    const pEnd = [sp[0], -0.42 + elev, sp[2]];
    drawIsoBeam(q, cam, pStart, pEnd, lerpHex('#6366f1', '#10b981', w), drawP, lerp(3.0, 4.2, w), w > 0.35);

    if (drawP >= 0.96) {
      const pulse = (lt * 1.25 + i * 0.25) % 1;
      const px = lerp(pStart[0], pEnd[0], pulse);
      const py = lerp(pStart[1], pEnd[1], pulse);
      const pz = lerp(pStart[2], pEnd[2], pulse);
      drawIsoSphere(q, cam, [px, py, pz], lerp(0.08, 0.125, w), lerpHex('#4f46e5', '#10b981', w), { glow: Math.round(lerp(6, 15, w)) });
    }
  }

  // Central Hub Core Block
  drawIsoBox(q, [0, -0.82, 0], [1.65, 0.24, 1.65], '#cbd5e1', { topHex: '#f1f5f9' });
  drawIsoBox(q, [0, -0.12 + coreBob, 0], [1.28 * coreEnter, 0.96 * coreEnter, 1.28 * coreEnter], '#4f46e5', {
    topHex: '#6366f1', emissive: 0.14,
  });
  drawIsoBox(q, [0, 0.46 + coreBob, 0], [0.82 * coreEnter, 0.16, 0.82 * coreEnter], '#0284c7', { topHex: '#38bdf8', emissive: 0.2 });

  // 4 Satellite Beveled Pedestals (continuous color & elevation interpolation)
  const nodeCols = ['#4f46e5', '#0284c7', '#d97706', '#059669'];
  for (let i = 0; i < items.length; i++) {
    const sp = slots[i];
    const enter = easeOutQuint(seg(lt, 0.12 + i * 0.09, 0.48));
    const w = smoothActive(lt, i, items.length, 0.78, 2.8);
    const elev = lerp(0, 0.24, w) + Math.sin(t * 3.8 + i) * 0.03 * w;
    const baseHex = lerpHex('#e2e8f0', '#059669', w);
    const topHex = lerpHex('#f8fafc', '#34d399', w);
    drawIsoBox(q, [sp[0], -0.98, sp[2]], [1.18, 0.18, 1.18], '#cbd5e1', { topHex: '#e2e8f0' });
    drawIsoBox(q, [sp[0], -0.58 + elev, sp[2]], [0.92 * enter, 0.56 * enter, 0.92 * enter], baseHex, {
      topHex, emissive: w * 0.18,
    });
    drawIsoBox(q, [sp[0], -0.22 + elev, sp[2]], [0.36 * enter, 0.24 * enter, 0.36 * enter], lerpHex(nodeCols[i % nodeCols.length], '#fef08a', w), {
      emissive: lerp(0.08, 0.24, w),
    });
  }
  q.flush(c);

  // Smooth emerald glow rings & numbered badges
  for (let i = 0; i < items.length; i++) {
    const sp = slots[i];
    const w = smoothActive(lt, i, items.length, 0.78, 2.8);
    if (w > 0.04) {
      drawFloorRing(c, cam, sp[0], -0.88, sp[2], 0.78 + Math.sin(t * 4.2 + i) * 0.05, '#10b981', 0.44 * w, 2.2);
    }
    const lblP = project([sp[0], -0.02 + lerp(0.04, 0.28, w), sp[2]], cam);
    drawPill(c, lblP.x, lblP.y - 16, String(i + 1), {
      bg: lerpHex('#ffffff', '#059669', w),
      border: lerpHex('#cbd5e1', '#047857', w),
      color: w > 0.5 ? '#ffffff' : '#0f172a',
      size: 12, padX: 8, padY: 4,
    });
  }
  drawFloatingLabel(c, cam, [0, 0.62 + coreBob, 0], 22, String(sc.stat || 'CORE').slice(0, 14), {
    bg: '#4f46e5', border: '#0f172a', color: '#ffffff', size: 13, padX: 12, padY: 5,
  });
}

function render3DSteps(sc, t, lt, c, W, H) {
  const s = Math.min(W, H) * 0.185;
  const yaw = 0.56 + Math.sin(t * 0.42) * 0.10;
  const cam = makeCamera(W / 2, H * 0.58, s, yaw, 0.44, 12.0);
  drawStudioFloor(c, cam, 3.6, -1.22);

  const items = Array.isArray(sc.items) && sc.items.length ? sc.items.slice(0, 3) : [
    { label: '01' }, { label: '02' }, { label: '03' },
  ];
  const count = items.length;
  const activeIdx = Math.min(count - 1, Math.floor(lt / 0.85));
  const palette = [
    { hex: '#4f46e5', top: '#818cf8' },
    { hex: '#d97706', top: '#fbbf24' },
    { hex: '#059669', top: '#34d399' },
  ];

  const stepPos = (i) => [
    (i - (count - 1) / 2) * 1.65,
    0,
    (i - (count - 1) / 2) * -0.45,
  ];
  const stepHeights = [0.85, 1.55, 2.25];

  const stepDur = 0.88;
  const q = createDrawQueue(cam);
  // Subtle progression rails connecting steps
  for (let i = 0; i < count - 1; i++) {
    const a = stepPos(i), b = stepPos(i + 1);
    const ha = stepHeights[i], hb = stepHeights[i + 1];
    drawIsoBeam(q, cam, [a[0], -1.2 + ha, a[2]], [b[0], -1.2 + hb, b[2]], '#4f46e5', easeOutQuint(seg(lt, 0.22 + i * 0.26, 0.46)), 3.0, lt > (i + 0.5) * stepDur);
  }

  for (let i = 0; i < count; i++) {
    const pos = stepPos(i);
    const enter = easeOutQuint(seg(lt, 0.04 + i * 0.14, 0.52));
    const w = smoothActive(lt, i, count, stepDur, 99);
    const h = stepHeights[i] * Math.max(0.08, enter);
    const lift = lerp(0, 0.16, w) + Math.sin(t * 3.6 + i) * 0.035 * w;
    const pal = palette[i % palette.length];
    drawContactShadow(c, cam, pos[0], -1.2, pos[2], 0.82, 0.82, lerp(0.12, 0.21, w));
    drawIsoBox(q, [pos[0], -1.2 + h / 2 + lift, pos[2]], [1.18, h, 1.18], pal.hex, {
      topHex: pal.top, emissive: lerp(0.04, 0.20, w),
    });
    if (w > 0.05) {
      drawIsoBox(q, [pos[0], -1.2 + h + lift + 0.06 * w, pos[2]], [1.26, 0.09, 1.26], pal.top, {
        alpha: w, emissive: 0.26 * w,
      });
    }
  }

  // Animated glowing 3D energy orb gliding smoothly with soft trailing sphere
  const orbAt = (ltVal) => {
    const cyc = Math.max(0, Math.min(count - 1, ltVal / stepDur));
    const sIdx = Math.min(Math.max(0, count - 2), Math.floor(cyc));
    const f = count > 1 ? easeInOut(cyc - sIdx) : 0;
    const pA = stepPos(sIdx), pB = stepPos(Math.min(count - 1, sIdx + 1));
    const hA = stepHeights[sIdx], hB = stepHeights[Math.min(count - 1, sIdx + 1)];
    return [lerp(pA[0], pB[0], f), -1.2 + lerp(hA, hB, f) + 0.46 + Math.sin(f * Math.PI) * 0.92, lerp(pA[2], pB[2], f)];
  };
  drawIsoSphere(q, cam, orbAt(lt - 0.10), 0.17, '#fef08a', { glow: 10 });
  drawIsoSphere(q, cam, orbAt(lt), 0.28, '#facc15', { glow: 18 });
  q.flush(c);

  // Smooth step number badges anchored above each pedestal
  for (let i = 0; i < count; i++) {
    const pos = stepPos(i);
    const enter = easeOutQuint(seg(lt, 0.04 + i * 0.14, 0.52));
    const w = smoothActive(lt, i, count, stepDur, 99);
    const h = stepHeights[i] * Math.max(0.08, enter);
    const pal = palette[i % palette.length];
    const tp = project([pos[0], -1.2 + h + lerp(0.36, 0.64, w), pos[2]], cam);
    drawPill(c, tp.x, tp.y - lerp(6, 16, w), '0' + (i + 1), {
      bg: lerpHex('#ffffff', pal.hex, w),
      border: lerpHex(pal.hex, '#0f172a', w),
      color: w > 0.5 ? '#ffffff' : pal.hex,
      size: 13, padX: 10, padY: 4,
    });
  }
}

function render3DCompare(sc, t, lt, c, W, H) {
  const s = Math.min(W, H) * 0.195;
  const yaw = 0.26 + Math.sin(t * 0.4) * 0.08;
  const cam = makeCamera(W / 2, H * 0.56, s, yaw, 0.36, 12.0);
  drawStudioFloor(c, cam, 3.6, -1.28);
  drawContactShadow(c, cam, 0, -1.26, 0, 2.35, 1.15, 0.16);

  // Tilts decisively to favor the right (emerald crystal = lighter/better lift vs heavy coral block dragging left down)
  const settle = easeSpring(seg(lt + 0.08, 0.0, 0.85));
  const tiltAngle = (-0.18 * settle) + Math.sin(t * 2.0) * 0.022;

  const q = createDrawQueue(cam);
  // Fulcrum base & smooth central pillar (20 segments)
  drawIsoBox(q, [0, -1.16, 0], [1.9, 0.24, 1.15], '#334155', { topHex: '#64748b' });
  drawIsoCylinder(q, [0, -1.04, 0], 0.20, 1.48, 20, '#475569', { topHex: '#94a3b8' });
  drawIsoSphere(q, cam, [0, 0.50, 0], 0.24, '#0f172a');

  // Crossbar beam rotated by tiltAngle
  const arm = 2.05;
  const leftEnd = rotZ3([-arm, 0, 0], tiltAngle);
  const rightEnd = rotZ3([arm, 0, 0], tiltAngle);
  const beamCenter = [0, 0.50, 0];
  drawIsoBox(q, beamCenter, [arm * 2.1, 0.18, 0.26], '#64748b', { topHex: '#cbd5e1', rotZ: tiltAngle });

  // Left & Right hanging pans
  const lx = leftEnd[0], ly = 0.50 + leftEnd[1];
  const rx = rightEnd[0], ry = 0.50 + rightEnd[1];
  drawIsoBeam(q, cam, [lx, ly, 0], [lx, ly - 0.85, 0], '#64748b', 1, 2.2, false);
  drawIsoBeam(q, cam, [rx, ry, 0], [rx, ry - 0.85, 0], '#10b981', 1, 2.4, true);

  drawIsoBox(q, [lx, ly - 0.90, 0], [1.32, 0.14, 1.12], '#fda4af', { topHex: '#ffe4e6' });
  drawIsoBox(q, [rx, ry - 0.90, 0], [1.32, 0.14, 1.12], '#6ee7b7', { topHex: '#d1fae5' });

  // Left heavy matte coral/red block (Old way)
  drawIsoBox(q, [lx, ly - 0.42, 0], [0.95, 0.82, 0.86], '#e11d48', { topHex: '#fb7185' });

  // Right sleek levitating emerald crystal prism (New way)
  const float = Math.sin(t * 3.1) * 0.10;
  drawIsoBox(q, [rx, ry - 0.26 + float, 0], [0.76, 0.76, 0.76], '#059669', {
    topHex: '#6ee7b7', rotY: t * 0.95, rotX: 0.48, emissive: 0.22,
  });
  q.flush(c);

  drawFloorRing(c, cam, rx, ry - 0.82, 0, 0.74, '#10b981', 0.36, 2.2);
  drawFloatingLabel(c, cam, [lx, ly + 0.18, 0], 18, '✗', {
    bg: '#e11d48', border: '#881337', color: '#ffffff', size: 15, padX: 11, padY: 5,
  });
  drawFloatingLabel(c, cam, [rx, ry + 0.44 + float, 0], 18, '✓', {
    bg: '#059669', border: '#064e3b', color: '#ffffff', size: 15, padX: 11, padY: 5,
  });
}

function render3DChart(sc, t, lt, c, W, H) {
  const s = Math.min(W, H) * 0.195;
  const yaw = 0.36 + Math.sin(t * 0.35) * 0.08;
  const cam = makeCamera(W / 2, H * 0.57, s, yaw, 0.40, 12.5);
  drawStudioFloor(c, cam, 3.8, -1.2);

  const items = Array.isArray(sc.items) && sc.items.length ? sc.items.slice(0, 4) : [
    { label: 'Mốc 1', value: 25, unit: '%' },
    { label: 'Mốc 2', value: 58, unit: '%' },
    { label: 'Mốc 3', value: 92, unit: '%' },
  ];
  const n = items.length;
  const maxVal = Math.max(1, ...items.map((d) => Math.abs(Number(d.value) || 0)));
  const maxBarH = 2.35;
  const spacing = n === 4 ? 1.24 : 1.48;
  const barW = n === 4 ? 0.78 : 0.92;
  const pal = [
    { hex: '#4f46e5', top: '#818cf8', txt: '#4338ca' },
    { hex: '#0284c7', top: '#38bdf8', txt: '#0369a1' },
    { hex: '#059669', top: '#34d399', txt: '#047857' },
    { hex: '#d97706', top: '#facc15', txt: '#b45309' },
  ];

  // Floor base slab
  const q = createDrawQueue(cam);
  drawIsoBox(q, [0, -1.26, 0], [n * spacing + 0.9, 0.12, 1.85], '#e2e8f0', { topHex: '#f8fafc' });

  const labels = [];
  for (let i = 0; i < n; i++) {
    const d = items[i];
    const val = Math.max(0, Number(d.value) || 0);
    const p = easeOutQuint(seg(lt, 0.08 + i * 0.14, 0.78));
    const h = Math.max(0.12, (val / maxVal) * maxBarH * p);
    const x = (i - (n - 1) / 2) * spacing;
    const col = pal[i % pal.length];
    const shimmer = 0.04 + Math.max(0, Math.sin(t * 2.4 - i * 0.7)) * 0.08;
    drawIsoBox(q, [x, -1.20 + h / 2, 0], [barW, h, barW], col.hex, {
      topHex: col.top, emissive: (i === n - 1 ? 0.12 : 0.04) + shimmer,
    });

    const isInt = Math.abs(val - Math.round(val)) < 0.05;
    const num = isInt ? String(Math.round(val * p)) : (val * p).toFixed(1);
    const rawUnit = String(d.unit || (String(d.label || '').includes('%') ? '%' : ''));
    const cleanUnit = rawUnit.replace(/điểm\\s*%/gi, '%').trim();
    const unitSep = /^[a-zA-Z\\u00C0-\\u1EF9]/.test(cleanUnit) ? ' ' : '';
    const prefix = cleanUnit === '%' || cleanUnit === '×' ? '' : '+';
    labels.push({
      x, y: -1.20 + h, valText: prefix + num + unitSep + cleanUnit, name: String(d.label || '').slice(0, 14), txt: col.txt,
    });
  }
  q.flush(c);

  for (let i = 0; i < labels.length; i++) {
    const lb = labels[i];
    drawFloatingLabel(c, cam, [lb.x, lb.y + 0.06, 0], 20, lb.valText, {
      bg: '#ffffff', border: lb.txt, color: lb.txt, size: 13, padX: 9, padY: 4,
    });
    const bp = project([lb.x, -1.24, 0.72], cam);
    c.save();
    c.font = '800 12.5px "InterVar", "Liberation Sans", sans-serif';
    c.fillStyle = '#0f172a';
    c.textAlign = 'center';
    c.fillText(lb.name, bp.x, bp.y + 18);
    c.restore();
  }
}

function render3DExample(sc, t, lt, c, W, H) {
  const s = Math.min(W, H) * 0.19;
  const yaw = 0.70 + Math.sin(t * 0.48) * 0.22;
  const cam = makeCamera(W / 2, H * 0.56, s, yaw, 0.48, 11.5);
  drawStudioFloor(c, cam, 3.2, -1.45);
  drawContactShadow(c, cam, 0, -1.43, 0, 1.85, 1.85, 0.16);

  const items = Array.isArray(sc.items) && sc.items.length ? sc.items.slice(0, 3) : [
    { label: 'Layer 1' }, { label: 'Layer 2' }, { label: 'Layer 3' },
  ];
  const spread = easeOutQuint(seg(lt + 0.12, 0.0, 0.72));
  const gap = 0.78 * spread + Math.sin(t * 2.1) * 0.06;
  const cols = ['#4f46e5', '#0284c7', '#059669'];
  const pinCorners = [[-1.05, -1.05], [1.05, -1.05], [-1.05, 1.05], [1.05, 1.05]];

  const q = createDrawQueue(cam);
  // 4 vertical glowing connector pins spanning all layers
  for (let i = 0; i < pinCorners.length; i++) {
    const [px, pz] = pinCorners[i];
    drawIsoBeam(q, cam, [px, -0.82, pz], [px, -0.82 + gap * 2 + 0.28, pz], '#6366f1', spread, 2.2, true);
  }
  for (let i = 0; i < 3; i++) {
    const y = -0.78 + i * gap;
    drawIsoGlassPlate(q, [0, y, 0], 2.55, 2.55, 0.16, cols[i], i === 2 ? 0.62 : 0.48, 0);
    // Decorative crisp mini-blocks mounted on top of each layer
    drawIsoBox(q, [-0.55 + i * 0.22, y + 0.18, -0.35], [0.58, 0.20, 0.44], cols[i], { emissive: 0.14 });
    drawIsoBox(q, [0.48, y + 0.18, 0.35 - i * 0.12], [0.46, 0.20, 0.46], i === 1 ? '#facc15' : '#0f172a', { emissive: 0.12 });
  }
  q.flush(c);

  // Subtle animated data ring pulsing up through the exploded stack
  const ringY = -0.82 + ((lt * 0.8) % 1) * (gap * 2 + 0.25);
  drawFloorRing(c, cam, 0, ringY, 0, 1.56, '#10b981', 0.42, 2.2);

  const label = items[2] && items[2].label ? items[2].label : (items[0] && items[0].label) || '';
  if (label) {
    drawFloatingLabel(c, cam, [0, -0.58 + gap * 2 + 0.34, 0], 18, String(label).slice(0, 22), {
      bg: '#ffffff', border: '#059669', color: '#047857', size: 12.5, padX: 11, padY: 5,
    });
  }
}

function render3DScene(layout, sc, t, lt, c, W, H) {
  c.clearRect(0, 0, W, H);
  if (layout === 'hook') return render3DHook(sc, t, lt, c, W, H);
  if (layout === 'architecture') return render3DArchitecture(sc, t, lt, c, W, H);
  if (layout === 'steps' || layout === 'proof') return render3DSteps(sc, t, lt, c, W, H);
  if (layout === 'compare') return render3DCompare(sc, t, lt, c, W, H);
  if (layout === 'chart') return render3DChart(sc, t, lt, c, W, H);
  return render3DExample(sc, t, lt, c, W, H);
}

// =========================================================================
// Editorial Header & Compact Footer (Zero Overlap with 3D Viewport / Stickman)
// =========================================================================
function inferLayout(sc, idx) {
  const raw = String(sc.layout || '').trim().toLowerCase();
  if (raw) return raw;
  if (idx === 0) return 'hook';
  if (idx === sceneCount - 1) return sceneCount >= 5 ? 'chart' : 'proof';
  const cycle = ['example', 'architecture', 'steps', 'compare', 'chart', 'proof'];
  return cycle[(idx - 1) % cycle.length];
}

function formatHeadline(text, accentClass) {
  const words = String(text || '').trim().split(/\\s+/).filter(Boolean);
  if (words.length <= 2) return '<span class="' + accentClass + '">' + esc(words.join(' ')) + '</span>';
  const split = Math.ceil(words.length / 2);
  return esc(words.slice(0, split).join(' ')) + '<br><span class="' + accentClass + '">' + esc(words.slice(split).join(' ')) + '</span>';
}

function splitDetailBullets(item) {
  const raw = String((item && item.detail) || '').trim();
  if (!raw) return [];
  return raw.split(/\\s*[|;•]\\s*/).map((s) => s.trim()).filter(Boolean).slice(0, 2);
}

let lastBurstHtml = '';
let lastHeaderHtml = '';
let lastFooterHtml = '';
function setHtmlCached(el, html, slot) {
  if (slot === 'burst') {
    if (html === lastBurstHtml) return false;
    lastBurstHtml = html;
  } else if (slot === 'header') {
    if (html === lastHeaderHtml) return false;
    lastHeaderHtml = html;
  } else {
    if (html === lastFooterHtml) return false;
    lastFooterHtml = html;
  }
  el.innerHTML = html;
  return true;
}

function renderSceneChrome(sc, idx, layout, lt) {
  const e1 = easeOut(seg(lt + 0.22, 0.0, 0.36));
  const e2 = easeBack(seg(lt + 0.14, 0.06, 0.42));
  const eyebrow = esc(sc.eyebrow || sc.title || '3D EXPLAINER');
  const eyebrowCls = layout === 'architecture' || layout === 'chart' || layout === 'example'
    ? 'eyebrow emerald'
    : (layout === 'steps' || layout === 'proof' ? 'eyebrow amber' : 'eyebrow');
  const sub = String(sc.subtitle || '').trim();
  const stat = String(sc.stat || '').trim();

  // Hook burst ring behind 3D monolith
  const burstHtml = layout === 'hook'
    ? (() => {
        const bp = seg(lt, 0.0, 0.72);
        const bScale = 0.72 + easeOut(bp) * 0.85;
        const bOp = Math.max(0, 0.65 * (1 - bp * 0.82));
        return '<div class="hook-burst" style="opacity:' + bOp.toFixed(3) + ';transform:translate(-50%,-50%) scale(' + bScale.toFixed(3) + ')"></div>';
      })()
    : '';
  setHtmlCached(hookBurstSlotEl, burstHtml, 'burst');

  // Header
  let headerHtml = '';
  if (layout === 'hook') {
    const isMegaStat = Boolean(stat && !stat.includes('/') && stat.length <= 12);
    const statPop = easeBack(seg(lt + 0.16, 0.0, 0.38));
    const sweep = easeOut(seg(lt, 0.12, 0.43));
    const words = String(sc.caption || sc.title || 'Khám phá ngay').trim().split(/\\s+/).filter(Boolean);
    let hlHtml = '';
    if (words.length >= 4) {
      const a = Math.max(1, Math.floor(words.length * 0.45));
      hlHtml = esc(words.slice(0, a).join(' ')) + ' <span class="highlight-bar"><span class="hl">' +
        esc(words.slice(a).join(' ')) + '</span><i class="highlight-sweep" style="transform:scaleX(' + sweep.toFixed(3) + ')"></i></span>';
    } else {
      hlHtml = formatHeadline(words.join(' '), 'hl');
    }
    headerHtml =
      '<div style="opacity:' + e1.toFixed(2) + ';transform:translateY(' + ((1 - e1) * 12).toFixed(1) + 'px)">' +
        '<div class="eyebrow-row">' +
          '<div class="eyebrow">✦ ' + eyebrow + '</div>' +
          (isMegaStat ? '<div class="hook-mega-stat mono" style="transform:scale(' + (0.8 + 0.2 * statPop).toFixed(3) + ')">' + esc(stat) + '</div>' : '') +
        '</div>' +
        '<div class="hero-title">' + hlHtml + '</div>' +
        (sub ? '<p class="section-sub">' + esc(sub.slice(0, 88)) + '</p>' : '') +
      '</div>';
  } else {
    headerHtml =
      '<div style="opacity:' + e1.toFixed(2) + ';transform:translateY(' + ((1 - e1) * 10).toFixed(1) + 'px)">' +
        '<div class="' + eyebrowCls + '">' + eyebrow + '</div>' +
        '<div class="section-title">' + formatHeadline(sc.caption || sc.title || 'Điểm nhấn chính', 'hl') + '</div>' +
      '</div>';
  }
  setHtmlCached(headerEl, headerHtml, 'header');

  // Footer
  let footerHtml = '';
  if (layout === 'hook') {
    const items = Array.isArray(sc.items) ? sc.items : [];
    const tags = items.slice(0, 3).map((it, i) => {
      const dotCls = i % 3 === 0 ? 'dot' : i % 3 === 1 ? 'dot py' : 'dot em';
      return '<div class="stat-chip"><span class="' + dotCls + '"></span>' + esc(it.label || '') + '</div>';
    }).join('');
    if (stat && stat.includes('/')) {
      const avatar = esc(stat.split('/').pop().slice(0, 2).toUpperCase());
      const desc = String(sc.badge || sc.visual || '').slice(0, 96);
      footerHtml =
        '<div class="glass-card repo-card" style="opacity:' + clamp(e2).toFixed(2) + ';transform:translateY(' + ((1 - e2) * 16).toFixed(1) + 'px)">' +
          '<div class="repo-head">' +
            '<div class="repo-avatar">' + avatar + '</div>' +
            '<div><div class="repo-path mono">' + esc(stat) + '</div><div class="repo-org">' + esc(sc.title || '3D Studio Motion') + '</div></div>' +
          '</div>' +
          (desc ? '<div class="repo-desc">' + esc(desc) + '</div>' : '') +
          (tags ? '<div class="stat-row">' + tags + '</div>' : '') +
        '</div>';
    } else if (tags) {
      footerHtml = '<div class="stat-row" style="opacity:' + clamp(e2).toFixed(2) + '">' + tags + '</div>';
    }
    return setHtmlCached(footerEl, footerHtml, 'footer');
  }

  if (layout === 'architecture') {
    const items = Array.isArray(sc.items) && sc.items.length ? sc.items.slice(0, 4) : [
      { label: 'Input Layer', detail: 'Đầu vào' }, { label: 'Memory', detail: 'Bối cảnh' },
      { label: 'Tools', detail: 'Công cụ' }, { label: 'Evaluation', detail: 'Đo lường' },
    ];
    const activeStep = Math.floor(lt / 0.75) % Math.max(1, items.length);
    footerHtml = '<div class="legend-grid">' + items.map((it, i) => {
      const lit = i === activeStep || lt > 2.6;
      return '<div class="legend-item' + (lit ? ' lit' : '') + '">' +
        '<div class="legend-idx mono">' + (i + 1) + '</div>' +
        '<div class="legend-copy"><b>' + esc(it.label || '') + '</b>' + (it.detail ? '<span>' + esc(it.detail) + '</span>' : '') + '</div>' +
      '</div>';
    }).join('') + '</div>';
    return setHtmlCached(footerEl, footerHtml, 'footer');
  }

  if (layout === 'steps' || layout === 'proof') {
    const items = Array.isArray(sc.items) && sc.items.length ? sc.items.slice(0, 3) : [
      { label: 'Phân tích đầu vào', detail: 'Đọc bối cảnh' },
      { label: 'Thực thi tối ưu', detail: 'Đo lường kết quả' },
      { label: 'Tổng hợp bài học', detail: 'Cải thiện liên tục' },
    ];
    const pal = [
      { c: '#4f46e5', g: 'rgba(79,70,229,0.18)' },
      { c: '#d97706', g: 'rgba(217,119,6,0.18)' },
      { c: '#059669', g: 'rgba(5,150,105,0.18)' },
    ];
    const activeIdx = Math.min(items.length - 1, Math.floor(lt / 0.85));
    const badge = String(sc.badge || '').trim();
    footerHtml = '<div class="steps-strip">' + items.map((it, i) => {
      const p = pal[i % pal.length];
      return '<div class="step-pill' + (i === activeIdx ? ' active' : '') + '" style="--c:' + p.c + ';--glow:' + p.g + '">' +
        '<div class="step-num mono">0' + (i + 1) + '</div>' +
        '<div class="step-copy"><b>' + esc(it.label || '') + '</b>' + (it.detail ? '<span>' + esc(it.detail) + '</span>' : '') + '</div>' +
      '</div>';
    }).join('') + '</div>' + (badge ? '<div class="loop-badge">' + esc(badge) + '</div>' : '');
    return setHtmlCached(footerEl, footerHtml, 'footer');
  }

  if (layout === 'compare') {
    const items = Array.isArray(sc.items) ? sc.items : [];
    const badItems = items.filter((x) => x && x.good === false);
    const goodItems = items.filter((x) => x && x.good === true);
    const badHead = badItems[0] || items[0] || { label: 'Cách cũ', detail: 'Thủ công' };
    const goodHead = goodItems[0] || items[1] || { label: 'Cách mới', detail: 'Tự động hóa' };
    const badLines = (badItems.length > 1 ? badItems.map((x) => x.label || x.detail) : splitDetailBullets(badHead)).filter(Boolean);
    const goodLines = (goodItems.length > 1 ? goodItems.map((x) => x.label || x.detail) : splitDetailBullets(goodHead)).filter(Boolean);
    footerHtml = '<div class="split">' +
      '<div class="cmp-card bad"><div class="cmp-tag">✗ Cách cũ</div><div class="cmp-title">' + esc(badItems.length > 1 ? 'Hạn chế' : (badHead.label || 'Cách cũ')) + '</div>' +
        badLines.slice(0, 2).map((l) => '<div class="cmp-item"><b>—</b><span>' + esc(l) + '</span></div>').join('') +
      '</div>' +
      '<div class="cmp-card good"><div class="cmp-tag">✓ Cách mới</div><div class="cmp-title">' + esc(goodItems.length > 1 ? 'Tối ưu' : (goodHead.label || 'Cách mới')) + '</div>' +
        goodLines.slice(0, 2).map((l) => '<div class="cmp-item"><b>✓</b><span>' + esc(l) + '</span></div>').join('') +
      '</div>' +
    '</div>';
    return setHtmlCached(footerEl, footerHtml, 'footer');
  }

  if (layout === 'chart') {
    const ctaLabel = String(sc.badge || 'Xem chi tiết & áp dụng ngay').trim();
    footerHtml = '<div class="cta-strip"><b>' + esc(ctaLabel) + '</b>' + (stat ? '<span class="mono">' + esc(stat) + '</span>' : '') + '</div>';
    return setHtmlCached(footerEl, footerHtml, 'footer');
  }

  // Example / spotlight
  const items = Array.isArray(sc.items) ? sc.items.slice(0, 3) : [];
  if (sub || items.length) {
    footerHtml = '<div class="glass-card" style="display:flex;flex-direction:column;gap:8px">' +
      (sub ? '<div class="repo-desc">' + esc(sub.slice(0, 100)) + '</div>' : '') +
      (items.length ? '<div class="spot-list">' + items.map((it) =>
        '<div class="spot-item"><b>✦</b><span><strong>' + esc(it.label || '') + '</strong>' + (it.detail ? ' — ' + esc(it.detail) : '') + '</span></div>'
      ).join('') + '</div>' : '') +
    '</div>';
  }
  return setHtmlCached(footerEl, footerHtml, 'footer');
}

// =========================================================================
// Expressive Light-Mode Animated Stickman Narrator
// =========================================================================
function inferPose(sc, layout) {
  const raw = String((sc && sc.pose) || '').trim().toLowerCase();
  if (raw && ['shock', 'point', 'compare', 'think', 'celebrate', 'wave'].includes(raw)) return raw;
  if (layout === 'hook') return 'shock';
  if (layout === 'architecture' || layout === 'steps') return 'point';
  if (layout === 'compare') return 'compare';
  if (layout === 'chart' || layout === 'proof') return 'celebrate';
  return 'think';
}

function renderStickman(pose, t, localT) {
  const ink = '#0f172a', accent = '#4f46e5', hi = '#facc15', good = '#059669', bad = '#e11d48';
  const bob = Math.sin(t * 3.2) * 3.2 + Math.sin(t * 1.6) * 1.2;
  const blink = (Math.floor(t * 1.1) % 5 === 0) && ((t * 1.1) % 1 > 0.87);
  // Natural layered speech envelope instead of jittery high-frequency sine
  const talk = clamp((Math.sin(t * 5.8) * 0.55 + Math.cos(t * 3.4) * 0.45) * 0.8 + 0.32);
  const wave = Math.sin(t * 6.4) * 14;

  const hopP = easeSpring(seg(localT + 0.12, 0.0, 0.52));
  const hopY = (1 - hopP) * 30;
  const squash = localT < 0.28 ? 1 + Math.sin(localT / 0.28 * Math.PI) * 0.055 : 1;
  const sx = (1 / Math.sqrt(squash)).toFixed(3);
  const sy = squash.toFixed(3);

  let la = [-36, -38, -48, -22], ra = [36, -38, 48, -22];
  let ll = [-18, 28, -26, 56], rl = [18, 28, 26, 56];
  let headTilt = Math.sin(t * 2.2) * 3.8;
  let prop = '';
  let brow = '<path d="M -16 -113 Q -10 -116 -5 -113" fill="none" stroke="' + ink + '" stroke-width="3.2" stroke-linecap="round"/>' +
             '<path d="M 5 -113 Q 10 -116 16 -113" fill="none" stroke="' + ink + '" stroke-width="3.2" stroke-linecap="round"/>';
  let mouth = talk > 0.38
    ? '<path d="M -8 -85 Q 0 ' + (-75 - talk * 5).toFixed(1) + ' 8 -85 Z" fill="' + ink + '"/>'
    : '<path d="M -9 -85 Q 0 -78 9 -85" fill="none" stroke="' + ink + '" stroke-width="3.4" stroke-linecap="round"/>';

  if (pose === 'wave') {
    la = [-40, -34, -50, -14];
    ra = [46, -84, 58 + wave * 0.38, -112 + wave * 0.24];
    headTilt = Math.sin(t * 3.4) * 5;
    prop = '<g transform="translate(' + ra[2].toFixed(1) + ',' + ra[3].toFixed(1) + ') rotate(-24)">' +
      '<rect x="-4" y="-30" width="9" height="30" rx="3" fill="' + accent + '" stroke="' + ink + '" stroke-width="2"/>' +
      '<polygon points="-4,-30 5,-30 0.5,-39" fill="' + hi + '"/></g>';
  } else if (pose === 'think') {
    la = [-34, -36, -24, -18];
    ra = [34, -68, 16, -90];
    headTilt = -7 + Math.sin(t * 2.1) * 2.5;
    const tb = Math.sin(t * 3.2) * 4.5;
    prop = '<circle cx="36" cy="-120" r="5.5" fill="#fef9c3" stroke="' + ink + '" stroke-width="2.2"/>' +
           '<circle cx="49" cy="-133" r="8.5" fill="#eef2ff" stroke="' + ink + '" stroke-width="2.2"/>' +
           '<g transform="translate(70,' + (-147 + tb).toFixed(1) + ')">' +
           '<circle cx="0" cy="0" r="20" fill="#ffffff" stroke="' + ink + '" stroke-width="3"/>' +
           '<text x="0" y="9" text-anchor="middle" font-size="26" font-weight="900" fill="' + accent + '">?</text></g>';
    brow = '<path d="M -16 -114 Q -10 -111 -5 -112" fill="none" stroke="' + ink + '" stroke-width="3.2" stroke-linecap="round"/>' +
           '<path d="M 5 -116 Q 11 -120 16 -115" fill="none" stroke="' + ink + '" stroke-width="3.2" stroke-linecap="round"/>';
    mouth = '<path d="M -7 -83 Q 0 -86 7 -82" fill="none" stroke="' + ink + '" stroke-width="3.2" stroke-linecap="round"/>';
  } else if (pose === 'point') {
    la = [-34, -34, -40, -10];
    ra = [48, -72, 82, -98 + Math.sin(t * 5.6) * 5];
    headTilt = 4.5;
    prop = '<g transform="translate(' + ra[2].toFixed(1) + ',' + ra[3].toFixed(1) + ') rotate(30)">' +
      '<rect x="-4" y="-38" width="9" height="38" rx="3" fill="' + accent + '" stroke="' + ink + '" stroke-width="2.2"/>' +
      '<polygon points="-4,-38 5,-38 0.5,-48" fill="' + hi + '"/></g>';
  } else if (pose === 'compare') {
    const tilt = Math.sin(t * 3.4) * 7;
    la = [-48, -56, -74, -76 + tilt];
    ra = [48, -56, 74, -76 - tilt];
    prop = '<circle cx="' + la[2].toFixed(1) + '" cy="' + la[3].toFixed(1) + '" r="13" fill="' + bad + '" stroke="' + ink + '" stroke-width="2.4"/>' +
           '<text x="' + la[2].toFixed(1) + '" y="' + (la[3] + 5).toFixed(1) + '" text-anchor="middle" font-size="16" font-weight="900" fill="#fff">✗</text>' +
           '<circle cx="' + ra[2].toFixed(1) + '" cy="' + ra[3].toFixed(1) + '" r="13" fill="' + good + '" stroke="' + ink + '" stroke-width="2.4"/>' +
           '<text x="' + ra[2].toFixed(1) + '" y="' + (ra[3] + 5).toFixed(1) + '" text-anchor="middle" font-size="16" font-weight="900" fill="#fff">✓</text>';
  } else if (pose === 'celebrate') {
    la = [-46, -84, -58, -118 + Math.sin(t * 8.0) * 6];
    ra = [46, -84, 58, -118 - Math.sin(t * 8.0) * 6];
    ll = [-24, 26, -34, 54]; rl = [24, 26, 34, 54];
    const cf = Math.sin(t * 7.0) * 7;
    const glowR = 22 + Math.sin(t * 6.0) * 3.5;
    prop = '<g transform="translate(0,-168)">' +
      '<circle cx="0" cy="0" r="' + glowR.toFixed(1) + '" fill="' + hi + '" opacity="0.32"/>' +
      '<text x="0" y="9" text-anchor="middle" font-size="30" font-weight="900" fill="#d97706">★</text>' +
      '<rect x="' + (-64 + cf).toFixed(1) + '" y="14" width="10" height="10" rx="2" fill="' + good + '" transform="rotate(24 -60 19)"/>' +
      '<rect x="' + (56 - cf).toFixed(1) + '" y="8" width="10" height="10" rx="2" fill="' + accent + '" transform="rotate(-22 60 13)"/>' +
      '</g>';
    mouth = '<path d="M -11 -86 Q 0 -72 11 -86 Z" fill="' + ink + '"/>';
  } else if (pose === 'shock') {
    la = [-44, -76, -62, -100 + Math.sin(t * 9) * 3];
    ra = [44, -76, 62, -100 - Math.sin(t * 9) * 3];
    const exS = (1 + Math.sin(t * 10) * 0.1).toFixed(2);
    prop = '<g transform="translate(64,-142) scale(' + exS + ')"><text x="0" y="14" text-anchor="middle" font-size="48" font-weight="900" fill="' + bad + '">!</text></g>' +
           '<g transform="translate(-66,-138) scale(' + exS + ')"><text x="0" y="14" text-anchor="middle" font-size="42" font-weight="900" fill="' + accent + '">!</text></g>';
    brow = '<path d="M -16 -120 Q -10 -123 -5 -117" fill="none" stroke="' + ink + '" stroke-width="3.2" stroke-linecap="round"/>' +
           '<path d="M 5 -117 Q 10 -123 16 -120" fill="none" stroke="' + ink + '" stroke-width="3.2" stroke-linecap="round"/>';
    mouth = '<ellipse cx="0" cy="-83" rx="6.5" ry="' + (6 + talk * 3).toFixed(1) + '" fill="' + ink + '"/>';
  }

  const eyeY = -100;
  const eyes = blink
    ? '<path d="M -14 ' + eyeY + ' Q -10 ' + (eyeY + 3) + ' -6 ' + eyeY + '" fill="none" stroke="' + ink + '" stroke-width="3.4" stroke-linecap="round"/>' +
      '<path d="M 6 ' + eyeY + ' Q 10 ' + (eyeY + 3) + ' 14 ' + eyeY + '" fill="none" stroke="' + ink + '" stroke-width="3.4" stroke-linecap="round"/>'
    : '<circle cx="-10" cy="' + eyeY + '" r="4.8" fill="' + ink + '"/><circle cx="-8.6" cy="' + (eyeY - 1.5) + '" r="1.6" fill="#fff"/>' +
      '<circle cx="10" cy="' + eyeY + '" r="4.8" fill="' + ink + '"/><circle cx="11.4" cy="' + (eyeY - 1.5) + '" r="1.6" fill="#fff"/>';

  return '<svg viewBox="-120 -195 240 275" xmlns="http://www.w3.org/2000/svg">' +
    '<g transform="translate(0,' + (bob + hopY).toFixed(1) + ') scale(' + sx + ',' + sy + ')">' +
      '<ellipse cx="0" cy="60" rx="48" ry="9" fill="rgba(15,23,42,0.12)"/>' +
      '<path d="M 0 0 Q ' + ll[0] + ' ' + ll[1] + ' ' + ll[2] + ' ' + ll[3] + '" fill="none" stroke="' + ink + '" stroke-width="8.5" stroke-linecap="round"/>' +
      '<path d="M 0 0 Q ' + rl[0] + ' ' + rl[1] + ' ' + rl[2] + ' ' + rl[3] + '" fill="none" stroke="' + ink + '" stroke-width="8.5" stroke-linecap="round"/>' +
      '<ellipse cx="' + (ll[2] - 4) + '" cy="' + (ll[3] + 2) + '" rx="9.5" ry="5.5" fill="' + ink + '"/>' +
      '<ellipse cx="' + (rl[2] + 4) + '" cy="' + (rl[3] + 2) + '" rx="9.5" ry="5.5" fill="' + ink + '"/>' +
      '<rect x="-15" y="-66" width="30" height="68" rx="14" fill="' + accent + '" stroke="' + ink + '" stroke-width="4.5"/>' +
      '<polygon points="-6,-66 6,-66 0,-46" fill="#ffffff"/>' +
      '<path d="M -12 -56 Q ' + la[0] + ' ' + la[1] + ' ' + la[2] + ' ' + la[3] + '" fill="none" stroke="' + ink + '" stroke-width="8" stroke-linecap="round"/>' +
      '<path d="M 12 -56 Q ' + ra[0] + ' ' + ra[1] + ' ' + ra[2] + ' ' + ra[3] + '" fill="none" stroke="' + ink + '" stroke-width="8" stroke-linecap="round"/>' +
      '<circle cx="' + la[2] + '" cy="' + la[3] + '" r="5.5" fill="#ffffff" stroke="' + ink + '" stroke-width="3"/>' +
      '<circle cx="' + ra[2] + '" cy="' + ra[3] + '" r="5.5" fill="#ffffff" stroke="' + ink + '" stroke-width="3"/>' +
      '<g transform="rotate(' + headTilt.toFixed(1) + ' 0 -98)">' +
        '<circle cx="3" cy="-95" r="31" fill="rgba(15,23,42,0.08)"/>' +
        '<circle cx="0" cy="-98" r="31" fill="#ffffff" stroke="' + ink + '" stroke-width="6.5"/>' +
        '<ellipse cx="-16" cy="-89" rx="5.5" ry="3.2" fill="#fda4af" opacity="0.72"/>' +
        '<ellipse cx="16" cy="-89" rx="5.5" ry="3.2" fill="#fda4af" opacity="0.72"/>' +
        brow + eyes + mouth +
      '</g>' +
      prop +
    '</g></svg>';
}

const SPARK_DEFS = [
  { x: 6, y: 10, s: 20, c: '#4f46e5', ch: '✦', sp: 1.8 },
  { x: 91, y: 13, s: 17, c: '#10b981', ch: '✦', sp: 2.3 },
  { x: 10, y: 78, s: 14, c: '#f59e0b', ch: '●', sp: 1.5 },
  { x: 88, y: 72, s: 18, c: '#0284c7', ch: '✦', sp: 2.1 },
];
const sparkNodes = [];
if (sparklesEl) {
  for (let i = 0; i < SPARK_DEFS.length; i++) {
    const it = SPARK_DEFS[i];
    const span = document.createElement('span');
    span.className = 'spark';
    span.style.left = it.x + '%';
    span.style.top = it.y + '%';
    span.style.fontSize = it.s + 'px';
    span.style.color = it.c;
    span.textContent = it.ch;
    sparklesEl.appendChild(span);
    sparkNodes.push(span);
  }
}

function renderSparkles(t) {
  for (let i = 0; i < sparkNodes.length; i++) {
    const sp = SPARK_DEFS[i].sp;
    const dy = (Math.sin(t * sp + i * 1.3) * 10).toFixed(1);
    const dx = (Math.cos(t * sp * 0.7 + i) * 5).toFixed(1);
    sparkNodes[i].style.transform = 'translate(' + dx + 'px,' + dy + 'px)';
  }
}

let lastSceneIdx = -1;
let time = 0;
let playing = false;
let last = 0;
let rafId = 0;

function stopLoop() {
  playing = false;
  if (rafId) {
    cancelAnimationFrame(rafId);
    rafId = 0;
  }
}

function startLoop() {
  if (document.hidden) return;
  playing = true;
  last = performance.now();
  if (!rafId) rafId = requestAnimationFrame(tick);
}

let lastSvgHtml = '';
const svgAnimMeta = new WeakMap();

function animateSceneSvg(container, t, lt) {
  if (!container) return;
  const nodes = container.querySelectorAll('[data-anim]');
  for (let i = 0; i < nodes.length; i++) {
    const el = nodes[i];
    const kind = String(el.getAttribute('data-anim') || '').trim().toLowerCase();
    const delay = Number(el.getAttribute('data-delay') || 0) || 0;
    let meta = svgAnimMeta.get(el);
    if (!meta) {
      let cx = 300, cy = 200;
      try {
        const bb = el.getBBox();
        if (bb.width || bb.height) {
          cx = bb.x + bb.width / 2;
          cy = bb.y + bb.height / 2;
        }
      } catch (_e) {}
      meta = { base: el.getAttribute('transform') || '', cx, cy };
      svgAnimMeta.set(el, meta);
    }
    const base = meta.base ? meta.base + ' ' : '';
    const dt = Math.max(0, lt - delay);
    if (kind === 'float') {
      const dy = Math.sin(t * 2.1 + i * 0.9 + delay * 2) * 7.5;
      el.setAttribute('transform', base + 'translate(0,' + dy.toFixed(2) + ')');
    } else if (kind === 'bob') {
      const dy = Math.sin(t * 3.4 + i * 1.1) * 4.5;
      el.setAttribute('transform', base + 'translate(0,' + dy.toFixed(2) + ')');
    } else if (kind === 'steam') {
      const phase = ((t * 0.62 + delay + i * 0.27) % 1 + 1) % 1;
      const dy = -phase * 28;
      const dx = Math.sin(phase * Math.PI * 2 + i) * 5;
      const op = Math.sin(phase * Math.PI) * 0.88;
      el.setAttribute('transform', base + 'translate(' + dx.toFixed(2) + ',' + dy.toFixed(2) + ')');
      el.style.opacity = op.toFixed(3);
    } else if (kind === 'pour') {
      if (el.getAttribute('stroke-dasharray')) {
        el.setAttribute('stroke-dashoffset', (-(t * 72 + delay * 20)).toFixed(1));
      } else {
        const sy = 0.88 + 0.12 * Math.sin(t * 8.5 + i);
        el.setAttribute('transform', base + 'translate(' + meta.cx.toFixed(1) + ',' + meta.cy.toFixed(1) + ') scale(1,' + sy.toFixed(3) + ') translate(' + (-meta.cx).toFixed(1) + ',' + (-meta.cy).toFixed(1) + ')');
      }
      el.style.opacity = (0.88 + 0.12 * Math.sin(t * 10)).toFixed(3);
    } else if (kind === 'pulse') {
      const scVal = 1 + Math.sin(t * 3.0 + i * 0.8) * 0.055;
      el.setAttribute('transform', base + 'translate(' + meta.cx.toFixed(1) + ',' + meta.cy.toFixed(1) + ') scale(' + scVal.toFixed(3) + ') translate(' + (-meta.cx).toFixed(1) + ',' + (-meta.cy).toFixed(1) + ')');
    } else if (kind === 'spin') {
      const deg = (t * 48 + delay * 60) % 360;
      el.setAttribute('transform', base + 'translate(' + meta.cx.toFixed(1) + ',' + meta.cy.toFixed(1) + ') rotate(' + deg.toFixed(1) + ') translate(' + (-meta.cx).toFixed(1) + ',' + (-meta.cy).toFixed(1) + ')');
    } else if (kind === 'tilt') {
      const deg = Math.sin(t * 2.1 + i) * 5.2;
      el.setAttribute('transform', base + 'translate(' + meta.cx.toFixed(1) + ',' + meta.cy.toFixed(1) + ') rotate(' + deg.toFixed(2) + ') translate(' + (-meta.cx).toFixed(1) + ',' + (-meta.cy).toFixed(1) + ')');
    } else if (kind === 'sway') {
      const deg = Math.sin(t * 2.4 + i * 1.3) * 4.2;
      const dx = Math.sin(t * 1.6 + i) * 4;
      el.setAttribute('transform', base + 'translate(' + dx.toFixed(2) + ',0) translate(' + meta.cx.toFixed(1) + ',' + meta.cy.toFixed(1) + ') rotate(' + deg.toFixed(2) + ') translate(' + (-meta.cx).toFixed(1) + ',' + (-meta.cy).toFixed(1) + ')');
    } else if (kind === 'pop') {
      const p = easeSpring(seg(dt + 0.08, 0.0, 0.58));
      const scVal = 0.72 + 0.28 * p;
      el.setAttribute('transform', base + 'translate(' + meta.cx.toFixed(1) + ',' + meta.cy.toFixed(1) + ') scale(' + scVal.toFixed(3) + ') translate(' + (-meta.cx).toFixed(1) + ',' + (-meta.cy).toFixed(1) + ')');
      el.style.opacity = clamp(p * 1.4).toFixed(3);
    } else if (kind === 'slide-up') {
      const p = easeOutQuint(seg(dt + 0.05, 0.0, 0.55));
      const dy = (1 - p) * 26;
      el.setAttribute('transform', base + 'translate(0,' + dy.toFixed(2) + ')');
      el.style.opacity = clamp(p * 1.3).toFixed(3);
    }
  }
}

function seek(t) {
  time = Math.max(0, Math.min(duration, Number(t) || 0));
  if (!Array.isArray(scenes) || !scenes.length) return;
  let idx = 0;
  for (let i = 0; i < scenes.length; i++) {
    if (time >= (Number(scenes[i].start) || 0)) idx = i;
  }
  const sc = scenes[idx];
  const sStart = Number(sc.start) || 0;
  const sEnd = Math.max(sStart + 0.25, Number(sc.end) || duration);
  const sceneDur = Math.max(0.25, sEnd - sStart);
  const localT = Math.max(0, time - sStart);
  const ratio = clamp(localT / sceneDur);
  const layout = inferLayout(sc, idx);

  bgEl.style.setProperty('--gx', (24 + Math.sin(time * 0.5) * 16).toFixed(1) + '%');
  bgEl.style.setProperty('--gy', (18 + Math.cos(time * 0.38) * 12).toFixed(1) + '%');
  bgEl.style.setProperty('--gx2', (78 + Math.cos(time * 0.44) * 14).toFixed(1) + '%');
  bgEl.style.setProperty('--gy2', (70 + Math.sin(time * 0.52) * 11).toFixed(1) + '%');
  bgEl.style.setProperty('--gx3', (60 + Math.sin(time * 0.36) * 14).toFixed(1) + '%');
  bgEl.style.setProperty('--gy3', (28 + Math.cos(time * 0.46) * 10).toFixed(1) + '%');
  renderSparkles(time);

  const isLast = idx === scenes.length - 1;
  let camZoom = 1.0 + ratio * 0.024;
  let enterY = 0;
  let fadeIn = 1;
  if (idx === 0) {
    const snap = localT < 0.42 ? (1.0 - easeOutQuint(localT / 0.42)) * 0.06 : 0;
    camZoom = 1.0 + ratio * 0.03 + snap;
  } else {
    fadeIn = easeOutQuint(seg(localT, 0.0, 0.28));
    enterY = (1 - fadeIn) * 14;
    camZoom *= (0.975 + 0.025 * fadeIn);
  }
  const floatY = (Math.sin(time * 1.85 + idx) * 2.0 + enterY).toFixed(1);
  const fadeOut = !isLast && localT > sceneDur - 0.24 ? easeInOut((sceneDur - localT) / 0.24) : 1;
  stageEl.style.transform = 'scale(' + camZoom.toFixed(4) + ') translateY(' + floatY + 'px)';
  stageEl.style.opacity = Math.min(fadeIn, fadeOut).toFixed(3);

  // Header + footer chrome cached; only re-measure canvas on first frame, scene change, or resize.
  const footerChanged = renderSceneChrome(sc, idx, layout, localT);
  const svgHtml = String(sc.svg || '').trim();
  if (svgHtml) {
    if (svgHtml !== lastSvgHtml) {
      svgStageEl.innerHTML = svgHtml;
      lastSvgHtml = svgHtml;
    }
    svgStageEl.style.display = 'flex';
    canvas.style.opacity = '0';
    animateSceneSvg(svgStageEl, time, localT);
  } else {
    if (lastSvgHtml) {
      svgStageEl.innerHTML = '';
      lastSvgHtml = '';
    }
    svgStageEl.style.display = 'none';
    canvas.style.opacity = '1';
    if (!canvasSized || idx !== lastSceneIdx || footerChanged) {
      syncCanvasSize();
    }
    render3DScene(layout, sc, time, localT, ctx, cvW, cvH);
  }

  if (stickmanDockEl) {
    stickmanDockEl.innerHTML = renderStickman(inferPose(sc, layout), time, localT);
  }
  lastSceneIdx = idx;
}

window.reconstruction = {
  pause() { stopLoop(); },
  play() { startLoop(); },
  seek,
  getCameraState() {
    return { position: [0, 0, 5], quaternion: [0, 0, 0, 1], fov: 44 };
  },
  getMeta() {
    return { width, height, fps, frames, duration, time, playing, sceneIndex: lastSceneIdx };
  },
};

window.addEventListener('message', (event) => {
  const msg = event.data;
  if (!msg || typeof msg !== 'object') return;
  if (msg.type === 'seek') { stopLoop(); seek(msg.time); }
  else if (msg.type === 'play') { startLoop(); }
  else if (msg.type === 'pause') { stopLoop(); }
});

document.addEventListener('visibilitychange', () => {
  if (document.hidden && rafId) {
    cancelAnimationFrame(rafId);
    rafId = 0;
  } else if (!document.hidden && playing && !rafId) {
    last = performance.now();
    rafId = requestAnimationFrame(tick);
  }
});

window.addEventListener('resize', () => {
  canvasSized = false;
  seek(time);
});

let lastPosted = 0;
function tick(now) {
  rafId = 0;
  if (!playing || document.hidden) return;
  const dt = (now - last) / 1000;
  const next = (time + Math.max(0, dt)) % Math.max(0.001, duration);
  seek(next);
  if (window.parent && window.parent !== window && now - lastPosted > 50) {
    lastPosted = now;
    window.parent.postMessage({ type: 'video3d:time', time }, '*');
  }
  last = now;
  rafId = requestAnimationFrame(tick);
}

seek(0);
"""
