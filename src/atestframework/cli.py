from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from atestframework.adapt.simulated import SimulatedAdapter
from atestframework.disposition.store import DispositionStore
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.model.load import load_test_file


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
        help="Host state/evidence directory (default: temporary)",
    )
    parser.add_argument(
        "--target-id",
        default="sim-target",
        help="Logical target identifier",
    )
    args = parser.parse_args(argv)

    own_tmp = None
    state_dir = args.state_dir
    if state_dir is None:
        own_tmp = tempfile.TemporaryDirectory(prefix="atest-")
        state_dir = Path(own_tmp.name)

    try:
        store = DispositionStore(state_dir)
        adapter = SimulatedAdapter()
        runner = LifecycleRunner(store, adapter, target_id=args.target_id)
        defn = load_test_file(args.test)
        result = runner.run(defn)
        print(json.dumps(result.to_dict(), indent=2))
        if result.functional.value == "PASS" and result.infrastructure.value == "COMPLETED":
            return 0
        return 1
    finally:
        if own_tmp is not None:
            own_tmp.cleanup()


if __name__ == "__main__":
    sys.exit(main())
