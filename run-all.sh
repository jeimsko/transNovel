#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

"$ROOT_DIR/run-db.sh"
"$ROOT_DIR/run-backend.sh"
"$ROOT_DIR/run-frontend.sh"

cat <<'EOF'

All services are ready.
- Frontend: http://127.0.0.1:3000
- Backend:  http://127.0.0.1:8000
- MariaDB:  127.0.0.1:3307
EOF
