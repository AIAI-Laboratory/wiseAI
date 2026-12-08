# AI agent instructions

WiseAI is a new project. Do not assume that earlier repository contents, implementation details, or conventions still apply.

Before making changes:

1. Read `RULE.md` and the relevant documents under `docs/`.
2. Inspect the current working tree and project configuration. Treat documents as product intent, not proof that a feature exists.
3. Ask for clarification when a request depends on an undecided product or architecture choice.
4. Keep changes within the requested scope and preserve unrelated user changes.
5. Use `uv` for Python environment and dependency management. Keep `pyproject.toml` and `uv.lock` in sync.
6. Run checks that exist in the current project. Report only checks you actually ran and their observed results.

## Browser verification lifecycle

When using a browser for verification, close the agent-opened browser session after the checks finish, whether they pass or fail. Do not leave browser tabs open when completing a task unless the user explicitly asks to keep them open for inspection.

## Social content and image work

For social posts, campaign visuals, image prompts, or carousel concepts, read `.agents/skills/wiseai-social-creative/SKILL.md` and any supplied brand guide before planning. Treat that skill as the authoritative project-specific guidance for this work.

Do not commit, push, reset, or discard changes unless explicitly asked. Keep credentials, private data, local databases, and generated artifacts out of version control.
