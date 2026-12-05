# Reference Image Generation Design

**Status:** Proposed; awaiting review

## Goal

Replace image editing with a single reference-to-output generation flow. The user supplies an image and prompt; each submission creates one new image. Regenerate repeats the original image and prompt, never edits or overwrites the source or prior output.

## Evidence

- The configured XAH model `daongocson12022004/gpt-image-2` rejects `POST /images/edits` with `The model does not support route images/edits.` Its model page lists `images/generations` only.
- XAH documents image-to-image generation through `images/generations` using a model-specific `image_url` field. A data-URL reference request succeeded both directly against XAH and through the running LiteLLM Docker proxy with the existing `content-image` alias.
- The source artifact is readable at `GET /studio/image-edits/{artifact_id}` (HTTP 200). The earlier HTTP 404 used `/studio/artifacts/{artifact_id}`, which is the pipeline-artifact route; no artifact retrieval defect was found.

## Design

### Provider call

Use the existing `content-image` alias and the XAH `images/generations` route. Send the uploaded source as a `data:image/...;base64,...` value in `image_url` via the OpenAI SDK's `extra_body`. Keep one output per request. Do not add a provider, model alias, credential, or image-edit fallback.

### API contract

- Replace the standalone `POST/GET /studio/image-edits` and `GET /studio/image-edits/{artifact_id}` routes with `POST/GET /studio/image-generations` and `GET /studio/image-generations/{artifact_id}`. Remove the old standalone routes.
- Keep the conversation route at `/studio/conversations/{conversation_id}/image-requests`; it is already generic. Remove its `mode` request field and always treat the uploaded file as a reference.
- Remove the edit/reference mode from frontend and response types. Preserve existing validation limits, conversation idempotency, status/event behavior, image history, and source/result storage.
- Reuse the existing database tables and artifact files; no schema migration or data deletion. New history records represent reference generations and store a fixed `reference` mode. The old `mode` column remains storage-only for existing rows; it is not part of the new API response.

### User flow

- Keep image upload, prompt, history, and optional conversation target.
- Remove the Edit mode control. Label the action as image generation.
- After a successful result, expose Regenerate using the same original file and prompt. Each action creates a separate output artifact; the original file and prior results remain unchanged.

## Failure handling

Keep the existing 10 MiB and image-format validation. Invalid input remains a client error; provider failures remain sanitized and do not leak provider details. The unsupported `images.edit` 501 path is removed because the application no longer calls that endpoint.

## Verification

- Unit tests prove the adapter calls `images.generate` with the current alias and a data-URL `image_url`, and never calls `images.edit`.
- Backend tests cover both standalone and conversation generation, source/output artifact reads, one output per request, and the new route contract.
- Frontend tests cover removal of Edit mode and Regenerate resubmitting the same reference and prompt.
- Docker verification rebuilds the API, performs one real generation and one regenerate through the deployed route, reads both artifacts through `/studio/image-generations/{artifact_id}`, confirms the old standalone route is absent, and checks service health. Each generation may incur the configured provider's per-request charge.

## Compatibility and scope

The standalone API route rename is intentionally breaking, as selected. All in-repository callers and README route references move to the new path. The conversation route remains generic and unchanged in path, but no longer accepts an edit mode. No pipeline image-generation behavior changes.
