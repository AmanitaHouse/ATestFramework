# Isolated AmiGent integration harness (Increment 4)

Host-local only. Not part of ordinary CI. Requires WSL2 Linux namespaces.

1. `setup_linux_candidate.sh` — prepare pinned AmiGent candidate (network OK; before isolation).
2. `enter_isolation.sh` — ephemeral loopback-only + WSL-interop mask.
3. `run_framework_e2e.py` — framework adapter path against AmiGent + FakeAmiga.
4. `run_all.sh` — convenience wrapper.

See [`docs/discovery/isolated-amigent-integration.md`](../../docs/discovery/isolated-amigent-integration.md).
