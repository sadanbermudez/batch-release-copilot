#!/usr/bin/env bash
# Run every offline check. Extra arguments are passed through (e.g. --strict).
set -euo pipefail
cd "$(dirname "$0")"
PY="${PYTHON:-python}"
command -v "$PY" >/dev/null 2>&1 || PY=python3
exec "$PY" scripts/check.py "$@"
