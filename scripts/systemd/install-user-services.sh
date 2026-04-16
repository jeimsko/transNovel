#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
UNIT_SOURCE_DIR="$ROOT_DIR/ops/systemd"
UNIT_TARGET_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"

mkdir -p "$UNIT_TARGET_DIR"

for unit_name in \
  transnovel-mariadb.service \
  transnovel-backend.service \
  transnovel-frontend.service; do
  sed "s|__ROOT_DIR__|$ROOT_DIR|g" \
    "$UNIT_SOURCE_DIR/$unit_name" \
    >"$UNIT_TARGET_DIR/$unit_name"
done

systemctl --user daemon-reload
systemctl --user enable --now \
  transnovel-mariadb.service \
  transnovel-backend.service \
  transnovel-frontend.service

echo "Installed user services into: $UNIT_TARGET_DIR"
systemctl --user --no-pager --full status \
  transnovel-mariadb.service \
  transnovel-backend.service \
  transnovel-frontend.service || true

linger_state="$(
  loginctl show-user "$USER" -p Linger 2>/dev/null | sed 's/^Linger=//' || true
)"

if [ "${linger_state:-unknown}" != "yes" ]; then
  cat <<EOF
Note: loginctl reports Linger=${linger_state:-unknown}.
These services now auto-start with your user session and auto-restart on failure.
To keep them running even after a full logout or immediately after boot, root must run:
  sudo loginctl enable-linger $USER
EOF
fi
