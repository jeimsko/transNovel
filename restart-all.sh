#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

kill_listeners_on_port() {
  local port="$1"
  local name="$2"

  local pids=""
  pids="$(
    {
      ss -ltnp "( sport = :$port )" 2>/dev/null | grep -o 'pid=[0-9]*' | cut -d= -f2
      lsof -n -iTCP:"$port" -sTCP:LISTEN -t 2>/dev/null
    } | sort -u || true
  )"
  if [ -z "$pids" ]; then
    return 0
  fi

  echo "Force stopping $name listeners on port $port: $pids"
  kill $pids 2>/dev/null || true
  sleep 2

  pids="$(
    {
      ss -ltnp "( sport = :$port )" 2>/dev/null | grep -o 'pid=[0-9]*' | cut -d= -f2
      lsof -n -iTCP:"$port" -sTCP:LISTEN -t 2>/dev/null
    } | sort -u || true
  )"
  if [ -n "$pids" ]; then
    echo "Force killing lingering $name listeners on port $port: $pids"
    kill -9 $pids 2>/dev/null || true
  fi
}

echo "Stopping services..."
"$ROOT_DIR/stop-all.sh" || true

# stop-all.sh가 놓친 리슨 프로세스까지 한 번 더 정리한다.
kill_listeners_on_port 3000 "frontend"
kill_listeners_on_port 8000 "backend"
kill_listeners_on_port 3307 "mariadb"

echo "Starting services..."
"$ROOT_DIR/run-all.sh"
