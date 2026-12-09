# API reference

## Local access

Start the API with `make start`. It listens on `127.0.0.1:8000` by default. Open <http://127.0.0.1:8000/docs> for Swagger UI, <http://127.0.0.1:8000/redoc> for ReDoc, or <http://127.0.0.1:8000/openapi.json> for the OpenAPI schema.

Before starting, run `make env` if `.env` is missing, add provider keys to `.env`, then run `make setup` to sync dependencies if needed. `make env` does not overwrite an existing `.env`.

The API is for local testing. It has no authentication or rate limiting. Keep it on loopback; provider calls may incur charges.

## Routes

| Method and path | Swagger tag | Purpose |
| --- | --- | --- |
| `GET /health` | `Trạng thái API` | Check that the API process responds. |
| `POST /api/v1/qa` | `Hỏi đáp` | Send a question to the text model. |
| `POST /api/v1/search` | `Tìm kiếm web` | Return web search results. |
| `POST /api/v1/research` | `Nghiên cứu` | Search the web, then return a synthesized answer and sources. |
| `POST /api/v1/images` | `Tạo ảnh` | Generate one image. |

`/health` checks only the API process. It does not contact provider APIs. Search uses Tavily; Research combines Tavily search with text-model synthesis.

## Browser Workbench routes

FastAPI also serves these same-origin routes. They are excluded from the OpenAPI schema because they serve the browser UI and its static files.

| Method and path | Purpose |
| --- | --- |
| `GET /` | Serve the local Workbench; its Posts workspace is not connected because content-workflow endpoints are not exposed. |
| `GET /assets/{path}` | Serve CSS, JavaScript, and other files from `web/assets/`. |
| `GET /brand/{path}` | Serve brand files from `assets/brand/`. |

Search, Research, and image generation are available as separate API tools. Content-workflow endpoints are not exposed; the legacy Posts workspace currently has no backing API route.

## Request and response contracts

Request bodies are JSON. Fields not listed for an operation are rejected. String inputs are trimmed before validation.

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
| `500` | An unexpected application error. The response contains `{"detail":"Internal server error."}`. |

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
