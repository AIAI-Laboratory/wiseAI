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

### D-006: No request or artifact persistence

The current API does not store conversations, workflow runs, search results, or generated image files. Image responses return a provider URL or base64 data.

### D-007: Redacted request logging

HTTP logs include request ID, method, route template, status, and duration. Provider failures include the operation and exception type. Prompts, request bodies, and provider error messages are not logged.

## Open questions for the main flow

1. What fields make up a content brief, and which are required?
2. Which content platforms and output formats should the first flow support?
3. Does research require human approval before content generation?
4. What should happen when search returns no sources or a provider fails?
5. Should runs, intermediate results, and generated images persist? If so, for how long and where?
6. Does the first flow need retries, cancellation, or resume after an application restart?
7. What access controls are required before any deployment beyond local development?

Resolve these decisions before describing the main flow as implemented or exposing it outside local development.
