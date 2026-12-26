# Product Guide

WiseAI Studio features an **Antigravity-inspired** UI with five main screens in the left rail (**Create**, **Workflows**, **Video**, **Activity**, **Library**) plus the **API** provider settings button at the bottom.

## API Settings Modal (LLM · Image · TTS)

Click **API** on the left rail to configure **3 independent endpoints** in one tabbed modal:

- **LLM** — Base URL, API Key, Provider mode, and **LLM / Vision model ID** (used by **Improve**, **Prompt** nodes, Video script generation, and safety prompt audit).
- **Image** — Base URL, API Key, Provider mode, **Image model ID**, optional **Edit model ID**, **Parallel tasks** (`2` / `4` / `6` / `8` / `10`), and native multi-image edit toggle.
- **TTS** — Provider mode, Base URL, API Key, **TTS model ID**, and **Voice ID** (`alloy`, `onyx`, `nova`, `coral`, `shimmer`, or custom ID) for any OpenAI-compatible `/audio/speech` endpoint.
- **Copy URL & Key** — each tab offers 1-click copy from either of the other two endpoints (`copyKeyFrom` executes server-side so stored keys never leave SQLite).
- **Load models & Test** — fetches and filters models for the active tab (`LLM` / `Image` / `TTS` / `All`). **Test LLM**, **Test Image**, and **Test TTS** (plays live audio preview) verify each endpoint independently.
- **Automatic retry & safety audit**: Transient errors and intermittent upstream `BadRequestError` rejections are automatically retried (falling back to standard OpenAI sizes and minimal parameters). When a provider blocks a prompt for content-safety/moderation or returns a masked upstream rejection, your configured text model audits and rewrites the prompt into a safe-for-work, policy-compliant version and retries automatically (bounded to avoid loops).

## Create

Fast single-shot image generation and editing:

- Enter a prompt, optionally attach reference images, pick aspect ratio (`Auto`, `1:1`, `4:3`, `3:4`, `4:5`, `3:2`, `2:3`, `16:9`, `9:16`), resolution (`1K`/`2K`), quality (`Fast`/`Standard`/`Best`), count (`×1`–`×4`), transparency, and **Avoid** terms.
- Use **Improve** to rewrite prompts with your configured vision/text model.
- Outputs are saved automatically to the selected folder (default: `./outputs`).

## Workflows

Visual DAG editor for repeatable multi-image pipelines.

### Standardized Nodes

- **KOL** (`kol`) — optional multi-image node for 1–3 KOL face/identity reference photos + optional identity notes.
- **Product** (`product`) — optional multi-image node for 1–5 product packaging/angle photos + optional product notes.
- **Image** (`image`) — single reference image with **Mark area** support.
- **Prompt** (`promptPlan`) — keeps your original prompt structure intact while producing 1–6 slot-aligned variations (`TARGET OUTPUT SLOTS`).
- **Generate** (`generate`) — consumes both the generated prompt and all attached KOL/Product references (3–5+ images per call) to generate outputs.
- **Cutout** (`removeBackground`) — cuts out the subject to a transparent PNG.
- **3D Video** (`video3d`) — turns an idea and connected images/prompts into a procedural Three.js 3D video rendered to `.mp4` with FFmpeg (zero video-generation model cost).
- **Note** (`note`) — sticky note on the canvas.

### Starter Templates

- **Social Campaign (KOL + Product)** — **KOL** (1–3 photos) + **Product** (1–5 photos) → **Prompt** → 1 `16:9` banner + 4 `1:1` square shots generated in parallel (**7 clean zero-crossing edges**; KOL + Product references connected to Prompt are automatically inherited by every downstream Generate node).
- **3D Video Promo Reel** — **KOL** + **Product** → **Prompt** → 3 generated shots → **3D Video** (`9:16` MP4).
- **Combine two images** — Combine two inputs into one image.
- **Cut out and place** — Remove background and place the subject into a new scene.
- **Blank** — Empty canvas.

### Canvas & Layout

- **3-zone editor topbar**:
  - **Left**: Back button, workflow title, save indicator.
  - **Center toolbar pill**: `Undo` / `Redo`, **Auto-layout** (3 clean columns, undoable via `Ctrl+Z` / `⌘Z`), **Fit view**, **MiniMap** toggle, plus quick-inspect **`Prompts`** (modal with per-prompt copy) and **`Gallery`** (full-run lightbox) buttons when a run has results.
  - **Right**: save folder picker, `…` menu, active run pill, and **Run**.
- **Compact Studio Dock (bottom floating bar)**: role-colored icons grouped into `KOL · Product · Image | Prompt · Generate · Cutout | Note` with hover tooltips.
- **Compact node cards & clean previews**: 3px role-colored top accent strips, inline `Prompt N` slot chip, friendly aspect chips (`Banner 16:9`, `Square 1:1`, etc.), and color-coded reference pills (`1 KOL`, `3 Product`). Opaque images fill cards edge-to-edge (`object-fit: cover`) — transparency checkerboards appear only for `Cutout` or transparent outputs. Clicking any output opens the **all-outputs Lightbox** so arrow keys cycle seamlessly across the Banner and all Squares.
- The **Generate** settings panel shows **Inherited from Prompt** references above any direct **Additional input images**.

### `Prompt` Node

- Type your product/concept brief directly inside the node card **or** in the right-hand settings panel.
- Pick **Number of prompts (`1`–`6`)** — adding or reducing the count automatically creates/prunes and wires `Generate` nodes (Slot 1 defaults to `16:9`, subsequent slots to `1:1`).
- Customize **Style & format instructions** or click **Reset default** to restore the built-in template.
- During a run, your vision/text model analyzes attached reference images and writes distinct, full-bleed English prompts aligned to each connected `Generate` node's exact aspect ratio (`TARGET OUTPUT SLOTS`).

### Clear, Reset & Undo Controls

Open the **`…` (More)** menu on the workflow editor topbar (every action supports **Undo `Ctrl+Z` / `⌘Z`**):

- **Clear inputs** — clears uploaded images and prompt text while keeping nodes, wiring, and settings.
- **Reset to Social Set** — restores the clean default Social Set graph (`KOL + Product → Prompt (5) → 1 Banner 16:9 + 4 Square 1:1`).
- **Clear canvas** — removes all nodes and edges to start fresh.
- **Export file…** / **Copy workflow** — exports as `.studio.json` (`wiseai-studio.workflow`).

Individual panels also provide quick **Clear** buttons on **Image** and **Product / concept brief**, plus **Reset default** on **Style & format instructions**.

## Video Studio (Light Editorial Motion + Stickman + Hybrid AI)

Focused 2-column **Light-Mode Editorial Motion** explainer video studio featuring an **expressive animated stickman narrator**, continuous motion, synced sound effects, and optional **Hybrid AI Illustration + Motion** — **1-click `Create Video`**:

- **Topbar**: project selector, **+** new video button, inline title input, delete button, status pill, **Download MP4** (once rendered), and a single primary **Create Video** action (`Ctrl+Enter` / `⌘Enter`).
- **Left composer (`360px`)**:
  - **Idea / Topic** textarea with 4 one-click starter chips (`Affiliate · Review sản phẩm`, `Giới thiệu Repo GitHub`, `Giải thích 1% = ×37`, `So sánh A vs B`). Paste any **GitHub repo URL** (e.g. `https://github.com/google-research/harness2`) and the script generator automatically fetches its description, stars, and `README.md` to ground the storyboard in real details.
  - **Visual Engine**: pure-code **3D Studio Motion** (`$0`, zero AI image generation cost, no GPU/WebGL driver overhead) — renders studio-lit 3D isometric scenes (`hook`, `architecture`, `steps`/`proof`, `compare`, `chart`, `example`) on a dedicated high-DPI Canvas (`#stage-canvas`, `dpr <= 1.5`) with softbox directional linear-gradient shading, specular rim highlights, contact shadows, continuous `smoothActive` / `easeSpring` / `easeOutQuint` motion (zero 1-frame snapping), beveled prisms, orbiting micro-cubes, and animated energy pulses — **zero text overlapping 3D art**.
  - **Quick Settings**: aspect ratio (`9:16`, `1:1`, `16:9`), **Voiceover (Cloud TTS)** HD MultilingualNeural selector plus broadcast-labeled **TTS API** MC/storytelling presets (`onyx` MC Trầm Ấm, `echo` MC Lịch sử/Tài liệu, `fable` Kể chuyện, `alloy`, `nova`, `coral`), **Preview** live audio button, **Voice API** shortcut button (opens the unified **API Provider Settings** modal straight on the **TTS** tab), **Background Music** (`Cinematic`, `Upbeat`, `Off`), and compact **MP3** upload button.
  - **Collapsible Advanced settings**: duration (`15s` / `30s` / `45s` / `60s`, default `45s` fast-paced 8-scene documentary mode; 6-scene mode below `30s`), frame rate (`30 fps` default for silky motion, `24 fps` optional fast draft), voice speed (`1.0×` default natural MC cadence / `1.06×` / `1.12×`), output folder picker, and runtime status badges (`Chromium`, `FFmpeg`, `TTS`).
  - Sticky footer: primary **Create Video** (chains script → 3D Studio Motion build → broadcast-mastered voiceover + SFX + BGM → MP4) and secondary **Script only** (drafts script and opens the **Storyboard** tab).
- **Light 3D Studio + Stickman Engine**: clean 3-zone `#faf9f6` warm alabaster layout with **no top timeline bar and no bottom subtitles**, dedicated studio-lit 3D Viewport, soft pastel ambient glows, subtle 44px grid, floating sparkles, clean chart unit formatting, and a dedicated **animated Stickman narrator** dock (`shock`, `point`, `compare`, `think`, `celebrate`, `wave` poses with blinking, talking mouth, hop-in entrance & props) that never overlaps 3D scenes or text. Includes broadcast MC vocal mastering (warm chest EQ at `145 Hz`, presence boost, gentle de-ess, compression), warm cinematic documentary underscore, automatic FFmpeg silence trimming, and synced FFmpeg SFX (`impact`, `whoosh`, `pop`, `tick`, `chime`, `ding`).
- **Right stage (4 tabs)**:
  - **Video** — rendered MP4 player (selected automatically when finished).
  - **Preview** — interactive live iframe with Play/Pause, timeline scrubber, and scene jump chips.
  - **Storyboard** — editable scene cards with `layout` badges (`Title`, `Caption`, `Voiceover`), **+ Add scene**, and **Apply & Render**.
  - **Code** — editable `scene.js` with **Save & Reload**.
  - Live step progress banner (`1/3 Writing MC script…` → `2/3 Building 3D Studio Motion…` → `3/3 Rendering MP4…`) and inline error banner.

## Activity & Run View

- **Activity** shows active and recent runs with live progress (e.g. `Planning prompts…` during `Prompt`, image counts excluding non-image steps).
- Click **Clear finished** on the **Recent** header to remove all completed/failed/canceled runs at once without interrupting active runs.
- In a workflow **Run View**, click **View prompts** in the topbar (or click the **Prompt** node) to inspect and copy all generated prompts.

## Library

Browse `./outputs` and any additional folders on disk, inspect PNG metadata, download, send an image back to **Create**, or soft-delete into the 30-day trash.

## Keyboard Shortcuts

- `Ctrl+Enter` / `⌘Enter` — Run Create or current workflow
- `Ctrl+Z` / `⌘Z` — Undo in Workflow Editor
- `Ctrl+Y` / `⇧⌘Z` — Redo in Workflow Editor
- `Ctrl+D` / `⌘D` — Duplicate selected nodes
- `Ctrl+A` / `⌘A` — Select all nodes
- `Delete` / `Backspace` — Delete selected nodes or edges
- `Space + Drag` — Pan canvas
