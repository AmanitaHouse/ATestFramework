#!/usr/bin/env bash
# Create an annotated tag only after identity checks pass.
set -euo pipefail
ROOT="$(git rev-parse --show-toplevel)"
bash "$ROOT/tools/check-git-identity.sh" tag
exec git tag -a "$@"
