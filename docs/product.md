# Product guide

Image Studio has three screens: **Create**, **Activity** and **Library**.

## Create

Type a prompt and press **Generate** (⌘↵, or Ctrl+Enter). Results appear in Recent and are saved in a new per-run folder under the selected save location, organized as `YYYY-MM-DD/run-HH-MM-SS-microseconds-id`. The same dated per-run folder behavior applies to Campaign and Remove background runs; existing files are not moved.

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

**Improve** uses the configured CKEY text model through Chat Completions. If images are attached, they are included as visual context. The service returns a rewritten prompt; it no longer selects an aspect ratio. Auto-improve uses the same text model before image generation.

### Campaign content

On Create, paste raw product information and press **Run campaign** once. CKEY first plans SEO metadata/article copy and five shot-specific prompts, filling supported template tags from the raw content. Then five images are generated sequentially in one run folder: one 1920×1080 banner and four 1080×1080 squares. Later shots use the same source references, banner and previous square to help preserve product/model identity while varying camera angle. Without product information, the same button remains the normal image-only **Generate** action. Campaign prompts ignore user-supplied dimensions/counts because the app fixes the output set. The folder contains all images, `content.md` with SEO fields and relative image references, and an `images.json` shot manifest. The default Vietnamese plain-language SEO profile is kept in `data/content-profiles/`; reviewed `*.profile.md` files there are loaded on each campaign and can be added without rebuilding the Docker app. Treat raw crawl text and generated article as unverified; review before publishing. CKEY requests may incur charges.

### Saving and Recent

**Saving to** selects the base folder; each new run gets a unique date/time subfolder beneath it. All app timestamps and run-folder names use Vietnam time (Asia/Ho_Chi_Minh, UTC+7), regardless of the browser or host timezone. Generated images stay inside the project `outputs/` by default. The app's default-save setting is fixed to project outputs; Library can still browse other allowed folders. Recent shows image, campaign and background-removal runs. Results retain prompt and settings in PNG metadata.

## Activity

Activity lists Create, Campaign and Remove background runs. API generation progress is indeterminate until a result is returned; there is no sampler-step preview. Runs continue while the browser is closed as long as the local app is running.

- **Cancel** cancels an active local request where possible.
- **Retry** starts a new run and reuses completed nodes with files still available.
- **Run again** starts the saved graph from scratch.
- Removing a completed run from Activity also moves its generated images to app Trash; original input images are kept. Undo is available in the confirmation toast.

## Library

Library scans selected folders recursively, including nested date/run folders under `outputs/`. It re-syncs after app deletions and when the window returns from Finder. Add a folder from the local file browser, pin it, or set it as the default save location. The lightbox shows image dimensions, prompt, quality, model and relevant metadata. Deleting an image moves it to the app's trash for 30 days; Undo restores it. The default save folder is the project's `outputs/`; the app's fixed default cannot be changed to a different location.

## Provider indicator

The status dot shows whether the app is connected and whether `CKEY_API_KEY` is configured. It does not make a paid health-check request. The popover shows configured model IDs and reminds users that prompts and reference images are sent to CKEY and API usage may incur charges.

## Keyboard shortcuts

| Where | Keys | Action |
|---|---|---|
| Create | ⌘↵ | Generate or run a campaign |
| Create | ⌘V | Paste images |
| Lightbox | ← and → | Previous and next image |
| Anywhere | Esc | Close a menu, dialog or lightbox |
