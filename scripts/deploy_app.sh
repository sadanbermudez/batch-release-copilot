#!/usr/bin/env bash
# Build and deploy the Databricks App (brc-deviation-console). Needs the databricks CLI on PATH, profile brc.
set -euo pipefail
B=${BRC_APP_BUILD:-$(cygpath -m "${TMPDIR:-/tmp}")/brc_app_build}
rm -rf "$B"; mkdir -p "$B"
cp app/app.py app/requirements.txt "$B"/
: "${BRC_WAREHOUSE_ID:?set BRC_WAREHOUSE_ID (SQL warehouse id)}"
sed "s/__BRC_WAREHOUSE_ID__/$BRC_WAREHOUSE_ID/" app/app.yaml > "$B"/app.yaml
cp -r src/brc "$B"/brc
find "$B" -name __pycache__ -type d -prune -exec rm -rf {} +
databricks apps create brc-deviation-console -p brc --no-compute 2>/dev/null || true
WS=/Workspace/Users/$(databricks current-user me -p brc | python -c "import sys,json;print(json.load(sys.stdin)['userName'])")/brc-app
databricks workspace import-dir "$B" "$WS" --overwrite -p brc
databricks apps deploy brc-deviation-console --source-code-path "$WS" -p brc
