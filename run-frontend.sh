#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG_DIR="$ROOT_DIR/.local/devlogs"
PID_DIR="$ROOT_DIR/.local/pids"
LOG_FILE="$LOG_DIR/frontend.log"

mkdir -p "$LOG_DIR" "$PID_DIR"

if ss -ltn | grep -q '127.0.0.1:3000'; then
  echo "Frontend is already running on http://127.0.0.1:3000"
  exit 0
fi

FRONTEND_COMMAND="exec ./npmw run dev -- --hostname 127.0.0.1 --port 3000"
if [[ -n "${CODEX_CI:-}" ]]; then
  if [[ -f "$ROOT_DIR/frontend/.next/lock" ]] && ! pgrep -af "next build" >/dev/null 2>&1; then
    rm -f "$ROOT_DIR/frontend/.next/lock"
  fi
  FRONTEND_COMMAND="./npmw run build && exec ./npmw run start -- --hostname 127.0.0.1 --port 3000"
fi

nohup bash -lc "
  cd '$ROOT_DIR/frontend' &&
  unset CODEX_CI CI DEBUG NEXT_TEST_MODE __NEXT_TEST_MODE NEXT_PRIVATE_TEST_PROXY &&
  $FRONTEND_COMMAND
" >"$LOG_FILE" 2>&1 &
echo $! >"$PID_DIR/frontend.pid"

for _ in $(seq 1 90); do
  if ss -ltn | grep -q '127.0.0.1:3000'; then
    echo "Frontend started: http://127.0.0.1:3000"
    echo "Log: $LOG_FILE"
    exit 0
  fi
  sleep 1
done

echo "Failed to start frontend."
tail -n 60 "$LOG_FILE" || true
exit 1
