#!/usr/bin/env bash
# Thin wrapper: use the project venv if present, else any python3 with the package installed.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
if [ -x "$ROOT/.venv/bin/python" ]; then
  exec "$ROOT/.venv/bin/python" "$ROOT/scripts/smoke.py" "$@"
fi
exec python3 "$ROOT/scripts/smoke.py" "$@"
