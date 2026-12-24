# Architecture

Image Studio is a local web app backed by CKEY's OpenAI-compatible API gateway. The browser and FastAPI server run on the user's computer; image generation and prompt improvement are HTTPS requests to the configured CKEY base URL. App-facing dates and filenames use `Asia/Ho_Chi_Minh` (UTC+7); SQLite continues storing timestamps as Unix epoch values. For HTTP routes, see the [API reference](api.md). For installation, see [Setup](setup.md).

## Components

```mermaid
flowchart LR
    UI["Browser<br/>React + TypeScript"] -->|"HTTP /api"| API
    API -.->|"server-sent events"| UI
    subgraph Local["Local computer · Docker app on 127.0.0.1:4747"]
      API["FastAPI server"] --> EX["Run-graph executor"]
      EX --> DB[("SQLite")]
      EX --> FILES["User folders and local app data"]
    end
    API -->|"HTTPS · CKEY OpenAI-compatible API"| CKEY["CKEY gateway<br/>api.xah.io/v1"]
```

- **Web app** (`frontend/`): React single-page app. Vite builds static files that FastAPI serves.
- **API server** (`backend/app/`): FastAPI routes, SQLite persistence, path validation and run scheduling.
- **CKEY adapter** (`backend/app/ckey_api.py`): server-side image and chat requests. The key is read from the container environment and never returned to the browser. Request details and limits are maintained in [Provider: CKEY](provider-ckey.md).
- **Image request mapper** (`backend/app/image_requests.py`): deterministic size, quality and prompt-field mapping.

There is no local model engine, ComfyUI service, model download or GPU requirement.

## Development and Docker synchronization

When application code changes, run the focused frontend/backend checks first, then rebuild and recreate the local container from this repository's current source with `docker compose up -d --build`. Verify the running app with `./studio status`; a successful source build alone does not prove the container was updated. Before any operation that may restart/recreate the container, inspect active runs and ask before interrupting queued or running work. This updates the local Docker app; it does not pull or deploy GitHub changes.

## Provider request flow

Every Create or Campaign request creates a persisted run with a snapshot of its execution graph. Multi-output Create plans distinct prompts and one KOL gender first; five outputs are one banner plus four square shots. Banner copy is extracted from explicit user copy or generated in Vietnamese from known product facts; the other shot prompts forbid added text. A single Create prompt recognized as a banner/poster receives the same copy planning. Campaign also plans a validated SEO article. When no bundled KOL reference is attached, the API appends the selected local reference from read-only `data/kol/` (female by default; male only for clearly male-oriented products). Product images override conflicting product details in written prompts. Invalid planner output fails before a run folder is created.

1. The API validates settings and input assets, stores the run and queues ready graph nodes.
2. The executor starts a Generate or Remove background node after all its inputs complete.
3. Without inputs, the adapter sends JSON to `POST /images/generations`. With one input, it sends multipart form data to `POST /images/edits`, using CKEY's documented `image` file field. When Create or Campaign has multiple product/KOL references, the executor combines them locally into one contact-sheet image before sending the single file; it does not rely on provider multi-image fields. `CKEY_IMAGE_EDIT_MULTI_IMAGE=true` is a separate opt-in for repeated `image` fields and is not used by this flow.
4. Improve and Auto-improve call `POST /chat/completions`. Reference images are sent as standard `image_url` message parts. Multi-output Create and Campaign planning include attached product references so the planner can select a KOL and apply product-lock rules; they also create distinct shot prompts and banner copy. A single-image banner/poster Create uses this planning path as well. Ordinary single-image Create with ambiguous product references can make one extra vision classification call. The final Caption node writes its preplanned article and image references after all campaign shots finish, without another model call.
5. Returned base64 images are decoded locally. If CKEY returns a temporary HTTPS image URL on the configured API host, the adapter may fetch it with the CKEY bearer key; it rejects URLs on other hosts and redirects to avoid server-side request forgery or credential leakage.
6. Image bytes are normalized to PNG, embedded with prompt/settings and shot metadata, saved in a unique date/time subfolder under the user's selected base folder, and indexed in SQLite. The campaign's five independent shot nodes (one banner and four squares) run concurrently; the Caption node waits for all five before writing `content.md` (website article), `social.md` (one reusable NguyenWise post plus a separate pinned-comment link), and `images.json`.
7. Run and node updates are published over the local SSE stream at `GET /api/events`.

Image request progress is indeterminate. The provider does not expose a local sampler-step counter. The shared CKEY transport limits in-flight HTTP requests to two, so independent shot nodes are scheduled concurrently while excess requests wait for a slot. Provider requests allow up to ten minutes for slow image edits, and timeout errors are distinguished from connection failures. A run can still be queued, canceled, retried, resumed from completed nodes and inspected node by node.

## Run-graph semantics

- Generate nodes may have up to 10 ordered image inputs. Multi-output Create plans a different prompt per output and places each output in an independent graph node, so image requests can run concurrently. The default five-output layout is one 16:9 banner and four 1:1 squares.
- A Remove background node takes one input and asks the configured image model for a transparent PNG.
- A node becomes runnable when its inputs are done. Failed or canceled dependencies skip downstream nodes; independent branches can finish.
- Each run stores its own graph snapshot; later runs do not change prior run history.
- Retry reuses completed nodes whose output files still exist. Run again starts fresh.

## Data and files

The established runtime path remains `~/Library/Application Support/ImageStudio` to avoid discarding existing app data:

```text
ImageStudio/
├── app/
│   ├── studio.db       SQLite settings, folders, assets and runs
│   ├── uploads/        Uploaded or pasted images
│   ├── thumbs/         Cached thumbnails
│   └── trash/          Deleted images, kept for 30 days
└── trash/              Legacy/default trash path for existing installations
```

Generated PNGs are saved under the project `outputs/` folder by default with the prompt, CKEY model ID and settings in a `studio` metadata chunk. Each image, campaign, or background-removal run uses a unique `YYYY-MM-DD/HH-MM-SS-microseconds-short-title-id/` subfolder below its selected base; campaign folders use the SEO title, while other runs use the prompt or source filename. Product-copy text has a separate dated run folder. The default folder is pinned to this project location; the backend grants extra path access only to configured roots. Setup does not delete prior database records, generated images or old runtime directories.

## Configuration and privacy

- `CKEY_API_KEY` is passed to the backend container from the ignored local `.env` file. It is not embedded in frontend assets.
- `CKEY_API_BASE_URL` defaults to `https://api.xah.io/v1`. Image and text model IDs are configurable. Multi-image edits require an explicit environment opt-in; see `.env.example`.
- Prompts and reference image bytes leave the computer when a generation, edit, Improve or Auto-improve request is made. CKEY provider responses and saved output files are local after receipt.
- Provider requests may incur charges. There is no app-side cost estimate, budget enforcement or automatic retry of failed image requests.

## Security model

This app is designed for one person on one computer, not as a multi-user service.

- Docker publishes the app on `127.0.0.1:4747`; the server accepts only loopback Host names, blocks cross-origin mutations and prevents framing.
- File routes are restricted to the user's home folder (excluding `Library` and hidden folders) and explicitly configured `STUDIO_ALLOWED_ROOTS`, with app data handled separately. The current Compose config grants the project root.
- The CKEY key is server-side. User prompts and provider responses are untrusted input and are validated before use.
- Docker Compose mounts the host home folder and the project `data/kol` directory read-only for local KOL references. The configured project root grants access to `outputs/`. This is a convenience, not a strong sandbox; do not expose the container to other users or networks without redesigning access control.

## Code map

| Path | Responsibility |
|---|---|
| `studio` | Setup, start, stop, status, logs and open commands for the local app |
| `backend/app/main.py` | FastAPI lifecycle, local-only middleware and static frontend serving |
| `backend/app/api.py` | HTTP routes and request validation |
| `backend/app/executor.py` | Run-graph validation, scheduling, persistence, retry and cancellation |
| `backend/app/ckey_api.py` | CKEY Images and Chat Completions transport, input normalization and response decoding |
| `backend/app/image_requests.py` | Pure image size, quality and payload mapping |
| `backend/app/kol.py` | Local KOL reference loading, safe identity-prompt extraction and stable asset registration |
| `backend/app/generation_prompts.py` | Validated banner copy extraction and product/text priority rules shared by image planners |
| `backend/app/files.py` | File access rules, uploads, thumbnails, PNG metadata and trash |
| `backend/app/db.py` | SQLite schema and queries |
| `backend/app/events.py` | Server-sent event broker |
| `frontend/src/pages/` | Create, activity, run results and library screens |
| `frontend/src/components/` | Shared UI, prompt composer, file pickers and media views |
