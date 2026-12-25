# Product guide

Image Studio has three screens: **Create**, **Activity** and **Library**.

## Create

Type a prompt and press **Generate** (⌘↵, or Ctrl+Enter). Results appear in Recent and are saved in a new per-run folder under the selected save location, organized as `YYYY-MM-DD/HH-MM-SS-microseconds-short-title-id` (for example, `2026-12-24/11-30-02-113365-bikini-peinn-phoi-khoen-Co3b9IPdCp84`). Campaign folders use the SEO title; Create and Remove background use a shortened prompt or source filename. Existing run folders are not moved. Generated image prompts now include a structured default capture profile (`iPhone 17 Pro`, `24mm`, and the selected aspect ratio), with raw, high-contrast iPhone styling and direct flash by default. Explicit user camera, style, lighting and framing instructions take precedence; the metadata follows the user's subject and does not invent a location or extra props.

### Edit and combine images

Attach up to 10 images by dropping them on the page, pasting, using the image button or choosing an existing result. Images are numbered in order; prompts can refer to them as “image 1”, “image 2”, and so on. Improve sends attached images as visual context. For image generation, Image Studio locally combines multiple input images into one reference grid before sending a single image to CKEY; it does not depend on multi-image fields in the provider API.

**Mark an area** draws marks into an input image so the model can see the requested region. The original file remains unchanged. **Remove background** asks the image API for a transparent PNG of the first input. Both image edit and background removal require the configured CKEY model to support `/images/edits`; this route is not yet live-verified for the current model.

### Automatic KOL reference

When no bundled KOL master reference is attached explicitly, Create and Campaign automatically add a local KOL reference when available and there is room within the input limit. The female KOL is the default; the male KOL is selected only when the product is clearly designed or marketed for men. Multi-image Create and Campaign use their existing product-aware planning request to choose. A single-image banner/poster request uses that planning call too; an ambiguous ordinary single-image request with product references may use one additional CKEY text/vision classification request. User-attached bundled KOL references take precedence. Across shots, face identity and clarity take priority; body proportions are secondary continuity. Keep clothing, accessories and backgrounds simple unless explicitly requested or necessary, and subordinate them to the face. Explicit user instructions and requested full-body or product-hero framing still take precedence. If local reference assets are absent or unreadable, generation continues without a KOL.

The KOL and product references are combined locally into the same single reference grid. Product images are the source of truth for packaging when their details conflict with the written concept; the concept, style, lighting and composition still come from the user's prompt. This gives the image model a shared identity cue, but does not guarantee identity consistency; nested reference sheets or many product references can reduce fidelity. Image edits still require the configured CKEY model to support `/images/edits`, which has not been live-verified for the current model. On explicit 404/405 edit-route failures, the backend can try a vision-grounded text-to-image fallback; this adds CKEY calls and cannot guarantee visual identity. Prompt/classification and image calls may incur CKEY charges.

### Options

| Option | Choices |
|---|---|
| Aspect ratio | 1:1, 4:3, 3:4, 4:5, 3:2, 2:3, 16:9, 9:16; **Match image 1** when an image is attached |
| Size | Fixed to 1K for new Create requests |
| Variations | ×1 to ×5; defaults to ×5 |

New edits automatically use **Match image 1** when an input image is attached, unless a different aspect ratio is explicitly chosen. New Create runs default to five 1K images (adjustable from one to five). For multiple images, the app asks CKEY's text model for distinct image prompts, then runs independent image requests concurrently (at most two CKEY HTTP requests in flight). At ×5, outputs are one 16:9 banner and four 1:1 squares; the aspect control shows this fixed set. Batch and campaign image filenames sort in shot order: `00_banner_...`, then `01_...` through `04_...`; previously generated files are not renamed. For a single banner/poster, Auto honors one unambiguous supported aspect ratio named in the prompt (for example, 4:5); if none or multiple ratios are named, Auto remains unchanged. An explicit aspect control takes precedence. The banner always receives copy: explicit user copy is extracted and kept verbatim (without surrounding square brackets); if none is supplied, the planner writes concise Vietnamese copy using only known product facts. The other four shots forbid added text and retain only text already on packaging. A single prompt recognized as a banner/poster gets the same copy-planning treatment. Validated banner copy is composited locally after CKEY returns a text-free background, so the model no longer has to draw or spell the headline. The image model can still add stray text elsewhere, vary packaging lettering or small garment details, and should be reviewed before publishing. Planning adds a text request and may incur provider charges. New Create and Remove background requests use Standard quality (`medium`). Transparent-background and Avoid controls are not exposed in Create; Remove background remains available as a separate action. The CKEY image API does not expose the old local sampler, scheduler, seed or guidance controls; those controls were removed. The selected aspect maps to a custom API output size at the fixed 1K level. For an unusual source aspect ratio, Match image 1 may use the API's automatic size.

### Improve a prompt

**Improve** uses the configured CKEY text model through Chat Completions. If images are attached, they are included as visual context. The service returns a rewritten prompt; it no longer selects an aspect ratio. Auto-improve uses the same text model before image generation.

### Campaign content

On Create, paste raw product information and press **Run campaign** once. CKEY first plans SEO metadata/article copy, chooses one KOL, extracts or generates banner copy, and creates five distinct shot-specific prompts, filling supported template tags from the raw content. Attached product images are authoritative for packaging if their contents conflict with the written concept; the prompt still controls concept and style. Then five images are generated in parallel in one run folder: one 1920×1080 banner whose prompt includes copy, and four 1080×1080 squares whose prompts forbid added text. Each shot uses the original product references plus the same selected KOL reference and its own camera angle/composition prompt; generated shots do not wait for or use one another. This reduces waiting time, while visual consistency relies on shared references and prompts rather than previous outputs. Without product information, the same button remains the normal image-only **Generate** action. Campaign prompts ignore user-supplied dimensions/counts because the app fixes the output set. The folder contains all five images, `content.md` for the website article, `social.md` with one reusable social post and a separate pinned-comment link, and an `images.json` shot manifest. The website file uses SEO front matter, then embeds the banner before the article and four supporting images after it. The social file contains one reusable NguyenWise post, a separate pinned-comment link, and references to the full image set. Both files identify campaign visuals as AI-generated illustrations, not product photos. Use the official product URL supplied in the source; replace it with a verified affiliate-tracking URL before publishing if commission tracking is required. The default Vietnamese plain-language SEO profile is kept in `data/content-profiles/`; reviewed `*.profile.md` files there are loaded on each campaign and can be added without rebuilding the Docker app. Treat raw crawl text and generated article as unverified; review before publishing. CKEY requests may incur charges.

### Saving and Recent

**Saving to** selects the base folder; each new run gets a unique date/time subfolder beneath it. All app timestamps and run-folder names use Vietnam time (Asia/Ho_Chi_Minh, UTC+7), regardless of the browser or host timezone. Generated images stay inside the project `outputs/` by default. The app's default-save setting is fixed to project outputs; Library can still browse other allowed folders. Recent shows image, campaign and background-removal runs. Results retain prompt and settings in PNG metadata. Deleting a generated result from Create permanently deletes its generated images and campaign files (`content.md`, `social.md` and `images.json`); empty run/date folders are removed. Input/reference images are kept. Deleting a standalone Library image still moves that file to Trash for 30 days.

## Activity

Activity lists Create, Campaign and Remove background runs. API generation progress is indeterminate until a result is returned; there is no sampler-step preview. Runs continue while the browser is closed as long as the local app is running.

- **Cancel** cancels an active local request where possible.
- **Retry** starts a new run and reuses completed nodes with files still available.
- **Run again** starts the saved graph from scratch.
- Removing a completed run from Activity moves its generated images and campaign files (`content.md`, `social.md` and `images.json`) to app Trash; original input images are kept. Undo restores the moved files from the confirmation toast.

## Library

Library scans selected folders recursively, including nested date/run folders under `outputs/`. It re-syncs after app deletions and when the window returns from Finder. Add a folder from the local file browser, pin it, or set it as the default save location. **Remove from Library** removes only the saved listing; the folder and its images stay on disk. If the selected folder is removed, Library switches to another saved folder or an empty state instead of continuing to scan the removed path. The lightbox shows image dimensions, prompt, quality, model and relevant metadata. Deleting an image moves it to the app's trash for 30 days; Undo restores it. The default save folder is the project's `outputs/`; the app's fixed default cannot be changed to a different location.

## Provider indicator

The status dot shows whether the app is connected and whether `CKEY_API_KEY` is configured. It does not make a paid health-check request. The popover shows configured model IDs and reminds users that prompts and reference images are sent to CKEY and API usage may incur charges.

## Keyboard shortcuts

| Where | Keys | Action |
|---|---|---|
| Create | ⌘↵ | Generate or run a campaign |
| Create | ⌘V | Paste images |
| Lightbox | ← and → | Previous and next image |
| Anywhere | Esc | Close a menu, dialog or lightbox |
