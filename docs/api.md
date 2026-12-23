# API reference

This reference follows the routes in `backend/app/api.py` and types in `frontend/src/lib/api.ts`. The browser calls the local API at `http://127.0.0.1:4747/api`; CKEY provider calls are made server-side and are documented in [Provider: CKEY](provider-ckey.md).

## Conventions and security

- JSON is used unless a route says multipart, binary or SSE. Error bodies use `{"error": "A readable message"}`.
- Validation failures return HTTP 422; rejected/invalid application operations generally return 400; missing resources 404; disallowed paths 403; upstream CKEY failures 502.
- File routes require absolute paths in the user's home folder or explicitly configured `STUDIO_ALLOWED_ROOTS` (Compose configures the project root). Hidden paths and `~/Library` are refused. Compose mounts only the home folder; other host volumes are not mounted. The app's own data path is separately allowed.
- Docker serves the UI/API on loopback. `Host` must be `127.0.0.1`, `localhost` or `::1`; cross-site state-changing requests are blocked.
- The CKEY bearer key is never accepted from a browser body. Generation and prompt-improvement calls send prompts and selected images to CKEY and may incur charges.

## Provider endpoints used by the backend

| Operation | CKEY route | Payload |
|---|---|---|
| Text-to-image | `POST /images/generations` | JSON, model + prompt + size + quality + count + output/background options |
| Image-to-image/background removal | `POST /images/edits` | Multipart form, with file field `image` |
| Improve/Auto-improve | `POST /chat/completions` | Messages; image-aware requests add `image_url` content parts |

The base URL and model IDs are configurable; see [CKEY provider contract](provider-ckey.md). A successful text call does not establish access to image models. A selected model must support the requested route and fields. Multi-image edit is refused unless `CKEY_IMAGE_EDIT_MULTI_IMAGE=true` and repeated multipart fields are supported by that model. Image-aware Enhance sends up to 10 image URL parts to chat; the edit endpoint's multi-image guard does not limit Enhance.

## Status and settings

| Method | Path | Body/query | Success response |
|---|---|---|---|
| `GET` | `/api/status` | — | `{"provider":{"configured":true,"imageModel":"…","imageEditModel":"…","textModel":"…"},"defaultFolder":"…"}` |
| `GET` | `/api/settings` | — | `{"defaultFolder":"…"}` |
| `PUT` | `/api/settings` | `{"defaultFolder":"/project/outputs"}` | Same folder; rejects any path other than the configured default output folder |

Status does not call CKEY; it only reports whether a key is configured.

## Create, edit and Improve

| Method | Path | Request | Success response |
|---|---|---|---|
| `POST` | `/api/create` | `CreateRequest` below | `{"runId":"…","folder":"<dated-run-folder>"}` |
| `POST` | `/api/campaign` | `CreateRequest` plus `productText` | `{"runId":"…","folder":"<dated-run-folder>"}` |
| `POST` | `/api/remove-background` | `{"asset":"<asset-id>","folder":null,"quality":"standard"}` | `{"runId":"…","folder":"<dated-run-folder>"}` |
| `POST` | `/api/enhance` | `{"prompt":"…","images":["<asset-id>"]}` | `{"prompt":"…"}` |
| `POST` | `/api/social-copy` | `{ "productText":"…", "platform":"facebook", "folder":null }` | `{ "text":"…", "folder":"…", "file":"…/product-copy.txt" }` |

`/api/campaign` first asks CKEY for a validated SEO/article and five-shot prompt plan, then persists one graph run: one 1920×1080 banner, four 1080×1080 square Generate nodes in sequence, and a final file-writing Caption node. The planner sends text only, not image bytes. `content.md` contains the SEO title/meta/keywords, article, and relative Markdown links; `images.json` records each shot. All outputs share one dated run folder. Campaigns accept at most eight source images so the sequence can also pass a banner and previous square as consistency references. Aspect, size, count and transparency supplied to this route are overridden by the fixed campaign formats; quality and avoid are retained. Every campaign loads all reviewed `data/content-profiles/*.profile.md` profiles. `/api/social-copy` remains an independent legacy endpoint. Review the crawl-derived article before publishing. These CKEY operations may incur charges. A provider content-filter, quota, key or model-access failure is reported as HTTP 502 with a readable `error` string.

### CreateRequest

| Field | Type / limit | Default | Meaning |
|---|---|---|---|
| `prompt` | string, 1–32,000 chars | required | Prompt text |
| `images` | list of asset IDs, at most 10 | `[]` | Ordered edit inputs; more than one is rejected by default unless multi-image support is explicitly enabled |
| `aspect` | `auto`, `1:1`, `4:3`, `3:4`, `3:2`, `2:3`, `16:9`, `9:16` | `auto` | Output composition |
| `size` | `1k`, `2k` | `1k` | Mapped to output pixel dimensions (exact sizes depend on aspect) |
| `quality` | `fast`, `standard`, `best` | `standard` | Maps to provider `low`, `medium`, `high` |
| `count` | integer 1–4 | `1` | Variations (`n`) |
| `transparent` | boolean | `false` | Requests transparent PNG background |
| `avoid` | string up to 4,000 chars | `""` | Appended as natural-language `Avoid:` prompt text |
| `folder` | absolute path or `null` | `null` | Base save destination; null uses project `outputs/`. New runs save under `YYYY-MM-DD/run-HH-MM-SS-microseconds-id/` below this folder |

Legacy local-engine controls (seed, CFG, steps, sampler and scheduler) are not used. `/api/campaign` accepts the same generation fields plus required `productText` (1–32,000 chars); it applies fixed banner/square framing instead of the caller's aspect, size, count or transparency fields.

## Runs

| Method | Path | Request | Success response |
|---|---|---|---|
| `GET` | `/api/runs` | `limit` query, clamped 1–500, default 60 | Run summaries, newest first |
| `GET` | `/api/runs/{runId}` | — | Run summary, graph, folder, per-node states and outputs |
| `POST` | `/api/runs/{runId}/cancel` | — | `204`; cancels local work if possible |
| `POST` | `/api/runs/{runId}/retry` | `{"fresh":false}` (body optional) | `{"runId":"…"}`; false reuses completed nodes, true reruns them |
| `DELETE` | `/api/runs/{runId}` | — | `204`; removes run history, saved image files remain |

Run states: `queued`, `running`, `done`, `failed`, `canceled`. Node states additionally include `waiting` and `skipped`. Image progress is indeterminate until provider output arrives. Canceling local work may not cancel upstream CKEY work or charges.

## Social concepts

Social concepts are local reusable campaign briefs and image-prompt templates. They do not contain uploaded image bytes.

| Method | Path | Request | Success response |
|---|---|---|---|
| `GET` | `/api/social-concepts` | — | Concepts ordered by most recently updated |
| `POST` | `/api/social-concepts` | `{name, platform, brief, promptTemplate, settings}` | Saved concept |
| `GET` | `/api/social-concepts/{id}` | — | Concept or 404 |
| `PUT` | `/api/social-concepts/{id}` | Same fields as POST | Updated concept |
| `DELETE` | `/api/social-concepts/{id}` | — | `204` or 404 |

Platforms: `instagram`, `facebook`, `linkedin`, `x`, `tiktok`, `general`. A saved `settings` value preserves the chosen generation settings. Prompt templates are rendered in the browser with `{product}`, `{concept}` and `{brief}` placeholders. Reference image assets remain in the existing assets system and are not copied into concept records.

## Workflows

| Method | Path | Request | Success response |
|---|---|---|---|
The workflow canvas currently executes image-oriented graph nodes (`image`, `generate`, `removeBackground`, `note`). Social Studio concepts are saved separately and their rendered prompts can be copied into these workflows.

| `GET` | `/api/workflows` | — | Workflow summaries and latest-run info |
| `POST` | `/api/workflows` | `{"name":null,"graph":null,"folder":null,"starter":"blank"}`; starter also accepts `social` | Workflow |
| `GET` | `/api/workflows/{workflowId}` | — | Workflow and graph |
| `PUT` | `/api/workflows/{workflowId}` | Any subset of `name`, `graph`, `folder` | Updated workflow |
| `DELETE` | `/api/workflows/{workflowId}` | — | `204` |
| `POST` | `/api/workflows/{workflowId}/duplicate` | — | Duplicated workflow |
| `POST` | `/api/workflows/{workflowId}/run` | — | `{"runId":"…","folder":"<dated-run-folder>"}` |
| `GET` | `/api/workflows/{workflowId}/export` | — | Workflow JSON with `assets` path map |
| `POST` | `/api/workflows/import` | Exported workflow JSON | Imported workflow |

A graph is `{"nodes":[...],"edges":[...]}`. Nodes carry `id`, `type`, `position`, `data`; types are `image`, `generate`, `removeBackground`, `caption`, `text` (Product information), and `note`. Product information nodes are text inputs that can connect to Generate nodes; notes are annotations only. Cycles are rejected. Export files reference local image paths; they do not embed image bytes.

## Assets and file browsing

| Method | Path | Request | Success response |
|---|---|---|---|
| `POST` | `/api/assets/upload` | Multipart field `files` (repeatable); optional `meta` JSON object | Asset array; identical files deduplicated |
| `POST` | `/api/assets/from-path` | `{"path":"/absolute/image.png"}` | Asset |
| `GET` | `/api/assets/{assetId}` | — | Asset metadata and local URLs |
| `GET` | `/api/fs` | optional `path` query | Current path, parent, breadcrumbs, directories, places |
| `POST` | `/api/fs/folder` | `{"parent":"/path","name":"folder"}` | `{"path":"/path/folder"}` |

Asset shape: `id`, `name`, `path`, `url`, `thumb`, `width`, `height`, `hasAlpha`. Supported uploads: PNG, JPEG, WebP, GIF, BMP, TIFF, HEIC and HEIF. HEIC is normalized locally for display.

## Folders and images

| Method | Path | Request | Success response |
|---|---|---|---|
| `GET` | `/api/folders` | — | Saved folder array |
| `POST` | `/api/folders` | `{"path":"/absolute/folder","pinned":false}` | Saved folder |
| `PATCH` | `/api/folders/{folderId}` | `{"pinned":true,"name":"optional"}` | Updated folder |
| `DELETE` | `/api/folders/{folderId}` | — | `204`; forgets bookmark only, disk content remains |
| `GET` | `/api/folders/images` | `path`, optional `offset` (default 0), `limit` (default 120, max 500) | `{"items":[...],"total":n}` |
| `GET` | `/api/file` | `path` query | Local image bytes |
| `GET` | `/api/thumb` | `path` query | WebP thumbnail |
| `GET` | `/api/files/info` | `path` query | File dimensions, bytes, mtime and metadata |
| `POST` | `/api/files/trash` | `{"path":"/absolute/image.png"}` | `{"id":"…"}`; retained 30 days |
| `POST` | `/api/files/restore` | `{"id":"…"}` | `{"path":"/restored/image.png"}` |

## Live events

`GET /api/events` is an SSE stream (`text/event-stream`). Named events:

| Event | Data |
|---|---|
| `run` | Run summary after create, update or completion |
| `node` | `runId`, `nodeId`, status/progress/error/outputs |
| `folder` | `{"path":"/folder"}` after saved image changes |

The stream sends keep-alive comments. EventSource reconnects automatically; the frontend also refetches status/runs after reconnect.
