#!/usr/bin/env bash
set -euo pipefail

CHROME_BIN="${TRANSNOVEL_SELENIUM_CHROME_BINARY:-/usr/bin/google-chrome}"
PROFILE_DIR="${TRANSNOVEL_DEEPSEEK_WEB_2_USER_DATA_DIR:-$HOME/.config/google-chrome-transnovel-deepseek-2}"
PROFILE_NAME="${TRANSNOVEL_DEEPSEEK_WEB_2_PROFILE_DIRECTORY:-Default}"
DEBUG_PORT="${TRANSNOVEL_DEEPSEEK_WEB_2_DEBUGGER_PORT:-9333}"

mkdir -p "$PROFILE_DIR"

exec "$CHROME_BIN" \
  --user-data-dir="$PROFILE_DIR" \
  --profile-directory="$PROFILE_NAME" \
  --remote-debugging-port="$DEBUG_PORT" \
  --no-first-run \
  --no-default-browser-check \
  "https://chat.deepseek.com/"
