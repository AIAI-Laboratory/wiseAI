# Decisions and open questions

## Current decisions

### D-001: Python package and FastAPI application

The SDK and HTTP API live in the `src/wiseai/` package. The local API uses FastAPI and Uvicorn.

### D-002: LiteLLM as a library

Text and image calls use LiteLLM's Python SDK directly. WiseAI does not run LiteLLM Proxy.

### D-003: XAH-compatible defaults

The default text and image URL is `https://api.xah.io/v1`. The default model IDs are configured in `Settings`; environment variables can override them. Provider compatibility, availability, and billing depend on the configured account and model.

### D-004: Separate search credentials

Tavily handles web search and uses `SEARCH_API_KEY`. Text requests use `LLM_API_KEY`. Image requests use `IMAGE_API_KEY` when set, otherwise `LLM_API_KEY`.

### D-005: Local test API

The Make target binds Uvicorn to `127.0.0.1`. The API has no authentication or rate limiting and must not be exposed publicly as-is.

### D-006: Local content-run persistence

The content workflow stores brief, sources, manifests, validated uploads, creative plan, generated copy, and generated-image records/files under `.wiseai/runs/<run-id>/phase-{1,2,3}/`. Runs expire after 30 days. Other API operations remain request/response calls; image generation outside a content run returns provider output without storing it.

### D-007: Redacted request logging

HTTP logs include request ID, method, route template, status, and duration. Provider failures include the operation and exception type. Prompts, request bodies, and provider error messages are not logged.

### D-008: Local API testing Workbench

FastAPI serves a vanilla browser UI from `/` for local API testing. It is not a product-facing Studio, has no authentication, and must remain on loopback with the API. Recent run IDs are stored in browser storage because the server has no run-list endpoint. Provider confirmation in the UI is not a cost estimate or spending limit.

## Open questions for the POC

1. Which platform and language allowlists should replace caller-supplied strings?
2. Should users be able to edit a creative plan before approval?
3. Which sources are authoritative for claims, and how should facts be verified?
4. What per-run cost ceiling and provider/model allowlist are required?
5. Should failed runs support targeted retry or resume after restart?
6. What authentication, ownership checks, and rate limits are required before shared deployment?

The current workflow is a local POC, not a public service. Keep it bound to loopback until access controls are implemented and reviewed.
