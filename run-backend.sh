#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG_DIR="$ROOT_DIR/.local/devlogs"
PID_DIR="$ROOT_DIR/.local/pids"
LOG_FILE="$LOG_DIR/backend.log"

mkdir -p "$LOG_DIR" "$PID_DIR"

if ss -ltn | grep -q '127.0.0.1:8000'; then
  echo "Backend is already running on http://127.0.0.1:8000"
  exit 0
fi

if [[ -f "$PID_DIR/backend.pid" ]]; then
  EXISTING_PID="$(cat "$PID_DIR/backend.pid" 2>/dev/null || true)"
  if [[ -n "${EXISTING_PID:-}" ]] && ps -p "$EXISTING_PID" >/dev/null 2>&1; then
    echo "Backend already running (pid $EXISTING_PID)."
    exit 0
  fi
  rm -f "$PID_DIR/backend.pid"
fi

nohup bash -lc "
  cd '$ROOT_DIR' &&
  source .venv/bin/activate &&
  RELOAD_FLAG=''
  case \"\${TRANSNOVEL_BACKEND_RELOAD:-0}\" in
    1|true|TRUE|yes|YES|on|ON)
      RELOAD_FLAG='--reload'
      ;;
  esac &&
  exec uvicorn main:app \$RELOAD_FLAG --host 127.0.0.1 --port 8000
" >"$LOG_FILE" 2>&1 &
NEW_PID=$!
echo "$NEW_PID" >"$PID_DIR/backend.pid"

for _ in $(seq 1 30); do
  if ss -ltn | grep -q '127.0.0.1:8000'; then
    echo "Backend started: http://127.0.0.1:8000"
    echo "Log: $LOG_FILE"
    RUNNING_PID="$(lsof -n -iTCP:8000 -sTCP:LISTEN -t 2>/dev/null | head -n 1)"
    if [[ -n "${RUNNING_PID:-}" ]]; then
      echo "$RUNNING_PID" >"$PID_DIR/backend.pid"
    else
      echo "$NEW_PID" >"$PID_DIR/backend.pid"
    fi
    exit 0
  fi
  sleep 1
done

echo "Failed to start backend."
tail -n 40 "$LOG_FILE" || true
exit 1
