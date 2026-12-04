#!/bin/bash
# Run host-only TLS assessment inside the Increment 4 isolation boundary.
set -euo pipefail
ROOT=/mnt/d/Development/per/ATestFramework
OUT="$ROOT/docs/discovery/fixtures/physical-stage2-prep"
CANDIDATE_SRC=${CANDIDATE_SRC:-/home/ami/atestframework-inc4-candidate}
CANDIDATE_PY=${CANDIDATE_PY:-/home/ami/atestframework-inc4-venv/bin/python}
mkdir -p "$OUT"
WORKDIR=/tmp/atest-stage2-tls-run
rm -rf "$WORKDIR"
mkdir -p "$WORKDIR"
sed 's/\r$//' "$ROOT/tools/isolated_amigent_integration/enter_isolation.sh" > /tmp/enter_isolation.sh
sed 's/\r$//' "$ROOT/tools/physical_stage2_prep/host_tls_assessment.py" > "$WORKDIR/host_tls_assessment.py"
sed 's/\r$//' "$ROOT/tools/physical_stage2_prep/tls_front_reuse.py" > "$WORKDIR/tls_front_reuse.py"
chmod +x /tmp/enter_isolation.sh
/tmp/enter_isolation.sh \
  "$CANDIDATE_PY" \
  "$WORKDIR/host_tls_assessment.py" \
  --amigent-src "$CANDIDATE_SRC" \
  --python "$CANDIDATE_PY" \
  --atest-src "$ROOT/src" \
  --out "$OUT/host_tls_assessment.json"
