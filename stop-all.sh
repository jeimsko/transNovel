#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_DIR="$ROOT_DIR/.local/pids"

stop_from_pidfile() {
  local name="$1"
  local pidfile="$2"

  if [ ! -f "$pidfile" ]; then
    return 0
  fi

  local pid
  pid="$(cat "$pidfile")"

  if kill -0 "$pid" 2>/dev/null; then
    kill "$pid" 2>/dev/null || true
    echo "Stopped $name (pid $pid)"
  fi

  rm -f "$pidfile"
}

stop_from_pidfile "frontend" "$PID_DIR/frontend.pid"
stop_from_pidfile "backend" "$PID_DIR/backend.pid"

if ss -lx | grep -q '/home/koyn/workspace/transNovel/.local/mariadb/run/mariadb.sock'; then
  "$ROOT_DIR/stop-local-mariadb.sh" >/dev/null 2>&1 || true
  echo "Stopped MariaDB"
fi
