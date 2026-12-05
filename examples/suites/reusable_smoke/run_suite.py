#!/usr/bin/env python3
"""Run the reusable_smoke suite via public framework interfaces only.

Uses SimulatedAdapter, DispositionStore, SequentialQueue, and load_test_file.
Does not modify core framework code and does not import ApolloOS catalogue modules.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from atestframework.adapt.simulated import SimulatedAdapter
from atestframework.disposition.store import DispositionStore
from atestframework.model.load import load_test_file
from atestframework.orchestrate.queue import SequentialQueue
from atestframework.results.types import (
    CleanupDisposition,
    FunctionalVerdict,
    InfrastructureOutcome,
)

SUITE_DIR = Path(__file__).resolve().parent
MANIFEST_PATH = SUITE_DIR / "suite.manifest.json"


def main() -> int:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    state_dir = Path.cwd() / ".atestframework" / "host-state" / "reusable-smoke"
    state_dir.mkdir(parents=True, exist_ok=True)

    store = DispositionStore(state_dir)
    adapter = SimulatedAdapter()
    queue = SequentialQueue(
        store,
        adapter,
        target_id=str(manifest.get("target_id", "sim-reusable-smoke")),
    )

    tests = []
    for rel in manifest["tests"]:
        tests.append(load_test_file(SUITE_DIR / rel))
    queue.enqueue(*tests)
    results = queue.run()

    expected = manifest.get("expected", {})
    summary = []
    mismatches = []
    for result in results:
        exp = expected.get(result.test_id, {})
        exp_fn = exp.get("functional")
        got_fn = result.functional.value if hasattr(result.functional, "value") else str(result.functional)
        row = {
            "test_id": result.test_id,
            "functional": got_fn,
            "infrastructure": result.infrastructure.value
            if hasattr(result.infrastructure, "value")
            else str(result.infrastructure),
            "cleanup": result.cleanup.value
            if hasattr(result.cleanup, "value")
            else str(result.cleanup),
            "tainted": bool(result.tainted),
            "run_id": result.run_id,
        }
        summary.append(row)
        if exp_fn and got_fn != exp_fn:
            mismatches.append(
                f"{result.test_id}: expected functional={exp_fn} got={got_fn}"
            )
        # Suite contract: even intentional FAIL must keep infra COMPLETE and clean.
        if result.infrastructure != InfrastructureOutcome.COMPLETED:
            mismatches.append(f"{result.test_id}: infrastructure not COMPLETED")
        if result.cleanup not in {
            CleanupDisposition.CLEAN,
            CleanupDisposition.CLEANUP_NOT_REQUIRED,
        }:
            mismatches.append(f"{result.test_id}: cleanup not verified clean")
        if result.tainted:
            mismatches.append(f"{result.test_id}: unexpected taint")

    report = {
        "suite_id": manifest["id"],
        "queue_state": queue.state.value,
        "n_results": len(results),
        "results": summary,
        "mismatches": mismatches,
        "state_dir": str(state_dir),
    }
    print(json.dumps(report, indent=2))

    if mismatches:
        print("SUITE_MISMATCH", file=sys.stderr)
        for m in mismatches:
            print(m, file=sys.stderr)
        return 1

    # Expect exactly one functional FAIL (assert demo) and three PASS.
    passes = sum(1 for r in results if r.functional == FunctionalVerdict.PASS)
    fails = sum(1 for r in results if r.functional == FunctionalVerdict.FAIL)
    if passes != 3 or fails != 1:
        print(
            f"SUITE_COUNT unexpected passes={passes} fails={fails}",
            file=sys.stderr,
        )
        return 1

    print("SUITE_PASS", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
