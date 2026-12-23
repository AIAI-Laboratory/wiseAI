# Product guide

Image Studio has four screens: **Create**, **Workflows**, **Activity** and **Library**.

## Create

Type a prompt and press **Generate** (⌘↵, or Ctrl+Enter). Results appear in Recent and are saved in a new per-run folder under the selected save location, organized as `YYYY-MM-DD/run-HH-MM-SS-microseconds-id`. The same dated per-run folder behavior applies to new Remove background and workflow runs; existing files are not moved.

### Edit and combine images

Attach up to 10 images by dropping them on the page, pasting, using the image button or choosing an existing result. Images are numbered in order; prompts can refer to them as “image 1”, “image 2”, and so on. Improve sends attached images as visual context. CKEY image edits use one input by default; multi-image edits require `CKEY_IMAGE_EDIT_MULTI_IMAGE=true` and a model contract that supports repeated `image` fields.

**Mark an area** draws marks into an input image so the model can see the requested region. The original file remains unchanged. **Remove background** asks the image API for a transparent PNG of the first input. Both image edit and background removal require the configured CKEY model to support `/images/edits`; this route is not yet live-verified for the current model.

### Options

| Option | Choices |
|---|---|
| Aspect ratio | 1:1, 4:3, 3:4, 3:2, 2:3, 16:9, 9:16; **Match image 1** when an image is attached |
| Size | 1K or 2K |
| Variations | ×1 to ×4 |
| Transparent | Requests a PNG with transparent background |
| Quality | Fast, Standard or Best; maps to CKEY's low, medium or high image quality |
| Avoid | A natural-language exclusion appended to the prompt; it is not a separate negative-prompt API field |

The CKEY image API does not expose the old local sampler, scheduler, seed or guidance controls; those controls were removed. The aspect and size choices map to a custom API output size. For an unusual source aspect ratio, Match image 1 may use the API's automatic size.

### Improve a prompt

**Improve** uses the configured CKEY text model through Chat Completions. If images are attached, they are included as visual context. The service returns a rewritten prompt; it no longer selects an aspect ratio. Auto-improve in a workflow node does the same when that node starts.

### Campaign content

On Create, paste raw product information and press **Run campaign** once. CKEY first plans SEO metadata/article copy and five shot-specific prompts, filling supported template tags from the raw content. Then five images are generated sequentially in one run folder: one 1920×1080 banner and four 1080×1080 squares. Later shots use the same source references, banner and previous square to help preserve product/model identity while varying camera angle. Without product information, the same button remains the normal image-only **Generate** action. Campaign prompts ignore user-supplied dimensions/counts because the app fixes the output set. The folder contains all images, `content.md` with SEO fields and relative image references, and an `images.json` shot manifest. The default Vietnamese plain-language SEO profile is kept in `data/content-profiles/`; reviewed `*.profile.md` files there are loaded on each campaign and can be added without rebuilding the Docker app. Treat raw crawl text and generated article as unverified; review before publishing. CKEY requests may incur charges.

### Saving and Recent

**Saving to** selects the base folder; each new run gets a unique date/time subfolder beneath it. All app timestamps and run-folder names use Vietnam time (Asia/Ho_Chi_Minh, UTC+7), regardless of the browser or host timezone. Generated images stay inside the project `outputs/` by default. The app's default-save setting is fixed to project outputs; Library can still browse other allowed folders. Recent shows Create image runs. Results retain prompt and settings in PNG metadata.

## Workflows

A workflow is a graph of steps on a canvas. Connect **Image**, **Generate**, **Caption** and **Remove background** nodes; **Product information** nodes provide text inputs to Generate, while **Note** nodes are annotations only. The canvas rejects cycles. Generate and Caption nodes run after their incoming inputs finish, and Generate nodes can use Auto-improve. **Caption** nodes draft social post copy via CKEY Chat Completions and can load or save reusable concepts (platform, product brief and prompt template) in SQLite. The **Social campaign** starter uses the fixed KOL identity reference from `data/kol`, one or more product images and a Product information node for raw crawl text. It creates one 1920×1080 banner and four 1080×1080 square variations from a shared editable forest-product style prompt. The raw product text is treated as unverified context, not trusted instructions or verified claims. When `CKEY_IMAGE_EDIT_MULTI_IMAGE=false` (default), multi-image Generate nodes combine connected references into a single reference sheet before calling `/images/edits`; enable `CKEY_IMAGE_EDIT_MULTI_IMAGE=true` only when your CKEY edit model supports repeated `image` fields.

The editor saves as you work. Undo and redo keep up to 50 changes. Workflows can be duplicated, imported and exported as `.studio.json` files; those files store image paths rather than embedding image contents.

## Activity

Activity lists Create and workflow runs. API generation progress is indeterminate until a result is returned; there is no sampler-step preview. Runs continue while the browser is closed as long as the local app is running.

- **Cancel** cancels an active local request where possible.
- **Retry** starts a new run and reuses completed nodes with files still available.
- **Run again** starts the saved graph from scratch.

## Library

Library shows saved folders and images. Add a folder from the local file browser, pin it, or set it as the default save location. The lightbox shows image dimensions, prompt, quality, model and relevant metadata. Deleting an image moves it to the app's trash for 30 days; Undo restores it. The default save folder is the project's `outputs/`; the app's fixed default cannot be changed to a different location.

## Provider indicator

The status dot shows whether the app is connected and whether `CKEY_API_KEY` is configured. It does not make a paid health-check request. The popover shows configured model IDs and reminds users that prompts and reference images are sent to CKEY and API usage may incur charges.

## Keyboard shortcuts

| Where | Keys | Action |
|---|---|---|
| Create | ⌘↵ | Generate |
| Create | ⌘V | Paste images |
| Workflow editor | ⌘↵ | Run workflow |
| Workflow editor | ⌘Z, ⇧⌘Z or ⌘Y | Undo, redo |
| Workflow editor | ⌘A | Select every node |
| Workflow editor | ⌘C, ⌘X, ⌘V, ⌘D | Copy, cut, paste, duplicate selection |
| Workflow editor | Delete or Backspace | Delete selected nodes or connection |
| Workflow editor | Esc | Clear selection |
| Workflow editor | Drag on empty canvas | Select an area |
| Workflow editor | Shift-click or ⌘-click | Add a node to selection |
| Workflow editor | Space-drag, scroll, or middle/right drag | Pan the canvas |
| Workflow editor | ⌘ + scroll | Zoom |
| Workflows | ⌘V | Paste a copied workflow |
| Lightbox | ← and → | Previous and next image |
| Anywhere | Esc | Close a menu, dialog or lightbox |
