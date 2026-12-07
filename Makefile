.DEFAULT_GOAL := help

.PHONY: help setup env start stop restart status logs log

help:
	@printf '%s\n' 'WiseAI commands:' '  make setup    Sync Python dependencies with uv' '  make env      Create .env from .env.example if missing' '  make start    Start API in background' '  make stop     Stop API started by Make' '  make restart  Restart API' '  make status   Show managed API status' '  make logs|log Follow API logs (Ctrl-C to exit)' 'Requirements: uv, make, curl, flock'

setup:
	@uv sync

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
