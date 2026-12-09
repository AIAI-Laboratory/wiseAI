# Repository layout

WiseAI application code and the UX/UI agent kit share the repository root. The Python service and browser Workbench use the application paths below. The kit provides design references, examples, and checks; it is not a separate web application.

## Application and project files

| Path | Purpose |
| --- | --- |
| `src/wiseai/` | Python package: FastAPI composition, feature routers, provider clients, settings, content-run workflow, and curated runtime marketing skills. |
| `tests/` | Pytest tests for the API and Python package. Provider calls are mocked. |
| `web/` | Vanilla HTML, CSS, and JavaScript for the local testing Workbench served by FastAPI. |
| `assets/brand/` | WiseAI marks and browser icons served under `/brand/`. |
| `docs/` | Product scope, architecture, API, workflow, and repository documentation. |
| `scripts/api.sh` | Start, stop, inspect, and log the local API process. |
| `scripts/env.sh` | Create `.env` from `.env.example` without replacing an existing file. |
| `pyproject.toml`, `uv.lock` | Python project metadata, dependencies, and locked versions. |
| `Makefile` | Short commands for environment setup and local API lifecycle. |

Feature routers, schemas, and feature-owned services live under `src/wiseai/features/`; external model/search adapters live under `src/wiseai/providers/`. `api.py` composes the app, middleware, health route, and static-file mounts. Top-level compatibility modules re-export the relocated code. The API serves the Workbench at `/`, its frontend files under `/assets/`, and Swagger, ReDoc, and OpenAPI at `/docs`, `/redoc`, and `/openapi.json`. The Workbench and API routes use the same local FastAPI server. See the [API reference](05-api.md) and [system architecture](02-system-architecture.md).

## UX/UI agent kit

These root-level directories contain `ux-ui-agent-skills@3.1.1`, an unmodified copy of the MIT-licensed reference kit. They support design work and validation, but are not required to run the WiseAI API. Its license is in [`UX_UI_AGENT_SKILLS_LICENSE.txt`](../UX_UI_AGENT_SKILLS_LICENSE.txt); the WiseAI license remains in the root `LICENSE`.

| Path | Purpose |
| --- | --- |
| `.agents/skills/` | Agent skills for design, accessibility, reviews, and writing. |
| `accessibility/` | WCAG and ARIA checklists and patterns. |
| `components/` | UI component guidance and patterns. |
| `content/` | UX writing and voice guidance. |
| `design-systems/` | Design-system references and interoperability material. |
| `examples/` | Example screens, templates, and visual fixtures. |
| `frameworks/` | Framework and styling adapter guidance. |
| `scripts/` | Design-token, accessibility, rendering, and UI validation utilities, alongside `api.sh` and `env.sh`. |
| `taste/` | Visual direction and motion guidance. |
| `templates/` | Product design starter files. |
| `tokens/` | JSON design tokens. |
| `workflows/` | Design review, implementation, and governance guidance. |
| `CLAUDE.md` | UX/UI agent instructions for using the kit. |

Keep these as source and reference files. They are not caches or generated output, and scripts or skills refer to them. Do not add broad ignore rules for these directories.

## Local and generated files

`.gitignore` excludes environment files, Python and frontend caches, build output, local WiseAI run data, and local agent state. It also excludes the root `.playwright-mcp/` directory used for browser-tool snapshots. These paths are local artifacts, not application source.

Do not remove local run data, build output, or agent state as part of ordinary source cleanup. Confirm its owner and contents first. Keep `.env` and provider credentials out of version control.
