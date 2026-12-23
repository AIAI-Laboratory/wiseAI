# Architecture

Image Studio is a local web app backed by CKEY's OpenAI-compatible API gateway. The browser and FastAPI server run on the user's computer; image generation and prompt improvement are HTTPS requests to the configured CKEY base URL. App-facing dates and filenames use `Asia/Ho_Chi_Minh` (UTC+7); SQLite continues storing timestamps as Unix epoch values. For HTTP routes, see the [API reference](api.md). For installation, see [Setup](setup.md).

## Components

```mermaid
flowchart LR
    UI["Browser<br/>React + TypeScript"] -->|"HTTP /api"| API
    API -.->|"server-sent events"| UI
    subgraph Local["Local computer · Docker app on 127.0.0.1:4747"]
      API["FastAPI server"] --> EX["Workflow executor"]
      EX --> DB[("SQLite")]
      EX --> FILES["User folders and local app data"]
    end
    API -->|"HTTPS · CKEY OpenAI-compatible API"| CKEY["CKEY gateway<br/>api.xah.io/v1"]
```

- **Web app** (`frontend/`): React single-page app. Vite builds static files that FastAPI serves.
- **API server** (`backend/app/`): FastAPI routes, SQLite persistence, path validation and workflow scheduling.
- **CKEY adapter** (`backend/app/ckey_api.py`): server-side image and chat requests. The key is read from the container environment and never returned to the browser. Request details and limits are maintained in [Provider: CKEY](provider-ckey.md).
- **Image request mapper** (`backend/app/image_requests.py`): deterministic size, quality and prompt-field mapping.
- **Workflow canvas** (`frontend/src/flow/`): graph editor with Image, Product information, Generate, Caption, Remove background and Note node types. The Social campaign starter combines a fixed KOL identity reference, product photos and raw product facts to generate one banner and four square images.
- **Social concepts** (`backend/app/api.py`, `backend/app/db.py`): reusable campaign briefs and caption prompt templates stored in SQLite; reference images remain ordinary assets.

There is no local model engine, ComfyUI service, model download or GPU requirement.

## Development and Docker synchronization

When application code changes, run the focused frontend/backend checks first, then rebuild and recreate the local container from this repository's current source with `docker compose up -d --build`. Verify the running app with `./studio status`; a successful source build alone does not prove the container was updated. Before any operation that may restart/recreate the container, inspect active runs and ask before interrupting queued or running work. This updates the local Docker app; it does not pull or deploy GitHub changes.

## Provider request flow

Every Create request or workflow execution creates a persisted run with a snapshot of its graph. A campaign first loads reviewed writing profiles from `data/content-profiles/*.profile.md` and asks CKEY for a validated SEO article plus five shot prompts; only then does it persist the run graph. Invalid planner output fails before a run folder is created.

1. The API validates settings and input assets, stores the run and queues ready graph nodes.
2. The executor starts a Generate or Remove background node after all its inputs complete.
3. Without inputs, the adapter sends JSON to `POST /images/generations`. With one input, it sends multipart form data to `POST /images/edits`, using CKEY's documented `image` file field. Multiple inputs are rejected by default; `CKEY_IMAGE_EDIT_MULTI_IMAGE=true` opts in to repeated `image` fields only when the selected CKEY model contract confirms support.
4. Improve and Auto-improve call `POST /chat/completions`. Reference images are sent as standard `image_url` message parts. Campaign planning uses one text-only Chat Completions request for SEO fields, article copy and image prompts; the final Caption node writes that preplanned article and image references after all five shots finish, without another model call.
5. Returned base64 images are decoded locally. If CKEY returns a temporary HTTPS image URL on the configured API host, the adapter may fetch it with the CKEY bearer key; it rejects URLs on other hosts and redirects to avoid server-side request forgery or credential leakage.
6. Image bytes are normalized to PNG, embedded with prompt/settings and shot metadata, saved in a unique date/time subfolder under the user's selected base folder, and indexed in SQLite. Campaign nodes run sequentially (banner, then four squares); `content.md` and `images.json` are written to the same run folder after image completion.
7. Run and node updates are published over the local SSE stream at `GET /api/events`.

Image request progress is indeterminate. The provider does not expose a local sampler-step counter. A run can still be queued, canceled, retried, resumed from completed nodes and inspected node by node.

## Graph semantics

- Generate nodes may have up to 10 ordered image inputs and request 1–4 variations.
- A Remove background node takes one input and asks the configured image model for a transparent PNG.
- A node becomes runnable when its inputs are done. Failed or canceled dependencies skip downstream nodes; independent branches can finish.
- A run stores its own graph snapshot. Later workflow edits do not change prior runs.
- Retry reuses completed nodes whose output files still exist. Run again starts fresh.

## Data and files

The established runtime path remains `~/Library/Application Support/ImageStudio` to avoid discarding existing app data:

```text
ImageStudio/
├── app/
│   ├── studio.db       SQLite settings, folders, assets, workflows and runs
│   ├── uploads/        Uploaded or pasted images
│   ├── thumbs/         Cached thumbnails
│   └── trash/          Deleted images, kept for 30 days
└── trash/              Legacy/default trash path for existing installations
```

Generated PNGs are saved under the project `outputs/` folder by default with the prompt, CKEY model ID and settings in a `studio` metadata chunk. Each new image or workflow run uses a unique `YYYY-MM-DD/run-HH-MM-SS-microseconds-id/` subfolder below its selected base. Product-copy text has a separate dated run folder. The default folder is pinned to this project location; the backend grants extra path access only to configured roots. Setup does not delete prior database records, generated images or old runtime directories.

## Configuration and privacy

- `CKEY_API_KEY` is passed to the backend container from the ignored local `.env` file. It is not embedded in frontend assets.
- `CKEY_API_BASE_URL` defaults to `https://api.xah.io/v1`. Image and text model IDs are configurable. Multi-image edits require an explicit environment opt-in; see `.env.example`.
- Prompts and reference image bytes leave the computer when a generation, edit, Improve or Auto-improve request is made. CKEY provider responses and saved output files are local after receipt.
- Provider requests may incur charges. There is no app-side cost estimate, budget enforcement or automatic retry of failed image requests.

## Security model

This app is designed for one person on one computer, not as a multi-user service.

- Docker publishes the app on `127.0.0.1:4747`; the server accepts only loopback Host names, blocks cross-origin mutations and prevents framing.
- File routes are restricted to the user's home folder (excluding `Library` and hidden folders) and explicitly configured `STUDIO_ALLOWED_ROOTS`, with app data handled separately. The current Compose config grants the project root.
- The CKEY key is server-side. User prompts, imported workflow data and provider responses are untrusted input and are validated before use.
- Docker Compose mounts the host home folder only. The configured project root grants access to `outputs/`; no other volume is mounted. This is a convenience, not a strong sandbox; do not expose the container to other users or networks without redesigning access control.

## Code map

| Path | Responsibility |
|---|---|
| `studio` | Setup, start, stop, status, logs and open commands for the local app |
| `backend/app/main.py` | FastAPI lifecycle, local-only middleware and static frontend serving |
| `backend/app/api.py` | HTTP routes and request validation |
| `backend/app/executor.py` | DAG validation, run scheduling, persistence, retry and cancellation |
| `backend/app/ckey_api.py` | CKEY Images and Chat Completions transport, input normalization and response decoding |
| `backend/app/image_requests.py` | Pure image size, quality and payload mapping |
| `backend/app/files.py` | File access rules, uploads, thumbnails, PNG metadata and trash |
| `backend/app/db.py` | SQLite schema and queries, including reusable social concepts |
| `backend/app/events.py` | Server-sent event broker |
| `frontend/src/pages/` | Create, workflows, activity, run view and library screens |
| `frontend/src/flow/` | Workflow canvas, graph rules and editing state |
| `frontend/src/components/` | Shared UI, prompt composer, file pickers and media views |
