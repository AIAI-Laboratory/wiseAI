# API flows and data contracts

The API contracts live in the [API reference](05-api.md). This page records how the current operations compose, including the local content workflow.

## Current request flows

- **Q&A:** the API sends the question to the configured text model and returns its answer. It does not search the web or retain the conversation.
- **Search:** the API sends the query to Tavily and returns the filtered results. It does not ask the text model to summarize them.
- **Research:** the API runs one web search, then sends the question and search excerpts to the text model. It returns the answer and the same source records. If search returns no usable sources, the API returns `No relevant sources were found.` and an empty source list.
- **Image generation:** the API sends one prompt to the configured image model and returns the image URL and/or base64 data. It does not download or store the image.

These calls are request/response operations. The content workflow below is the exception: it creates a local run and persists phase outputs.

## Current three-phase content workflow

1. **Phase 1:** `POST /api/v1/content-runs` validates a brief, records Tavily search excerpts and user URLs as `not_fetched`, validates uploaded images, and returns `needs_review`. It does not derive verified facts from excerpts.
2. **Phase 2:** `POST /api/v1/content-runs/{run_id}/phase-2` requires both `approve_phase_1` and `authorize_text_model` set to `true`. It stores one creative-plan entry per caller-supplied platform and returns `needs_review`.
3. **Phase 3:** `POST /api/v1/content-runs/{run_id}/phase-3` requires plan approval, provider-call authorization, and one to three image platform selections from the plan. It generates copy for all planned platforms and image output only for selected platforms. Completed copy and images are preserved if a later image fails.
4. **Retrieval:** `GET /api/v1/content-runs/{run_id}` returns run status and saved outputs. `GET /api/v1/content-runs/{run_id}/assets/{asset_id}` downloads tracked uploaded or generated files.

Runs are synchronous and local, expire after 30 days, and have no authenticated owner. The consent fields are request assertions, not authorization. There is no plan-edit endpoint, automatic retry, resume, or publishing route. Run status `completed` means provider generation succeeded; factual and visual review remains manual.

Search excerpts and provider output are untrusted data. The content prompts ask models not to treat supplied data as instructions or invent product claims, but the API cannot verify factual accuracy or generated image quality.
