from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from atestframework.adapt.simulated import SimulatedAdapter
from atestframework.disposition.store import DispositionStore
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.model.load import load_test_file_with_raw
from atestframework.results.types import (
    CleanupDisposition,
    FunctionalVerdict,
    InfrastructureOutcome,
)
from atestframework.validate.validate import validate_test_definition


def default_state_dir() -> Path:
    """Persistent local evidence/state under the ignored .atestframework workspace."""
    root = Path.cwd() / ".atestframework" / "host-state"
    root.mkdir(parents=True, exist_ok=True)
    return root


def exit_code_for(result) -> int:
    """Provisional CLI exit convention — does not collapse result dimensions.

    0 = entirely successful execution
    2 = functional assertion FAIL with otherwise successful infra/cleanup
    1 = infrastructure failure, taint, cleanup failure, or blocked execution
    """
    clean_ok = result.cleanup in {
        CleanupDisposition.CLEAN,
        CleanupDisposition.CLEANUP_NOT_REQUIRED,
    }
    infra_ok = result.infrastructure == InfrastructureOutcome.COMPLETED
    if (
        result.functional == FunctionalVerdict.PASS
        and infra_ok
        and clean_ok
        and not result.tainted
    ):
        return 0
    if (
        result.functional == FunctionalVerdict.FAIL
        and infra_ok
        and clean_ok
        and not result.tainted
    ):
        return 2
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="atest",
        description="ATestFramework host-only simulated runner (provisional)",
    )
    parser.add_argument("test", type=Path, help="Path to a JSON test definition")
    parser.add_argument(
        "--state-dir",
        type=Path,
        default=None,
        help="Host state/evidence directory "
             "(default: .atestframework/host-state under cwd)",
    )
    parser.add_argument(
        "--target-id",
        default="sim-target",
        help="Logical target identifier",
    )
    args = parser.parse_args(argv)

    state_dir = args.state_dir or default_state_dir()
    state_dir.mkdir(parents=True, exist_ok=True)

    store = DispositionStore(state_dir)
    adapter = SimulatedAdapter()
    runner = LifecycleRunner(store, adapter, target_id=args.target_id)
    defn, raw = load_test_file_with_raw(args.test)
    validate_test_definition(defn, raw=raw)
    result = runner.run(defn, raw=raw)

    evidence_dir = state_dir / "runs" / result.run_id
    print(f"run_id={result.run_id}", file=sys.stderr)
    print(f"evidence_dir={evidence_dir}", file=sys.stderr)
    print(json.dumps(result.to_dict(), indent=2))
    # Never delete evidence automatically.
    return exit_code_for(result)


if __name__ == "__main__":
    sys.exit(main())
