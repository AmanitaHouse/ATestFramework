#!/bin/bash
set -euo pipefail
ROOT=/mnt/d/Development/per/ATestFramework
OUT="$ROOT/.atestframework/candidate-runtime/inc4-e2e-dbg"
DEST="$ROOT/docs/discovery/fixtures/isolated-amigent-integration-inc4"
mkdir -p "$DEST"
for f in summary.json boundary_runtime_check.json isolation_evidence.json runtime_identity.json \
         scenario_success.json scenario_sparse.json scenario_connection_failure.json \
         scenario_interrupt.json scenario_nested_markers.json; do
  cp "$OUT/$f" "$DEST/$f"
done
ls -la "$DEST"
