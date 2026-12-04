#!/bin/bash
# Restricted physical admission verification inside Increment 4 isolation.
set -euo pipefail
ROOT=/mnt/d/Development/per/ATestFramework
OUT="$ROOT/docs/discovery/fixtures/physical-stage2-prep"
CANDIDATE_SRC=${CANDIDATE_SRC:-/home/ami/atestframework-inc4-candidate}
CANDIDATE_PY=${CANDIDATE_PY:-/home/ami/atestframework-inc4-venv/bin/python}
mkdir -p "$OUT"
WORKDIR=/tmp/atest-phys-adm-run
rm -rf "$WORKDIR"
mkdir -p "$WORKDIR"
sed 's/\r$//' "$ROOT/tools/isolated_amigent_integration/enter_isolation.sh" > /tmp/enter_isolation.sh
for f in host_tls_assessment.py tls_front_reuse.py run_physical_admission_verify.py; do
  sed 's/\r$//' "$ROOT/tools/physical_stage2_prep/$f" > "$WORKDIR/$f"
done
chmod +x /tmp/enter_isolation.sh
/tmp/enter_isolation.sh \
  "$CANDIDATE_PY" \
  "$WORKDIR/run_physical_admission_verify.py" \
  --amigent-src "$CANDIDATE_SRC" \
  --python "$CANDIDATE_PY" \
  --atest-src "$ROOT/src" \
  --out "$OUT/physical_admission_verify.json"
