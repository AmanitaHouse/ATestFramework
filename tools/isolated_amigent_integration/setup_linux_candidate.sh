#!/bin/bash
# Prepare a dedicated Linux AmiGent candidate at the pinned revision.
# Does not modify Windows/WSL production AmiGent installs.
set -euo pipefail

PIN=f3990b6bcb1c08155da50701eea488d9ecf748ff
AMIGENT_REPO=${AMIGENT_REPO:-/mnt/d/Development/per/amigent}
DEST=${1:-$HOME/atestframework-inc4-candidate}
VENV=${2:-$HOME/atestframework-inc4-venv}

echo "Preparing candidate at $DEST (pin $PIN)"
rm -rf "$DEST"
mkdir -p "$DEST"
git -C "$AMIGENT_REPO" archive --format=tar "$PIN" | tar -x -C "$DEST"
echo "$PIN" > "$DEST/.atest_pinned_revision"
# Record clean status explicitly for archive checkouts.
echo "clean" > "$DEST/.atest_source_status"

if [[ ! -d "$VENV" ]]; then
  python3 -m venv "$VENV"
fi
# shellcheck disable=SC1091
source "$VENV/bin/activate"
python -m pip install -U pip wheel
# Install candidate and MCP dependency before any isolated provider execution.
python -m pip install -e "$DEST"
python -m pip install "mcp>=1.2"

python - <<PY
import importlib.metadata, json, sys
from pathlib import Path
import amigent, amigent.server as server
pin = Path("$DEST/.atest_pinned_revision").read_text().strip()
assert pin == "$PIN", pin
print(json.dumps({
  "executable": sys.executable,
  "package_file": str(Path(amigent.__file__).resolve()),
  "package_version": amigent.__version__,
  "mcp_version": importlib.metadata.version("mcp"),
  "has_amiga_baseline": hasattr(server, "amiga_baseline"),
  "intersection": sorted(server.READ_ONLY_TOOLS & server.TESTING_TOOLS),
  "source_revision": pin,
}, indent=2))
PY

echo "Candidate ready: $VENV/bin/python -m amigent.server"
