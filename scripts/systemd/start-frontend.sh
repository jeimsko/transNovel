#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
FRONTEND_DIR="$ROOT_DIR/frontend"

cd "$FRONTEND_DIR"

export BACKEND_BASE_URL="${BACKEND_BASE_URL:-http://127.0.0.1:8000}"
export NEXT_PUBLIC_BACKEND_BASE_URL="${NEXT_PUBLIC_BACKEND_BASE_URL:-http://127.0.0.1:8000}"
export NODE_ENV=production

exec ./npmw run start -- --hostname 127.0.0.1 --port 3000
