#!/usr/bin/env bash
set -euo pipefail

# Start Universal Study Hub locally (works 100% offline with vendored KaTeX)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export STUDY_HUB_ENV="${STUDY_HUB_ENV:-local}"
PORT="${1:-${PORT:-8751}}"
URL="http://127.0.0.1:${PORT}/"

echo "Starting Study Hub locally at ${URL} (offline-ready)..."
cd "${SCRIPT_DIR}"

if command -v open >/dev/null 2>&1; then
  (sleep 1 && open "${URL}") &
elif command -v xdg-open >/dev/null 2>&1; then
  (sleep 1 && xdg-open "${URL}") &
fi

exec python3 -B -u "${SCRIPT_DIR}/server.py" --port "${PORT}"
