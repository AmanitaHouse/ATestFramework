from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from atestframework.adapt.factory import create_adapter, list_adapters
from atestframework.disposition.store import DispositionStore
from atestframework.extensions.registry import clear_extensions, import_extension_modules
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.model.load import load_test_file
from atestframework.orchestrate.queue import SequentialQueue
from atestframework.results.types import (
    CleanupDisposition,
    FunctionalVerdict,
    InfrastructureOutcome,
)
from atestframework.target_config import TargetConfig, load_target_config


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


def exit_code_for_suite(results: list) -> int:
    codes = [exit_code_for(r) for r in results]
    if any(c == 1 for c in codes):
        return 1
    if any(c == 2 for c in codes):
        return 2
    return 0


def suite_accounting(results: list, mismatches: list[str]) -> dict:
    """Complete suite accounting; label and exit_code always agree."""
    from atestframework.results.types import CleanupDisposition, FunctionalVerdict

    total = len(results)
    functional_pass = sum(
        1 for r in results if r.functional == FunctionalVerdict.PASS
    )
    functional_fail = sum(
        1 for r in results if r.functional == FunctionalVerdict.FAIL
    )
    functional_other = total - functional_pass - functional_fail
    infra_completed = sum(
        1
        for r in results
        if r.infrastructure == InfrastructureOutcome.COMPLETED
    )
    cleanup_clean = sum(
        1
        for r in results
        if r.cleanup
        in {
            CleanupDisposition.CLEAN,
            CleanupDisposition.CLEANUP_NOT_REQUIRED,
        }
    )
    tainted = sum(1 for r in results if r.tainted)
    if mismatches:
        label = "SUITE_CONTRACT_MISMATCH"
        exit_code = 1
    else:
        exit_code = exit_code_for_suite(results)
        if exit_code == 0:
            label = "SUITE_PASS"
        elif exit_code == 2:
            label = "SUITE_ASSERTION_FAIL"
        else:
            label = "SUITE_INFRA_FAIL"
    return {
        "total": total,
        "functional_pass": functional_pass,
        "functional_fail": functional_fail,
        "functional_other": functional_other,
        "infrastructure_completed": infra_completed,
        "cleanup_clean": cleanup_clean,
        "tainted": tainted,
        "contract_mismatches": len(mismatches),
        "label": label,
        "exit_code": exit_code,
    }


def _resolve_config(args) -> TargetConfig:
    cfg = load_target_config(getattr(args, "target_config", None))
    adapter = getattr(args, "adapter", None) or cfg.adapter
    target_id = getattr(args, "target_id", None) or cfg.target_id
    state_dir = getattr(args, "state_dir", None)
    if state_dir is None and cfg.state_dir:
        state_dir = Path(cfg.state_dir)
    extensions = list(cfg.extensions)
    cli_ext = getattr(args, "extension", None) or []
    extensions.extend(cli_ext)
    options = dict(cfg.adapter_options)
    return TargetConfig(
        adapter=adapter,
        target_id=target_id,
        state_dir=str(state_dir) if state_dir else None,
        extensions=tuple(extensions),
        adapter_options=options,
    )


def _prepare_runtime(cfg: TargetConfig):
    from atestframework.adapt.builtins import ensure_builtin_adapters
    from atestframework.adapt.registry import clear_adapter_registry

    clear_extensions()
    clear_adapter_registry()
    ensure_builtin_adapters(force=True)
    if cfg.extensions:
        import_extension_modules(cfg.extensions)
    state_dir = Path(cfg.state_dir) if cfg.state_dir else default_state_dir()
    state_dir.mkdir(parents=True, exist_ok=True)
    store = DispositionStore(state_dir)
    adapter = create_adapter(cfg.adapter, options=cfg.adapter_options)
    target_id = cfg.target_id
    # Isolated observation adapters expose a binding id that must match.
    framework_id = getattr(adapter, "framework_target_id", None)
    if framework_id:
        target_id = str(framework_id)
    return store, adapter, target_id, state_dir


def cmd_run(args) -> int:
    cfg = _resolve_config(args)
    store, adapter, target_id, state_dir = _prepare_runtime(cfg)
    runner = LifecycleRunner(store, adapter, target_id=target_id)
    defn = load_test_file(args.test)
    result = runner.run(defn)
    evidence_dir = state_dir / "runs" / result.run_id
    print(f"run_id={result.run_id}", file=sys.stderr)
    print(f"adapter={cfg.adapter}", file=sys.stderr)
    print(f"target_id={target_id}", file=sys.stderr)
    print(f"evidence_dir={evidence_dir}", file=sys.stderr)
    print(json.dumps(result.to_dict(), indent=2))
    return exit_code_for(result)


def cmd_suite(args) -> int:
    cfg = _resolve_config(args)
    store, adapter, target_id, state_dir = _prepare_runtime(cfg)
    manifest_path = Path(args.manifest)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or "tests" not in manifest:
        print("suite manifest must contain a tests list", file=sys.stderr)
        return 1
    base = manifest_path.parent
    tests = []
    for rel in manifest["tests"]:
        tests.append(load_test_file(base / rel))
    queue = SequentialQueue(store, adapter, target_id=target_id)
    queue.enqueue(*tests)
    results = queue.run()
    summary = {
        "suite_id": manifest.get("id"),
        "adapter": cfg.adapter,
        "target_id": target_id,
        "queue_state": queue.state.value,
        "results": [
            {
                "test_id": r.test_id,
                "functional": r.functional.value,
                "infrastructure": r.infrastructure.value,
                "cleanup": r.cleanup.value,
                "tainted": r.tainted,
                "run_id": r.run_id,
            }
            for r in results
        ],
        "state_dir": str(state_dir),
    }
    expected = manifest.get("expected") or {}
    mismatches = []
    for r in results:
        exp = expected.get(r.test_id) or {}
        want = exp.get("functional")
        if want and r.functional.value != want:
            mismatches.append(
                f"{r.test_id}: expected functional={want} got={r.functional.value}"
            )
    accounting = suite_accounting(results, mismatches)
    summary["mismatches"] = mismatches
    summary["accounting"] = accounting
    summary["label"] = accounting["label"]
    summary["exit_code"] = accounting["exit_code"]
    print(json.dumps(summary, indent=2))
    print(accounting["label"], file=sys.stderr)
    return int(accounting["exit_code"])


def cmd_list_adapters(_args) -> int:
    print(json.dumps({"adapters": list(list_adapters())}, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)

    # Backward compatible: `atest path/to/test.json ...`
    if argv and not argv[0].startswith("-") and argv[0] not in {
        "run",
        "suite",
        "list-adapters",
        "help",
    }:
        if argv[0].endswith(".json"):
            argv = ["run", *argv]

    parser = argparse.ArgumentParser(
        prog="atest",
        description="ATestFramework host runner (suite + adapter selection)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(p: argparse.ArgumentParser) -> None:
        p.add_argument(
            "--adapter",
            default=None,
            help="Target adapter name (overrides target-config; see list-adapters)",
        )
        p.add_argument(
            "--target-config",
            type=Path,
            default=None,
            help="JSON target configuration (separate from test definitions)",
        )
        p.add_argument(
            "--target-id",
            default=None,
            help="Logical target identifier (overrides target-config)",
        )
        p.add_argument(
            "--state-dir",
            type=Path,
            default=None,
            help="Host state/evidence directory "
            "(default: .atestframework/host-state under cwd)",
        )
        p.add_argument(
            "--extension",
            action="append",
            default=[],
            help="Python module to import for register_operation/register_assertion "
            "(repeatable)",
        )

    p_run = sub.add_parser("run", help="Run a single JSON test definition")
    p_run.add_argument("test", type=Path, help="Path to a JSON test definition")
    add_common(p_run)
    p_run.set_defaults(func=cmd_run)

    p_suite = sub.add_parser("suite", help="Run a suite manifest sequentially")
    p_suite.add_argument("manifest", type=Path, help="Path to suite.manifest.json")
    add_common(p_suite)
    p_suite.set_defaults(func=cmd_suite)

    p_list = sub.add_parser("list-adapters", help="List available adapters")
    p_list.set_defaults(func=cmd_list_adapters)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
