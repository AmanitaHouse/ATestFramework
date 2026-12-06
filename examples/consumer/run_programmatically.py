"""Run consumer tests through the public Python API instead of the atest CLI.

Useful when a project wants to drive tests from its own tooling or CI. Run it
from this directory:  python run_programmatically.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import consumer_extensions  # noqa: F401  (registers tag_echo / output_startswith)
from atestframework.adapt import create_adapter
from atestframework.disposition.store import DispositionStore
from atestframework.lifecycle import LifecycleRunner
from atestframework.model import load_test_file
from atestframework.results.success import dimensions_fully_successful

HERE = Path(__file__).resolve().parent
TESTS = ("echo_pass.json", "tag_echo.json")


def main() -> int:
    state_dir = HERE / ".atestframework" / "host-state" / "programmatic"
    state_dir.mkdir(parents=True, exist_ok=True)
    runner = LifecycleRunner(
        DispositionStore(state_dir),
        create_adapter("simulated"),
        target_id="consumer-programmatic",
    )
    failures = 0
    for name in TESTS:
        result = runner.run(load_test_file(HERE / "tests" / name))
        print(
            f"{result.test_id}: functional={result.functional.value} "
            f"infrastructure={result.infrastructure.value} "
            f"cleanup={result.cleanup.value} tainted={result.tainted} "
            f"evidence={state_dir / 'runs' / result.run_id}"
        )
        if not dimensions_fully_successful(result):
            failures += 1
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
