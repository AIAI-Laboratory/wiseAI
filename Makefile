.DEFAULT_GOAL := help

.PHONY: help setup env start stop restart status logs log

help:
	@printf '%s\n' 'WiseAI commands:' '  make setup    Sync dependencies and build the web interface' '  make env      Create .env from .env.example if missing' '  make start    Build the web interface and start the API' '  make stop     Stop API started by Make' '  make restart  Rebuild the interface and restart the API' '  make status   Show managed API status' '  make logs|log Follow API logs (Ctrl-C to exit)' 'Requirements: uv, npm, make, curl, flock'

setup:
	@uv sync
	@npm ci
	@npm run build:web

env:
	@sh scripts/env.sh

start:
	@sh scripts/api.sh start

stop:
	@sh scripts/api.sh stop

restart:
	@sh scripts/api.sh restart

status:
	@sh scripts/api.sh status

logs:
	@sh scripts/api.sh logs

log: logs
