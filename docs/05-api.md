# API reference

## Local access

Start the API with `make start`. It listens on `127.0.0.1:8000` by default. Open <http://127.0.0.1:8000/docs> for Swagger UI, <http://127.0.0.1:8000/redoc> for ReDoc, or <http://127.0.0.1:8000/openapi.json> for the OpenAPI schema.

Before starting, run `make env` if `.env` is missing, add provider keys to `.env`, then run `make setup` to sync dependencies if needed. `make env` does not overwrite an existing `.env`.

The API is for local testing. It has no authentication or rate limiting. Keep it on loopback; provider calls may incur charges.

## Routes

| Method and path | Swagger tag | Purpose |
| --- | --- | --- |
| `GET /health` | `Trạng thái API` | Check that the API process responds. |
| `POST /api/v1/qa` | `Mô hình AI` | Send a question to the text model. |
| `POST /api/v1/search` | `Tìm kiếm web` | Return web search results. |
| `POST /api/v1/research` | `Nghiên cứu` | Search the web, then return a synthesized answer and sources. |
| `POST /api/v1/images` | `Mô hình AI` | Generate one image. |
| `POST /api/v1/content-runs` | `Quy trình nội dung` | Create and persist a Phase 1 intake run. |
| `GET /api/v1/content-runs/{run_id}` | `Quy trình nội dung` | Retrieve a saved workflow run. |
| `POST /api/v1/content-runs/{run_id}/phase-2` | `Quy trình nội dung` | Create a creative plan after explicit approval and text-model authorization. |
| `POST /api/v1/content-runs/{run_id}/phase-3` | `Quy trình nội dung` | Generate approved copy and selected platform images after explicit authorization. |
| `GET /api/v1/content-runs/{run_id}/assets/{asset_id}` | `Quy trình nội dung` | Download a validated uploaded or generated image. |

`/health` checks only the API process. It does not contact provider APIs. `LiteLLM` is a Swagger grouping for model-backed routes; Search and Research use Tavily and a search-plus-text combination, respectively.

## Browser Workbench routes

FastAPI also serves these same-origin routes. They are excluded from the OpenAPI schema because they serve the browser UI and its static files.

| Method and path | Purpose |
| --- | --- |
| `GET /` | Serve `web/index.html`, the local API testing Workbench. |
| `GET /assets/{path}` | Serve CSS, JavaScript, and other files from `web/assets/`. |
| `GET /brand/{path}` | Serve brand files from `assets/brand/`. |

The Workbench has QA, search, research, image, content-run, and run-lookup views. It calls the same-origin `/api/v1` routes. Provider-call confirmation does not estimate or cap spending. The run-lookup view reads IDs saved in browser storage; the API has no endpoint that lists runs.

## Request and response contracts

Most request bodies are JSON. The content-run creation endpoint uses multipart form data. Fields not listed for an operation are rejected. String inputs are trimmed before validation.

### `GET /health`

Success response:

```json
{"status":"ok"}
```

### `POST /api/v1/qa`

Request:

```json
{"question":"Explain the difference between weather and climate."}
```

`question` must contain 1-20,000 characters after trimming.

Response:

```json
{"answer":"Weather describes short-term conditions; climate describes long-term patterns."}
```

The endpoint sends the question to the configured text model. It does not search the web or keep conversation history.

### `POST /api/v1/search`

Request:

```json
{"query":"Recent advances in battery recycling","max_results":5}
```

`query` must contain 1-1,000 characters after trimming. `max_results` is optional, defaults to `5`, and must be between `1` and `10`.

Response:

```json
{
  "results": [
    {
      "title": "Example source",
      "url": "https://example.com/article",
      "content": "Search result excerpt."
    }
  ]
}
```

Search uses Tavily's basic search depth. Results with invalid URLs or URLs containing embedded credentials are dropped. Titles and excerpts are capped at 500 and 4,000 characters, respectively. The endpoint returns excerpts, not fetched full pages.

### `POST /api/v1/research`

Request:

```json
{"query":"What changed in recent battery recycling methods?","max_results":5}
```

The `query` and `max_results` limits match `/api/v1/search`.

Response:

```json
{
  "answer": "The sources describe several recent changes [1].",
  "sources": [
    {
      "title": "Example source",
      "url": "https://example.com/article",
      "content": "Search result excerpt."
    }
  ]
}
```

Research performs one search and sends the question plus result excerpts to the text model. The model is asked to treat excerpts as untrusted reference data and cite factual claims with source numbers. The API does not verify that citations in the generated answer point to valid sources. If no usable sources are returned, the response has `answer` set to `No relevant sources were found.` and `sources` set to an empty list; the text model is not called in that case.

### `POST /api/v1/content-runs`

Send `multipart/form-data` with a `brief` field containing JSON and zero to five `images` file parts. The brief requires `product_name`, `objective`, `platforms` (at least one), `post_type`, `audience`, and `language`. Optional fields are `market`, `tone`, `key_points`, `claims_to_avoid`, `call_to_action`, `source_urls`, and `asset_ids`. Unknown fields are rejected. Platform names and languages are recorded as provided; Phase 1 does not enforce an allowlist.

Images are validated by content and must be JPEG, PNG, or WebP, at most 10 MB and 20 megapixels each. Client filenames are not used as storage paths. Uploaded images are saved under generated names; metadata may remain. Maximum aggregate request size is 50 MB plus 64 KiB multipart overhead. The cap is enforced while receiving the body, even when `Content-Length` is absent or inaccurate.

After brief validation, the API creates `.wiseai/runs/<run_id>/phase-1/` and writes a `phase_1_running` manifest **before processing image contents or calling search**. The request is synchronous. It searches with Tavily, saves source excerpts and returns `needs_review`; facts are intentionally empty because excerpts are not claim verification. User-provided URLs are recorded as `not_fetched`; the API does not fetch pages or images.

The folder contains `normalized-brief.json`, `run-manifest.json`, `facts.json`, `sources.json`, `asset-manifest.json`, and uploaded files in `assets/`. Runs expire after 30 days; cleanup removes only expired runs with valid manifests when another run is created. The asset route can download validated uploads and generated files by server-issued asset ID.

Success responses include the normalized brief, phase status, outputs available so far, warnings, and artifact paths. Provider failures retain the run; `502`/`503` responses include the run ID in `X-Content-Run-ID`. `GET /api/v1/content-runs/{run_id}` returns the saved bundle or `404` when it is unknown, expired, or invalid.

### `GET /api/v1/content-runs/{run_id}`

Returns the run bundle: phase and per-phase status, recorded caller intent and timestamps, normalized brief, sources, empty facts list, uploaded assets, and any saved plan, copy, or generated-image records. Phase metadata identifies the generation time and configured model. Runs are local filesystem artifacts; access is limited by the loopback-only API rather than per-user authentication.

### `POST /api/v1/content-runs/{run_id}/phase-2`

Request:

```json
{"approve_phase_1":true,"authorize_text_model":true}
```

Both fields must be `true`. They record caller intent only; the API has no authenticated user identity. The run must be in Phase 1 `needs_review`. The endpoint calls the configured text model to create one plan entry per requested platform and returns the run in Phase 2 `needs_review`. The saved `creative-plan.json` includes caption outlines, CTAs, image concepts/prompts, claims for review, and unresolved risks. The API adds risks for the absence of verified facts and a brand guide, and for unverified platform export requirements. It does not call the image provider in Phase 2. A repeated or out-of-order transition returns `409`.

### `POST /api/v1/content-runs/{run_id}/phase-3`

Request:

```json
{
  "approve_plan": true,
  "authorize_provider_calls": true,
  "image_platforms": ["Instagram"]
}
```

All fields are required. `image_platforms` must contain one to three unique names from the saved creative plan. The endpoint generates copy for all planned platforms and images only for the selected platforms. The approval and authorization booleans record caller intent only; they do not authenticate the caller. The endpoint does not send uploaded reference images to the image provider and does not publish or schedule content.

Copy is saved before image generation. Generated images returned as base64 are validated as JPEG, PNG, or WebP (10 MB and 20 megapixels maximum) and saved under generated names. If a provider returns only a safe HTTPS URL, the run records that provider reference instead of downloading it. A failed image leaves saved copy and other completed images intact and produces `partially_completed`; copy-generation failure marks Phase 3 `failed`. Provider calls are not automatically retried. Completed means generation finished, not that facts, spelling, or visual output were independently verified; the response warnings require human review.

### `GET /api/v1/content-runs/{run_id}/assets/{asset_id}`

Downloads a validated user-uploaded or generated image using server-issued IDs. It returns `404` for unknown, expired, or untracked assets. Keep the API loopback-only: this route has no authentication or ownership checks.

### `POST /api/v1/images`

Request:

```json
{"prompt":"A red fox in a snowy forest"}
```

`prompt` must contain 1-4,000 characters after trimming.

Response fields:

```json
{
  "image_url": "https://images.example/generated.png",
  "image_base64": null,
  "revised_prompt": "A red fox in a snowy forest, ..."
}
```

Each response field is nullable. The provider may return a URL, base64 data, or both. The API returns the provider result without downloading or storing the image. Base64 responses can be large.

## Errors and request IDs

Responses include a server-generated `X-Request-ID` header. The same ID appears in the API log; use it to match a client response with its log entry.

| Status | Meaning |
| --- | --- |
| `422` | Request body failed validation, including blank/oversized fields or unknown fields. |
| `502` | A provider call failed. The response uses a generic message; provider error text is not returned. |
| `503` | A required provider key is not configured. |
| `500` | An unexpected application error. The response contains `{"detail":"Internal server error."}`. A content-run failure preserves its run folder and returns a generic message. |

The log records request ID, HTTP method, route template, status, and duration. Provider failure logs add the operation name and exception type. Logs do not include prompts, request bodies, or provider error messages.

## Provider configuration

Set these variables in `.env`. The defaults below match `.env.example`.

| Variable | Default | Used by |
| --- | --- | --- |
| `LLM_URL_BASE` | `https://api.xah.io/v1` | Text model endpoint. |
| `LLM_API_KEY` | Empty | Required for Q&A and research synthesis; image key fallback. |
| `LLM_MODEL` | `openai/deepseek-v4.1-flash` | Text model routed through LiteLLM. |
| `LLM_TIMEOUT_SECONDS` | `45` | Text request timeout. |
| `IMAGE_URL_BASE` | Value of `LLM_URL_BASE` | Image model endpoint. |
| `IMAGE_API_KEY` | Falls back to `LLM_API_KEY` | Optional separate image credential. |
| `IMAGE_MODEL` | `openai/daongocson12022004/gpt-image-2` | Image model routed through LiteLLM. |
| `IMAGE_SIZE` | `1024x1024` | Requested image size. |
| `IMAGE_TIMEOUT_SECONDS` | `120` | Image request timeout. |
| `SEARCH_API_KEY` | Empty | Required for Search and Research. |
| `SEARCH_TIMEOUT_SECONDS` | `20` | Tavily request timeout. |

The `openai/` prefix is LiteLLM routing syntax; LiteLLM resolves the model name sent to the configured endpoint. Text and image credentials can be changed independently. Search requires a Tavily key; the XAH key does not replace it. `LLM_URL_BASE` and `IMAGE_URL_BASE` must be absolute HTTPS URLs; HTTP is allowed only for `localhost`, `127.0.0.1`, or `::1`. All configured timeouts must be positive.

Provider compatibility and billing are not established by mocked tests. Do not put real keys in `.env.example` or commit `.env`.
