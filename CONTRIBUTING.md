# Contributing to WiseAI

For bugs and feature requests, [open an issue](https://github.com/AIAI-Laboratory/wiseAI/issues). [PolyForm Strict 1.0.0](LICENSE) permits noncommercial purposes but does not grant rights to distribute or modify the software. Do not submit code for inclusion unless the copyright holder has separately authorized it in writing.

## Set up

WiseAI requires Python 3.12 or later, [uv](https://docs.astral.sh/uv/), `make`, `curl`, and `flock` (util-linux on Linux). Clone the repository and install its dependencies:

```sh
git clone https://github.com/AIAI-Laboratory/wiseAI.git
cd wiseAI
make setup
```

Provider credentials are not needed for the automated test suite. Do not commit `.env` files or real API keys.

## Before opening a pull request

Run the checks used by the project. Ruff targets WiseAI runtime code and tests; the repository also contains separate UX/UI kit scripts.

```sh
uv run pytest
uv run ruff check src/wiseai tests
uv build
```

Describe the problem and the change in the pull request. Include tests for behavior changes, and update the relevant documentation when a public API or command changes. Keep unrelated cleanup out of the change.

## Scope and safety

The API is a local test service without authentication or rate limiting. Keep it bound to `127.0.0.1`; do not add instructions that expose it publicly without the required access controls.

Search excerpts and generated content need human review. Do not describe them as verified facts or publishable output without review.
