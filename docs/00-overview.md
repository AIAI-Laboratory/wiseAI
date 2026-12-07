# WiseAI overview

## Current implementation

WiseAI currently provides a Python SDK and a local FastAPI application for text Q&A, web search, research synthesis, and image generation. The app composes small provider clients from `src/wiseai/` and exposes them through `/api/v1` routes. The API contract is documented in [API reference](05-api.md).

The current code does not include a web Studio, workflow runner, database, run history, or persistent artifact store. The API calls providers directly through the configured clients.

## Product direction

The product direction recorded in the project docs is a content-creation flow that starts with a brief and uses research, review, content generation, and image generation. The current endpoints are building blocks for that work; they are not connected into that flow yet.

The exact flow steps, approval rules, request and response contracts, and persistence behavior remain open. Treat them as product decisions to settle before implementation, not as existing API behavior.

## Documentation map

1. [Goals and scope](01-goals-and-scope.md)
2. [System architecture](02-system-architecture.md)
3. [API flows and data contracts](03-workflow-and-data-contracts.md)
4. [Decisions and open questions](04-decisions-and-open-questions.md)
5. [API reference](05-api.md)
