#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export MARKET_MODE="${MARKET_MODE:-real}"
PYTHON="${PYTHON:-.venv/bin/python}"
exec "$PYTHON" -m uvicorn backend.app.main:app --host "${HOST:-127.0.0.1}" --port "${PORT:-8000}"
