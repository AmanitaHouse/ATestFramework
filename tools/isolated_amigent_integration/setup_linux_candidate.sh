#!/bin/bash
# Prepare a dedicated Linux AmiGent candidate at the pinned revision.
# Does not modify Windows/WSL production AmiGent installs.
# Does NOT import AmiGent provider code here (R48) — identity probing runs
# only inside the verified isolation boundary via run_framework_e2e.py.
set -euo pipefail

PIN=f3990b6bcb1c08155da50701eea488d9ecf748ff
TREE=3e37e1706c217ed3ee941e4b5e873015d5978423
DIGEST=26752f2e0d570f35d2ca7f8148d16575afc0034ffb8d061a145b52d5aa0edd1c
AMIGENT_REPO=${AMIGENT_REPO:-/mnt/d/Development/per/amigent}
DEST=${1:-$HOME/atestframework-inc4-candidate}
VENV=${2:-$HOME/atestframework-inc4-venv}

echo "Preparing candidate at $DEST (pin $PIN tree $TREE)"
rm -rf "$DEST"
mkdir -p "$DEST"
# Confirm git objects before archive.
ACTUAL_TREE=$(git -C "$AMIGENT_REPO" rev-parse "$PIN^{tree}")
if [[ "$ACTUAL_TREE" != "$TREE" ]]; then
  echo "pinned tree mismatch: $ACTUAL_TREE != $TREE" >&2
  exit 1
fi
git -C "$AMIGENT_REPO" archive --format=tar "$PIN" | tar -x -C "$DEST"
echo "$PIN" > "$DEST/.atest_pinned_revision"
echo "$TREE" > "$DEST/.atest_pinned_tree"
echo "clean" > "$DEST/.atest_source_status"

# Reproducible content digest of src/ (must match PINNED_CANDIDATE_SRC_DIGEST).
COMPUTED=$(python3 - <<PY
import hashlib
from pathlib import Path
root = Path("$DEST") / "src"
h = hashlib.sha256()
for path in sorted(root.rglob("*")):
    if not path.is_file():
        continue
    if "__pycache__" in path.parts or path.name.endswith(".pyc"):
        continue
    if any(part.endswith(".egg-info") for part in path.parts):
        continue
    rel = path.relative_to(root).as_posix()
    h.update(rel.encode()); h.update(b"\0")
    h.update(hashlib.sha256(path.read_bytes()).digest())
print(h.hexdigest())
PY
)
if [[ "$COMPUTED" != "$DIGEST" ]]; then
  echo "src digest mismatch: $COMPUTED != $DIGEST" >&2
  exit 1
fi
echo "$DIGEST" > "$DEST/.atest_src_digest"

if [[ ! -d "$VENV" ]]; then
  python3 -m venv "$VENV"
fi
# shellcheck disable=SC1091
source "$VENV/bin/activate"
python -m pip install -U pip wheel
# Install dependencies only — do not import amigent.server here.
python -m pip install -e "$DEST"
python -m pip install "mcp>=1.2"

python - <<PY
import importlib.metadata, json, sys
from pathlib import Path
# Metadata-only check; do not import amigent.server / provider code.
dist = importlib.metadata.distribution("amigent")
print(json.dumps({
  "venv_python": str(Path(sys.prefix) / "bin" / "python"),
  "package_version": dist.version,
  "mcp_version": importlib.metadata.version("mcp"),
  "pinned_revision": "$PIN",
  "pinned_tree": "$TREE",
  "src_digest": "$DIGEST",
  "note": "Provider imports deferred until isolated identity probe",
}, indent=2))
PY

echo "Candidate ready (no provider import): $VENV/bin/python"
echo "Run identity probe only under enter_isolation.sh / run_framework_e2e.py"
