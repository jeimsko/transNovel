#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG_DIR="$ROOT_DIR/.local/devlogs"
PID_DIR="$ROOT_DIR/.local/pids"
LOG_FILE="$LOG_DIR/mariadb.log"

mkdir -p "$LOG_DIR" "$PID_DIR"

if ss -ltn | grep -q '127.0.0.1:3307'; then
  echo "MariaDB is already running on 127.0.0.1:3307"
  exit 0
fi

nohup "$ROOT_DIR/run-local-mariadb.sh" >"$LOG_FILE" 2>&1 &
echo $! >"$PID_DIR/mariadb.pid"

sleep 3

if ss -ltn | grep -q '127.0.0.1:3307'; then
  echo "MariaDB started: 127.0.0.1:3307"
  echo "Log: $LOG_FILE"
  exit 0
fi

echo "Failed to start MariaDB."
tail -n 40 "$LOG_FILE" || true
exit 1
