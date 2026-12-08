# WiseAI overview

## Current implementation

WiseAI provides a Python SDK and a local FastAPI application for text Q&A, web search, research synthesis, image generation, and a synchronous three-phase content workflow. The workflow stores run manifests and artifacts on the local filesystem. The app composes provider clients from `src/wiseai/` and exposes them through `/api/v1` routes. The API contract is documented in the [API reference](05-api.md).

FastAPI also serves a browser Workbench at `/` for local testing. It uses the same-origin API and browser storage for recent run IDs. This is not a product-facing Studio. The API has no database, authenticated approval, automatic retry, or public deployment configuration.

## Product direction

The current local POC connects a brief and search excerpts to a reviewable creative plan, then generates copy and selected images after explicit caller intent. Search excerpts are not verified facts, and generated content requires human review. Approvals are booleans, not authenticated identity. The workflow does not publish or schedule content; see [content workflow specification](06-content-workflow-spec.md).

## Documentation map

1. [Goals and scope](01-goals-and-scope.md)
2. [System architecture](02-system-architecture.md)
3. [API flows and data contracts](03-workflow-and-data-contracts.md)
4. [Decisions and open questions](04-decisions-and-open-questions.md)
5. [API reference](05-api.md)
6. [Content workflow specification](06-content-workflow-spec.md)
7. [Repository layout](07-repository-layout.md)
