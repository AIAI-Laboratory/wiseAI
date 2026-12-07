# WiseAI project rules

## Project state

WiseAI is a new project. Do not carry over assumptions about its stack, architecture, APIs, or features from an earlier repository state. Confirm each implementation detail in the current working tree or with the user.

The repository uses `uv` for Python project and dependency management. `pyproject.toml` defines project metadata and `uv.lock` records resolved dependencies. Do not edit the lockfile by hand; use `uv add`, `uv remove`, or `uv lock`.

## Documentation

- Read relevant files under `docs/` before implementing product behavior.
- Treat design documents as intended behavior, not evidence of an existing implementation.
- Write project-facing documentation in clear, standard English unless the user requests another language.
- Keep setup, architecture, API, and test instructions limited to details verified in the current project.

## Changes and safety

- Make the smallest change that meets the request.
- Preserve unrelated user changes. Do not reset, restore, or delete files outside the requested scope.
- Keep credentials, personal data, local databases, and generated artifacts out of version control.
- Validate untrusted input and preserve error handling that prevents data loss or unsafe behavior.

## Verification

- Inspect the project configuration before selecting test, lint, or build commands.
- Run relevant checks available in the repository and report their actual outcomes.
- If no applicable check exists, state that plainly rather than inventing one.
