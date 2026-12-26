SHELL := /bin/bash

PYTHON ?= backend/.venv/bin/python
RUFF ?= backend/.venv/bin/ruff
MYPY ?= backend/.venv/bin/mypy

.DEFAULT_GOAL := help

.PHONY: help setup-dev format check check-syntax lint-backend typecheck-backend test-backend typecheck-frontend build-frontend _require-venv

help: ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'

_require-venv:
	@if [ ! -x "$(PYTHON)" ]; then \
		echo "Missing $(PYTHON). Run 'make setup-dev' first." >&2; \
		exit 1; \
	fi

setup-dev: ## Install backend dev tools (venv, ruff, mypy, httpx) and frontend dependencies
	@if [ ! -x backend/.venv/bin/python ]; then \
		if command -v uv >/dev/null 2>&1; then \
			uv venv --python 3.12 backend/.venv; \
		else \
			python3 -m venv backend/.venv; \
		fi; \
	fi
	@if command -v uv >/dev/null 2>&1; then \
		uv pip install --python backend/.venv/bin/python -r backend/requirements-dev.txt; \
	else \
		backend/.venv/bin/pip install --upgrade pip && backend/.venv/bin/pip install -r backend/requirements-dev.txt; \
	fi
	@if [ ! -d frontend/node_modules ]; then \
		cd frontend && npm ci --no-audit --no-fund; \
	fi

check-syntax: _require-venv ## Check Python bytecode syntax, shell script, JS vendor syntax, JSON configs, and Docker Compose config
	$(PYTHON) -m compileall -q backend/app backend/tests
	bash -n studio
	$(PYTHON) -c "import json, pathlib; [json.loads(pathlib.Path(p).read_text(encoding='utf-8')) for p in ('frontend/package.json', 'frontend/tsconfig.json')]"
	@if command -v node >/dev/null 2>&1; then node --check backend/app/vendor/three.module.js; fi
	docker compose config -q

format: _require-venv ## Format backend Python code with ruff format
	$(RUFF) format --config backend/pyproject.toml backend/app backend/tests

lint-backend: _require-venv ## Run ruff lint and format checks on backend/app and backend/tests
	$(RUFF) check --config backend/pyproject.toml backend/app backend/tests
	$(RUFF) format --check --config backend/pyproject.toml backend/app backend/tests

typecheck-backend: _require-venv ## Run mypy type checking on backend/app and backend/tests
	cd backend && ../$(MYPY) --config-file pyproject.toml app tests

test-backend: _require-venv ## Run backend unit tests
	cd backend && ../$(PYTHON) -m unittest discover -s tests -v

typecheck-frontend: ## Run TypeScript type checking (tsc --noEmit)
	cd frontend && npm run typecheck

build-frontend: ## Build frontend production bundle (includes typecheck)
	cd frontend && npm run build

check: check-syntax lint-backend typecheck-backend test-backend typecheck-frontend build-frontend ## Run all syntax, lint, typecheck, test, and build checks
