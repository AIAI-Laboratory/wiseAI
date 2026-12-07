# Goals and scope

## Current API capabilities

The current application exposes these provider-backed operations:

- Text Q&A through the configured text model.
- Web search through Tavily.
- Research synthesis by passing search excerpts to the text model.
- Image generation through the configured image model.

The API accepts one request at a time. It does not save conversations, create workflow runs, or retain generated images. See the [API reference](05-api.md) for request limits, response shapes, and errors.

## Product direction

The project aims to support a content-creation flow from a user brief through research and review to generated content and images. That flow is not implemented. The current endpoints do not orchestrate one another except for `/api/v1/research`, which runs search followed by text synthesis.

The exact stages and contracts for the main flow remain undecided. In particular, the project has not defined its brief schema, approval behavior, run lifecycle, persistence, or recovery requirements.

## Outside the current implementation

- A web UI or Studio.
- Main-flow orchestration, approvals, run status, and history.
- Persistent storage for requests, responses, or generated images.
- Authentication, authorization, or rate limiting.
- Public deployment configuration.

The Make targets bind the API to `127.0.0.1`. Do not expose this test API publicly without deciding and implementing the required access controls.
