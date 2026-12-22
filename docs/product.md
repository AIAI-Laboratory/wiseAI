# Product guide

Image Studio has four screens: **Create**, **Workflows**, **Activity** and **Library**.

## Create

Type a prompt and press **Generate** (⌘↵, or Ctrl+Enter). Results appear in Recent and are saved to the selected folder.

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

### Saving and Recent

**Saving to** shows the project `outputs/` folder. Generated images are saved inside this project by default. The app's default-save setting is fixed to project outputs; Library can still browse other allowed folders. Recent shows recent Create runs. Results retain prompt and settings in PNG metadata.

## Workflows

A workflow is a graph of steps on a canvas. Connect **Image**, **Generate** and **Remove background** nodes; add **Note** nodes for annotations. The canvas rejects cycles. Generate nodes run after all incoming inputs finish, and can use Auto-improve.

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
