#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="/home/koyn/workspace/transNovel"
MARIADB_ROOT="$ROOT_DIR/.local/mariadb"
MARIADB_BASE="$MARIADB_ROOT/mariadb-10.11.11-linux-systemd-x86_64"
MARIADB_DATA="$MARIADB_ROOT/data"
MARIADB_RUN="$MARIADB_ROOT/run"
MARIADB_LOGS="$MARIADB_ROOT/logs"
MARIADB_TMP="$MARIADB_ROOT/tmp"
MARIADB_CONFIG="$MARIADB_ROOT/my.cnf"

export LD_LIBRARY_PATH="$MARIADB_BASE/lib:${LD_LIBRARY_PATH:-}"

mkdir -p "$MARIADB_DATA" "$MARIADB_RUN" "$MARIADB_LOGS" "$MARIADB_TMP"

if [ ! -d "$MARIADB_DATA/mysql" ]; then
  "$MARIADB_BASE/scripts/mariadb-install-db" \
    --no-defaults \
    --basedir="$MARIADB_BASE" \
    --datadir="$MARIADB_DATA" \
    --auth-root-authentication-method=normal \
    --skip-test-db
fi

exec "$MARIADB_BASE/bin/mariadbd" --defaults-file="$MARIADB_CONFIG"
