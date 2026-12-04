#!/bin/bash
set -euo pipefail
ROOT=/mnt/d/Development/per/ATestFramework
OUT="$ROOT/.atestframework/candidate-runtime/inc4-obs-lifecycle"
ISO="$ROOT/.atestframework/candidate-runtime/isolation-feasibility.json"
rm -rf "$OUT"
mkdir -p "$OUT"
test -f "$ISO"
sed 's/\r$//' "$ROOT/tools/isolated_amigent_integration/enter_isolation.sh" > /tmp/enter_isolation.sh
sed 's/\r$//' "$ROOT/tools/isolated_amigent_integration/run_framework_e2e.py" > /tmp/run_framework_e2e.py
sed 's/\r$//' "$ROOT/tools/isolated_amigent_integration/run_observation_lifecycle_e2e.py" > /tmp/run_observation_lifecycle_e2e.py
chmod +x /tmp/enter_isolation.sh
export PYTHONPATH="/mnt/d/Development/per/ATestFramework/src:/home/ami/atestframework-inc4-candidate/tests${PYTHONPATH:+:$PYTHONPATH}"
/tmp/enter_isolation.sh \
  /home/ami/atestframework-inc4-venv/bin/python \
  /tmp/run_observation_lifecycle_e2e.py \
  --amigent-src /home/ami/atestframework-inc4-candidate \
  --python /home/ami/atestframework-inc4-venv/bin/python \
  --atest-src "$ROOT/src" \
  --out "$OUT" \
  --isolation-evidence "$ISO"
