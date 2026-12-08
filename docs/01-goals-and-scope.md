# Goals and scope

## Current API capabilities

The current application exposes these provider-backed operations:

- Text Q&A through the configured text model.
- Web search through Tavily.
- Research synthesis by passing search excerpts to the text model.
- Image generation through the configured image model.
- Synchronous content workflow for plan, copy, and selected image generation.

The content workflow creates local runs and retains validated uploads, creative plans, generated copy, and generated images for 30 days. Other API operations remain request/response calls. See the [API reference](05-api.md) for request limits, response shapes, and errors.

## Product direction

The synchronous POC connects a brief and search excerpts to a reviewable plan and gated copy/image generation. `/api/v1/research` remains a separate search-plus-synthesis endpoint. The content workflow stores facts as an empty list because search excerpts are not verified; caller-supplied platform and language strings are not allowlisted. The POC has no plan-edit endpoint, retry/resume operation, authenticated approvals, or publication.

## Outside the current implementation

- A product-facing web UI or Studio. A local API testing Workbench is served at `/`; it is an operator tool, not part of the product experience.
- Authenticated approvals, run ownership, retry/resume, and database-backed history.
- Authentication, authorization, or rate limiting.
- Public deployment configuration.

The Make targets bind the API to `127.0.0.1`. Do not expose this test API publicly without deciding and implementing the required access controls.
