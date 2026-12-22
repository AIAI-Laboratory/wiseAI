# Agent instructions

Image Studio is a local React/FastAPI app that uses CKEY's OpenAI-compatible gateway for image generation, image editing and prompt improvement. It does not run local models.

## Required reading

1. Read [`RULES.md`](RULES.md) before changing code, configuration or project files.
2. Before installing, starting, stopping, troubleshooting, running from source, or calling the app API, read [`.agents/skills/image-studio/SKILL.md`](.agents/skills/image-studio/SKILL.md).
3. Consult the focused documentation below for the task.

## Project documentation

| Topic | File |
|---|---|
| Setup, API key and troubleshooting | [`docs/setup.md`](docs/setup.md) |
| CKEY API request/response contract | [`docs/provider-ckey.md`](docs/provider-ckey.md) |
| Probe/change CKEY models | [`docs/ckey-model-test.md`](docs/ckey-model-test.md) |
| CKEY routes, payloads and model caveats | [`docs/provider-ckey.md`](docs/provider-ckey.md) |
| Architecture, data flow and security | [`docs/architecture.md`](docs/architecture.md) |
| Screens and settings | [`docs/product.md`](docs/product.md) |
| Local HTTP API and events | [`docs/api.md`](docs/api.md) |
| Contribution workflow and code map | [`CONTRIBUTING.md`](CONTRIBUTING.md) |
