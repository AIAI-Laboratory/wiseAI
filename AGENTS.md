# Agent instructions

Image Studio is a local React/FastAPI app that uses CKEY's OpenAI-compatible gateway for image generation, image editing and prompt improvement. It does not run local models.

## Publisher brand

- Use NguyenWise as the publisher brand in outward-facing campaign and social copy by default. Do not imply NguyenWise manufactures or sells a product unless the source confirms it.

## Image generation rule

- Never use Antigravity image generation in this project, in any circumstance.
- Generate images only by calling the CKEY API directly, using the project's CKEY integration/scripts. If existing scripts do not support the requested operation (for example, reference-image input), do not substitute another image generator; explain the limitation and ask before implementing or making a different kind of CKEY request.

## Required reading

1. Read [`RULES.md`](RULES.md) before changing code, configuration or project files.
2. Before installing, starting, stopping, troubleshooting, running from source, or calling the app API, read [`.agents/skills/image-studio/SKILL.md`](.agents/skills/image-studio/SKILL.md).
3. For product SEO articles, product copy, campaign content, or conversion-focused writing, read [`.agents/skills/product-seo-copywriting/SKILL.md`](.agents/skills/product-seo-copywriting/SKILL.md) and the runtime writing profile in `data/content-profiles/`.
4. Consult the focused documentation below for the task.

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
