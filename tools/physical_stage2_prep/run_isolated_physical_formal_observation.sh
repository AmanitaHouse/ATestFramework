#!/bin/bash
# Phase 3 formal observation (path verification) inside Increment 4 isolation.
# Pinned AmiGent candidate + FakeAmiga/TlsFront on loopback only. No physical contact.
set -euo pipefail
ROOT=${ROOT:-/mnt/d/Development/per/ATestFramework}
OUT="$ROOT/docs/discovery/fixtures/phase3-physical-formal-observation"
CANDIDATE_SRC=${CANDIDATE_SRC:-/home/ami/atestframework-inc4-candidate}
CANDIDATE_PY=${CANDIDATE_PY:-/home/ami/atestframework-inc4-venv/bin/python}
mkdir -p "$OUT"
WORKDIR=/tmp/atest-phys-formal-obs-run
rm -rf "$WORKDIR"
mkdir -p "$WORKDIR"
sed 's/\r$//' "$ROOT/tools/isolated_amigent_integration/enter_isolation.sh" > /tmp/enter_isolation.sh
for f in host_tls_assessment.py tls_front_reuse.py formal_observation_offline_world.py \
    run_physical_formal_observation_verify.py; do
  sed 's/\r$//' "$ROOT/tools/physical_stage2_prep/$f" > "$WORKDIR/$f"
done
chmod +x /tmp/enter_isolation.sh
/tmp/enter_isolation.sh \
  "$CANDIDATE_PY" \
  "$WORKDIR/run_physical_formal_observation_verify.py" \
  --mode isolated \
  --amigent-src "$CANDIDATE_SRC" \
  --python "$CANDIDATE_PY" \
  --atest-src "$ROOT/src" \
  --spec "$ROOT/examples/tests/observe_directory_listing_physical_ram_smoke.json" \
  --out "$OUT/isolated_rehearsal.json"
