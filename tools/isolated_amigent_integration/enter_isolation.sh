#!/bin/bash
# Enter an ephemeral loopback-only boundary using existing Linux namespaces.
# Does not modify shared WSL networking, persistent firewall, or host interop.
# Usage: enter_isolation.sh <command> [args...]
set -euo pipefail

if [[ "${ATEST_ALREADY_ISOLATED:-0}" == "1" ]]; then
  exec "$@"
fi

export ATEST_ALREADY_ISOLATED=1
exec unshare -Urmn bash -c '
  set -euo pipefail
  ip link set lo up
  # Disable WSL Windows-interop binfmt inside this mount namespace only.
  mount -t binfmt_misc none /proc/sys/fs/binfmt_misc 2>/dev/null || true
  # Mask WSL interop AF_UNIX sockets (host /run/WSL remains intact).
  if [[ -d /run/WSL ]]; then
    mkdir -p /tmp/atest-empty-run
    mount -t tmpfs -o size=1m,mode=755 tmpfs /tmp/atest-empty-run
    mount --bind /tmp/atest-empty-run /run/WSL
  fi
  unset WSL_INTEROP || true
  export WSL_INTEROP=""
  # Optional: obscure Windows system drive for defence in depth (keep /mnt/d for project).
  if [[ -d /mnt/c ]]; then
    mkdir -p /tmp/atest-empty-c
    mount -t tmpfs -o size=1m,mode=000 tmpfs /tmp/atest-empty-c
    mount --bind /tmp/atest-empty-c /mnt/c || true
  fi
  exec "$@"
' bash "$@"
