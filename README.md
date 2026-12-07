# WiseAI

WiseAI is a new project. Its product and design context is documented in [`docs/`](docs/00-overview.md). Those documents describe intended behavior; they do not confirm that application features are implemented.

## Requirements

- Python 3.12 or later
- [uv](https://docs.astral.sh/uv/)

## Set up the Python environment

Install uv using the [official installation instructions](https://docs.astral.sh/uv/getting-started/installation/), then run:

```sh
uv sync
```

Add runtime dependencies with `uv add <package>` and development dependencies with `uv add --dev <package>`. Commit both `pyproject.toml` and `uv.lock` so environments resolve from the same dependency lock.

## Brand assets

[`assets/brand/`](assets/brand/) contains the reusable WiseAI brand files:

- `wiseai-mark.svg`: standalone N mark.
- `favicon.svg` and `favicon.ico`: browser icons.

## Project guidance

- [`AGENTS.md`](AGENTS.md): instructions for AI coding agents.
- [`RULE.md`](RULE.md): project rules.
- [`docs/00-overview.md`](docs/00-overview.md): product overview and links to the design documents.

Application code, runtime commands, and test instructions will be documented after they are added and verified.
