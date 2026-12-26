# Product Guide

WiseAI Studio features an **Antigravity-inspired** UI with four main screens in the left rail plus the **API** provider settings button at the bottom.

## API Settings Modal

Click **API** on the left rail to configure any AI provider:

- **Provider mode**: `Auto / OpenAI-compatible`, `OpenAI`, `Gemini`, `OpenRouter`, `Azure`, or `Custom OpenAI`.
- **API Base URL & API Key**: Enter your gateway URL and key (with eye toggle). Saved keys are masked as `sk-•••xxxx`.
- **Load models**: Automatically fetches and categorizes image and text/vision models from your provider with searchable dropdowns.
- **Models**: Pick an **Image model**, optional **Edit model** (leave blank to use vision-grounded `/images/generations` for everything), and **Text / Prompt-improve model**.
- **Parallel tasks**: Choose how many images (`2` / `4` / `6` / `8` / `10`, default `6`) generate simultaneously across workflow nodes and `×2`–`×4` variations. Text/LLM calls run on a separate pool so they never block behind image generation.
- **Test text / Test image**: Verify live connectivity before saving.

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
- **Note** (`note`) — sticky note on the canvas.

### Starter Templates

- **Social Campaign (KOL + Product)** — **KOL** (1–3 photos) + **Product** (1–5 photos) → **Prompt** → 1 `16:9` banner + 4 `1:1` square shots generated in parallel (**7 clean zero-crossing edges**; KOL + Product references connected to Prompt are automatically inherited by every downstream Generate node).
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
