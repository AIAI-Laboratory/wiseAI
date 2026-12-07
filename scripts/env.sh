#!/bin/sh
set -eu

PROJECT_ROOT=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
cd "$PROJECT_ROOT"

if [ -e .env ] || [ -L .env ]; then
    printf '%s\n' '.env already exists; leaving it unchanged.'
else
    cp -n .env.example .env
    printf '%s\n' 'Created .env from .env.example.'
fi
