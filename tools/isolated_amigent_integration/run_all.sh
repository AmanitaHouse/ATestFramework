#!/bin/bash
set -euo pipefail
ROOT=/mnt/d/Development/per/ATestFramework
OUT="$ROOT/.atestframework/candidate-runtime/inc4-e2e-r47"
ISO="$ROOT/.atestframework/candidate-runtime/isolation-feasibility.json"
rm -rf "$OUT"
mkdir -p "$OUT"
# Refresh candidate digest/tree files without provider import.
sed 's/\r$//' "$ROOT/tools/isolated_amigent_integration/setup_linux_candidate.sh" > /tmp/setup_linux_candidate.sh
bash /tmp/setup_linux_candidate.sh
sed 's/\r$//' "$ROOT/tools/isolated_amigent_integration/enter_isolation.sh" > /tmp/enter_isolation.sh
sed 's/\r$//' "$ROOT/tools/isolated_amigent_integration/run_framework_e2e.py" > /tmp/run_framework_e2e.py
chmod +x /tmp/enter_isolation.sh
/tmp/enter_isolation.sh \
  /home/ami/atestframework-inc4-venv/bin/python \
  /tmp/run_framework_e2e.py \
  --amigent-src /home/ami/atestframework-inc4-candidate \
  --python /home/ami/atestframework-inc4-venv/bin/python \
  --atest-src "$ROOT/src" \
  --out "$OUT" \
  --isolation-evidence "$ISO"
