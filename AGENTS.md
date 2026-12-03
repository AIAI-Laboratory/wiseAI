# Agent instructions

Before changing or reviewing this repository, read `RULE.md`. It is the source of truth for project structure, module boundaries, formatting, migrations, configuration, and verification.

- Use `pyproject.toml` for exact Python tool settings; do not copy tool configuration into other docs.
- Prefer the current source tree and `README.md` over older architecture notes. Verify routes, services, and workflow steps in code before documenting them.
- For code changes, follow `RULE.md`, update the focused tests, and run the relevant project checks from `README.md`.
- Keep real credentials, local databases/artifacts, and agent-tool state out of commits. Keep `.env.example` placeholders-only.
