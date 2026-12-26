# HTTP API Reference

Base URL: **`http://127.0.0.1:8989/api`**

Request and response types match `backend/app/api.py` and `frontend/src/lib/api.ts`.

## Status & Provider Settings

| Method | Route | Description |
|---|---|---|
| `GET` | `/api/status` | Returns masked `provider` status and `defaultFolder`. |
| `GET` | `/api/settings` | Same as `/api/status`. |
| `PUT` | `/api/settings` | Updates `defaultFolder` and/or `provider` (`providerMode`, `apiBase`, `apiKey`, `clearApiKey`, `imageModel`, `imageEditModel`, `textModel`, `multiImageEdit`). Omitting `apiKey` preserves the stored key; setting `clearApiKey: true` clears it back to `.env`. |
| `POST` | `/api/provider/models` | Queries the provider's `/models` (with `/v1/models` fallback) using saved settings or request overrides (`providerMode`, `apiBase`, `apiKey`). Returns `{ endpoint, total, imageModels, textModels, allModels }`. |
| `POST` | `/api/provider/test` | Runs a live connectivity check for `kind: "text" \| "image"`. |

## Quick Create & Prompt Enhance

| Method | Route | Description |
|---|---|---|
| `POST` | `/api/create` | Starts a single-node generation run (`prompt`, `images`, `aspect`, `size`, `quality`, `count`, `transparent`, `avoid`, `autoImprove`, `folder`). Returns `{ runId }`. |
| `POST` | `/api/remove-background` | Starts a transparent cut-out run for `asset`. Returns `{ runId }`. |
| `POST` | `/api/enhance` | Enhances `prompt` (with optional reference `images`) using the configured vision/text model. Returns `{ prompt }`. |

## Workflows

Node types: `kol` (**KOL Reference**, 1–3 photos), `product` (**Product Reference**, 1–5 photos), `image` (**Reference Image**), `promptPlan` (**Prompt Engine**), `generate` (**Image Generator**), `removeBackground` (**Cutout**), `video3d` (**3D Video**), `note` (**Note**).

Starter keys for `POST /api/workflows`: `social_set` (**Social Campaign · KOL + Product**, 1 Banner `16:9` + 4 Square `1:1`), `video_3d` (**3D Video Promo Reel**), `combine`, `cutout`, `blank`.

| Method | Route | Description |
|---|---|---|
| `GET` | `/api/workflows` | Lists saved workflows with node count, cover thumbnail, and last run summary. |
| `POST` | `/api/workflows` | Creates a workflow from `starter` or an explicit `graph`. |
| `GET` | `/api/workflows/{id}` | Returns the full workflow (`id`, `name`, `graph`, `folder`, `createdAt`, `updatedAt`). |
| `PUT` / `PATCH` | `/api/workflows/{id}` | Updates `name`, `graph`, and/or `folder`. Both `PUT` and `PATCH` are accepted. |
| `DELETE` | `/api/workflows/{id}` | Deletes the workflow (`204`). |
| `POST` | `/api/workflows/{id}/duplicate` | Duplicates the workflow. |
| `GET` | `/api/workflows/{id}/export` | Exports JSON with `"format": "wiseai-studio.workflow"`, `version: 1`, `name`, `graph`, `folder`, `assets`. |
| `POST` | `/api/workflows/import` | Imports a workflow export (accepts both `"wiseai-studio.workflow"` and legacy `"image-studio.workflow"`). |
| `POST` | `/api/workflows/{id}/run` | Validates slots/inputs and starts a workflow run. Returns `{ runId }`, or `400` if any `Generate` node references a `Prompt N` slot exceeding `promptPlan.data.count`. |

## Runs & Events

| Method | Route | Description |
|---|---|---|
| `GET` | `/api/runs?limit=60` | Lists runs (newest first). `total`/`done` count **only output images** (not `promptPlan` nodes). `current` includes `{ nodeId, nodeType, step, steps }`. |
| `GET` | `/api/runs/{id}` | Returns run summary, graph snapshot, folder, and per-node states (including `result` JSON for `promptPlan` nodes). |
| `POST` | `/api/runs/{id}/cancel` | Cancels an active run (`204`). |
| `POST` | `/api/runs/{id}/retry` | Reruns the run's graph (`fresh: false` reuses completed outputs and `promptPlan` results; `fresh: true` regenerates everything). |
| `DELETE` | `/api/runs/{id}` | Deletes one run (`204`). Cancels first if active. |
| `DELETE` | `/api/runs` | Deletes all finished runs (`status NOT IN ('queued', 'running')`). Returns `{ deleted }`. Active runs are never touched. |
| `GET` | `/api/events` | Server-Sent Events stream (`provider`, `run`, `node`, `preview` events). |

## Video Studio (3D Studio Motion)

| Method | Route | Description |
|---|---|---|
| `GET` | `/api/video3d/presets` | Returns the single pure-code `editorial` (**3D Studio Motion**) preset, `voices`, `bgmOptions`, and runtime availability (`ttsAvailable`, `playwrightAvailable`, `ffmpegAvailable`). |
| `GET` | `/api/video3d` | Lists saved video projects (newest updated first). |
| `POST` | `/api/video3d` | Creates a new video project (all legacy style ids such as `"stickman_light"` or `"hybrid"` normalize to `"editorial"`; includes `voice`, `voiceRate`, `bgm`, `hud`, `captions`). |
| `GET` | `/api/video3d/{id}` | Returns project details, storyboard `script`, `sceneCode`, audio/HUD settings, attached `assets`, and preview/video URLs. |
| `PATCH` | `/api/video3d/{id}` | Updates idea, style, aspect, duration, fps, voice, voiceRate, bgm, hud, assets, script, sceneCode, captions, or output folder. |
| `DELETE` | `/api/video3d/{id}` | Deletes a video project and its workspace (`204`). Pass `?delete_video=true` to also delete its rendered `.mp4`. |
| `POST` | `/api/video3d/{id}/script` | Auto-generates an editable storytelling storyboard (`hook`, `architecture`, `steps`, `compare`, `example`, `chart`, `proof`) with `eyebrow`, `subtitle`, `badge`, `voiceover`, & `items` via LLM API. Fetches GitHub repo metadata + README when a GitHub URL is present. |
| `POST` | `/api/video3d/{id}/audio` | Uploads a custom MP3/WAV/M4A/AAC/OGG background music track (`bgm: "custom"`). |
| `POST` | `/api/video3d/{id}/generate` | Builds the pure-code light-mode **3D Studio Motion** workspace (dedicated high-DPI 3D isometric Canvas viewport, directional studio lighting, Painter's-algorithm depth sorting, animated Stickman narrator, no top timeline, no bottom subtitles) with embedded local Inter Variable fonts, validates in Playwright Chromium, and creates a 5-frame contact sheet. |
| `POST` | `/api/video3d/{id}/render` | Synthesizes cloud TTS voiceover with broadcast MC mastering (warm chest EQ, de-ess, compression) + upgraded FFmpeg SFX (`impact`, `whoosh`, `pop`, `tick`, `chime`, `ding`), mixes ducked Cinematic/Upbeat BGM (`-16 LUFS`), encodes MP4 via JPEG pipe, and streams live `video3d` SSE events. |
| `GET` | `/api/video3d/{id}/scene/{file_path}` | Safely serves `case/*`, `assets/*`, and `vendor/three.module.js` for the interactive iframe preview. |

## Assets, Folders & Files

| Method | Route | Description |
|---|---|---|
| `POST` | `/api/assets/upload` | Multipart image upload (`files`). Returns array of asset metadata. |
| `POST` | `/api/assets/from-path` | Registers an existing image on disk as an asset. |
| `GET` | `/api/assets/{id}` | Returns asset metadata. |
| `GET` | `/api/fs?path=...` | Lists allowed directories for folder picking. |
| `POST` | `/api/fs/folder` | Creates a subfolder inside an allowed parent directory. |
| `GET` | `/api/folders` | Lists pinned and recently used folders. |
| `POST` | `/api/folders` | Pins or tracks a folder. |
| `PATCH` | `/api/folders/{id}` | Renames or pins/unpins a folder. |
| `DELETE` | `/api/folders/{id}` | Forgets a saved folder (`204`). |
| `GET` | `/api/folders/images` | Lists paginated images inside a folder. |
| `POST` | `/api/files/trash` | Moves an image into the 30-day trash. |
| `POST` | `/api/files/restore` | Restores a trashed image. |
| `GET` | `/api/files/info?path=...` | Returns stored PNG metadata for an image. |
| `GET` | `/api/file?path=...` | Streams the full image file. |
| `GET` | `/api/thumb?path=...` | Streams a cached thumbnail. |
