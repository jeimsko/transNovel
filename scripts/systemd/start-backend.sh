#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

cd "$ROOT_DIR"

export PYTHONUNBUFFERED=1
export TRANSNOVEL_PUBLIC_BACKEND_BASE_URL="${TRANSNOVEL_PUBLIC_BACKEND_BASE_URL:-http://127.0.0.1:8000}"

exec "$ROOT_DIR/.venv/bin/uvicorn" main:app --host 127.0.0.1 --port 8000
