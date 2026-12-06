from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from atestframework import __version__
from atestframework.adapt.factory import create_adapter, list_adapters
from atestframework.disposition.store import DispositionStore
from atestframework.extensions.registry import (
    ExtensionError,
    clear_extensions,
    import_extension_modules,
)
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.model.load import load_test_file
from atestframework.orchestrate.queue import SequentialQueue
from atestframework.results.success import (
    assertion_fail_with_clean_infra,
    dimensions_fully_successful,
)
from atestframework.results.types import (
    CleanupDisposition,
    FunctionalVerdict,
    InfrastructureOutcome,
)
from atestframework.target_config import (
    TargetConfig,
    TargetConfigError,
    load_target_config,
)
from atestframework.validate.validate import ValidationError


class CliInputError(Exception):
    """A test, manifest, target configuration or extension the user supplied is unusable."""


class _ArgumentParser(argparse.ArgumentParser):
    # Exit 2 is reserved for assertion failures, so usage errors exit 1.
    def error(self, message: str):
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: error: {message}\n")


def _load_test(path: Path):
    try:
        return load_test_file(path)
    except FileNotFoundError as exc:
        raise CliInputError(f"test definition not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise CliInputError(f"{path}: invalid JSON: {exc}") from exc
    except ValidationError as exc:
        raise CliInputError(f"{path}: invalid test definition: {exc}") from exc


def _load_target_config(path: Path | None) -> TargetConfig:
    try:
        return load_target_config(path)
    except FileNotFoundError as exc:
        raise CliInputError(f"target configuration not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise CliInputError(f"{path}: invalid JSON: {exc}") from exc
    except TargetConfigError as exc:
        raise CliInputError(f"{path}: {exc}") from exc


def default_state_dir() -> Path:
    """Persistent local evidence/state under the ignored .atestframework workspace."""
    root = Path.cwd() / ".atestframework" / "host-state"
    root.mkdir(parents=True, exist_ok=True)
    return root


def exit_code_for(result) -> int:
    """Provisional CLI exit convention — does not collapse result dimensions.

    0 = entirely successful execution (all dimensions)
    2 = functional assertion FAIL with otherwise successful infra/cleanup
    1 = infrastructure failure, taint, cleanup failure, uncertainty, or blocked
    """
    if dimensions_fully_successful(result):
        return 0
    if assertion_fail_with_clean_infra(result):
        return 2
    return 1


def exit_code_for_suite(results: list) -> int:
    codes = [exit_code_for(r) for r in results]
    if any(c == 1 for c in codes):
        return 1
    if any(c == 2 for c in codes):
        return 2
    return 0


def suite_accounting(
    results: list, mismatches: list[str], *, not_executed: int = 0,
) -> dict:
    """Complete suite accounting; label and exit_code always agree.

    Tests the queue never ran (for example because the target was held) make
    the suite an infrastructure failure; they can never contribute to a pass.
    """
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
    if not_executed or not results:
        label = "SUITE_INFRA_FAIL"
        exit_code = 1
    elif mismatches:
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
        "not_executed": not_executed,
        "label": label,
        "exit_code": exit_code,
    }


def _resolve_config(args) -> TargetConfig:
    cfg = _load_target_config(getattr(args, "target_config", None))
    adapter = getattr(args, "adapter", None) or cfg.adapter
    target_id = getattr(args, "target_id", None) or cfg.target_id
    state_dir = getattr(args, "state_dir", None)
    if state_dir is None and cfg.state_dir:
        state_dir = Path(cfg.state_dir)
    registry_dir = getattr(args, "registry_dir", None)
    if registry_dir is None and cfg.registry_dir:
        registry_dir = Path(cfg.registry_dir)
    extensions = list(cfg.extensions)
    cli_ext = getattr(args, "extension", None) or []
    extensions.extend(cli_ext)
    options = {
        k: v for k, v in cfg.adapter_options.items() if k != "_bound_registration"
    }
    return TargetConfig(
        adapter=adapter,
        target_id=target_id,
        machine_id=cfg.machine_id,
        registered_target=cfg.registered_target,
        registry_dir=str(registry_dir) if registry_dir else None,
        state_dir=str(state_dir) if state_dir else None,
        extensions=tuple(extensions),
        adapter_options=options,
    )


def _seal_for_registered_target(
    reg,
    registry_root: Path,
    *,
    target_id: str,
    adapter_name: str,
    defn,
):
    from atestframework.admit.disposable_registry import (
        DisposableTargetRegistry,
        TargetAdmissionError,
        verify_live_session_target_admission,
    )
    from atestframework.amiga_dos_oracle import ORACLE_COMMAND_ABSOLUTE
    from atestframework.lifecycle.application_lifecycle import (
        lifecycle_required,
        seal_lifecycle_objective_authorisation,
    )
    from atestframework.validate.validate import required_capabilities_for

    if not lifecycle_required(defn):
        return None
    try:
        receipt = verify_live_session_target_admission(
            DisposableTargetRegistry(registry_root),
            machine_id=reg.machine_id,
            adapter_name=adapter_name,
            allow_active_self_lock=True,
        )
    except TargetAdmissionError:
        return None

    grant = receipt.objective_grant
    needed_caps = required_capabilities_for(defn)
    if not needed_caps.issubset(set(grant.permitted_capabilities)):
        return None
    if any(
        o.op.lower() not in {p.lower() for p in grant.permitted_prepare_ops}
        for o in defn.prepare
    ):
        return None
    if any(
        o.op.lower() not in {c.lower() for c in grant.permitted_cleanup_ops}
        for o in defn.cleanup
    ):
        return None
    for op in defn.execute:
        if op.op.lower() == "observe_application_lifecycle":
            cmd = str(op.args.get("command") or ORACLE_COMMAND_ABSOLUTE)
            if cmd not in set(grant.allowed_commands):
                return None

    return seal_lifecycle_objective_authorisation(
        objective_id=grant.objective_id,
        target_id=target_id,
        session_id=receipt.session_id,
        test_id=defn.id,
        permitted_prepare=[{"op": o.op, "args": dict(o.args)} for o in defn.prepare],
        permitted_execute=[{"op": o.op, "args": dict(o.args)} for o in defn.execute],
        permitted_cleanup=[{"op": o.op, "args": dict(o.args)} for o in defn.cleanup],
        fictional=False,
        max_reclaim_tolerance_bytes=grant.max_reclaim_tolerance_bytes,
    )


def _prepare_runtime(cfg: TargetConfig):
    from atestframework.adapt.builtins import ensure_builtin_adapters
    from atestframework.adapt.registry import clear_adapter_registry
    from atestframework.admit.disposable_registry import (
        DisposableTargetRegistry,
        TargetAdmissionError,
        normalise_loopback_host,
        verify_no_state_dir_bypass,
    )

    clear_extensions()
    clear_adapter_registry()
    ensure_builtin_adapters(force=True)
    if cfg.extensions:
        import_extension_modules(cfg.extensions)

    auth_provider = None
    if cfg.registered_target:
        for forbidden_key in ("objective_authorised", "authorised_objective_id"):
            if forbidden_key in cfg.adapter_options:
                raise CliInputError(
                    f"consumer target configuration selecting registered_target "
                    f"{cfg.registered_target!r} must not set adapter_options.{forbidden_key}; "
                    "admission authority comes from the host registry and ManagedSession"
                )
        registry = DisposableTargetRegistry(
            Path(cfg.registry_dir) if cfg.registry_dir else None
        )
        try:
            reg = registry.load(cfg.registered_target)
            if cfg.adapter not in set(reg.permitted_adapters):
                raise TargetAdmissionError(
                    f"adapter {cfg.adapter!r} is not permitted for registered target "
                    f"{reg.machine_id!r} (permitted: {list(reg.permitted_adapters)})"
                )
            if cfg.machine_id and cfg.machine_id != reg.machine_id:
                raise TargetAdmissionError(
                    f"target config machine_id {cfg.machine_id!r} conflicts with "
                    f"registered_target {reg.machine_id!r}"
                )
            if "host" in cfg.adapter_options and cfg.adapter_options["host"] is not None:
                if normalise_loopback_host(
                    str(cfg.adapter_options["host"])
                ) != normalise_loopback_host(reg.endpoint_host):
                    raise TargetAdmissionError(
                        f"adapter_options.host {cfg.adapter_options['host']!r} conflicts "
                        f"with registered endpoint host {reg.endpoint_host!r}"
                    )
            if "port" in cfg.adapter_options and cfg.adapter_options["port"] is not None:
                if int(cfg.adapter_options["port"]) != int(reg.endpoint_port):
                    raise TargetAdmissionError(
                        f"adapter_options.port {cfg.adapter_options['port']!r} conflicts "
                        f"with registered endpoint port {reg.endpoint_port}"
                    )
            if (
                "machine_id" in cfg.adapter_options
                and cfg.adapter_options["machine_id"] is not None
                and str(cfg.adapter_options["machine_id"]).strip() != reg.machine_id
            ):
                raise TargetAdmissionError(
                    f"adapter_options.machine_id {cfg.adapter_options['machine_id']!r} "
                    f"conflicts with registered target {reg.machine_id!r}"
                )
            state_dir = verify_no_state_dir_bypass(reg, cfg.state_dir)
        except TargetAdmissionError as exc:
            raise CliInputError(str(exc)) from exc

        state_dir.mkdir(parents=True, exist_ok=True)
        store = DispositionStore(state_dir)
        effective_options = {
            **cfg.adapter_options,
            "_bound_registration": reg,
            "registry_dir": str(registry.root),
            "host": reg.endpoint_host,
            "port": reg.endpoint_port,
            "machine_id": reg.machine_id,
            "objective_authorised": True,
        }
        adapter = create_adapter(cfg.adapter, options=effective_options)
        target_id = cfg.target_id if cfg.target_id != "sim-target" else reg.machine_id
        machine_id = reg.machine_id
        auth_provider = lambda defn, _reg=reg, _root=registry.root, _tid=target_id, _ad=cfg.adapter: _seal_for_registered_target(  # noqa: E731
            _reg,
            _root,
            target_id=_tid,
            adapter_name=_ad,
            defn=defn,
        )
        return store, adapter, target_id, machine_id, state_dir, auth_provider

    # Guard against omitting registered_target to bypass an existing registration/sentinel hold.
    if cfg.adapter == "disposable_lifecycle":
        cand_machine = str(
            cfg.machine_id
            or cfg.adapter_options.get("machine_id")
            or cfg.adapter_options.get("expected_machine_id")
            or "disposable-amigaos-a4000"
        ).strip()
        registry = DisposableTargetRegistry(
            Path(cfg.registry_dir) if cfg.registry_dir else None
        )
        sentinel = registry.get_sentinel(cand_machine)
        if sentinel is not None and sentinel.authoritative_disposition_dir and cfg.state_dir:
            auth_p = Path(sentinel.authoritative_disposition_dir).resolve()
            req_p = Path(cfg.state_dir).resolve()
            if auth_p != req_p:
                # Only block when cand_machine actually matches the sentinel and port matches,
                # so unregistered-identity / wrong-port pre-contact tests still hit adapter check.
                cand_port = cfg.adapter_options.get("port", 16801)
                if str(cand_port) == str(sentinel.endpoint_port):
                    raise CliInputError(
                        f"disposition bypass refused for protected target {cand_machine!r}: "
                        f"requested state_dir {cfg.state_dir!r} does not match "
                        f"authoritative disposition directory {str(auth_p)!r}"
                    )
        for existing in registry.list_registrations():
            if existing.machine_id == cand_machine:
                try:
                    verify_no_state_dir_bypass(existing, cfg.state_dir)
                except TargetAdmissionError as exc:
                    raise CliInputError(str(exc)) from exc

    state_dir = Path(cfg.state_dir) if cfg.state_dir else default_state_dir()
    state_dir.mkdir(parents=True, exist_ok=True)
    store = DispositionStore(state_dir)
    adapter = create_adapter(cfg.adapter, options=cfg.adapter_options)
    target_id = cfg.target_id
    # Isolated observation adapters expose a binding id that must match.
    framework_id = getattr(adapter, "framework_target_id", None)
    if framework_id:
        target_id = str(framework_id)
    machine_id = cfg.machine_id or target_id
    return store, adapter, target_id, machine_id, state_dir, auth_provider


def cmd_run(args) -> int:
    cfg = _resolve_config(args)
    store, adapter, target_id, machine_id, state_dir, auth_provider = _prepare_runtime(cfg)
    runner = LifecycleRunner(
        store, adapter, target_id=target_id, machine_id=machine_id
    )
    defn = _load_test(args.test)
    life_auth = auth_provider(defn) if callable(auth_provider) else None
    result = runner.run(defn, lifecycle_authorisation=life_auth)
    evidence_dir = state_dir / "runs" / result.run_id
    print(f"run_id={result.run_id}", file=sys.stderr)
    print(f"adapter={cfg.adapter}", file=sys.stderr)
    print(f"target_id={target_id}", file=sys.stderr)
    print(f"machine_id={machine_id}", file=sys.stderr)
    print(f"evidence_dir={evidence_dir}", file=sys.stderr)
    print(json.dumps(result.to_dict(), indent=2))
    return exit_code_for(result)


_MANIFEST_STRING_FIELDS = ("id", "description", "adapter", "target_id")
_MANIFEST_FIELDS = frozenset({*_MANIFEST_STRING_FIELDS, "tests", "expected"})
_EXPECTED_FIELDS = frozenset({"functional"})


def load_suite_manifest(manifest_path: Path) -> dict:
    """Read and structurally validate a suite manifest before anything runs.

    Unknown fields are refused: a misspelt ``expected`` would otherwise drop
    every expectation silently and turn a contract mismatch into SUITE_PASS.
    """
    from atestframework.results.types import FunctionalVerdict

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise CliInputError(f"suite manifest not found: {manifest_path}") from exc
    except json.JSONDecodeError as exc:
        raise CliInputError(f"{manifest_path}: invalid JSON: {exc}") from exc

    def refuse(problem: str) -> CliInputError:
        return CliInputError(f"{manifest_path}: invalid suite manifest: {problem}")

    if not isinstance(manifest, dict):
        raise refuse("must be a JSON object")
    unknown = sorted(set(manifest) - _MANIFEST_FIELDS)
    if unknown:
        raise refuse(f"unknown fields {unknown}; allowed: {sorted(_MANIFEST_FIELDS)}")
    for name in _MANIFEST_STRING_FIELDS:
        if name in manifest and not isinstance(manifest[name], str):
            raise refuse(f"{name!r} must be a string")
    tests = manifest.get("tests")
    if not isinstance(tests, list):
        raise refuse("'tests' must be a list of test definition paths")
    if not tests:
        raise refuse("'tests' is empty; list at least one test definition path")
    for index, rel in enumerate(tests):
        if not isinstance(rel, str) or not rel.strip():
            raise refuse(f"tests[{index}] must be a non-empty path string")
    expected = manifest.get("expected", {})
    if not isinstance(expected, dict):
        raise refuse("'expected' must be an object mapping test ids to expectations")
    verdicts = sorted(v.value for v in FunctionalVerdict)
    for test_id, exp in expected.items():
        if not isinstance(exp, dict) or not exp:
            raise refuse(f"expected[{test_id!r}] must be a non-empty object such as "
                         '{"functional": "PASS"}')
        unknown = sorted(set(exp) - _EXPECTED_FIELDS)
        if unknown:
            raise refuse(f"expected[{test_id!r}] has unsupported fields {unknown}; "
                         f"supported: {sorted(_EXPECTED_FIELDS)}")
        if exp["functional"] not in verdicts:
            raise refuse(f"expected[{test_id!r}].functional must be one of {verdicts}, "
                         f"got {exp['functional']!r}")
    return manifest


def cmd_suite(args) -> int:
    manifest_path = Path(args.manifest)
    manifest = load_suite_manifest(manifest_path)
    cfg = _resolve_config(args)
    store, adapter, target_id, machine_id, state_dir, auth_provider = _prepare_runtime(cfg)
    base = manifest_path.parent
    tests = [_load_test(base / rel) for rel in manifest["tests"]]
    expected = manifest.get("expected", {})
    unknown_ids = sorted(set(expected) - {t.id for t in tests})
    if unknown_ids:
        raise CliInputError(
            f"{manifest_path}: invalid suite manifest: 'expected' refers to test ids "
            f"{unknown_ids} that are not in 'tests' (suite test ids: "
            f"{sorted({t.id for t in tests})})"
        )
    queue = SequentialQueue(
        store,
        adapter,
        target_id=target_id,
        machine_id=machine_id,
        lifecycle_authorisation_provider=auth_provider,
    )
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
    mismatches = []
    for r in results:
        want = (expected.get(r.test_id) or {}).get("functional")
        if want and r.functional.value != want:
            mismatches.append(
                f"{r.test_id}: expected functional={want} got={r.functional.value}"
            )
    not_executed = [e.test.id for e in queue.entries if e.status != "completed"]
    accounting = suite_accounting(
        results, mismatches, not_executed=len(not_executed)
    )
    summary["not_executed"] = not_executed
    if not_executed:
        summary["queue_reason"] = queue.suspend_reason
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


def cmd_list_capabilities(args) -> int:
    from atestframework.extensions.registry import (
        known_assertions,
        known_ops,
        mutating_ops,
        operation_capability,
    )
    from atestframework.model.types import (
        ALLOWED_ENVIRONMENTS,
        ALLOWED_WRITE_SCOPES,
        BLOCKED_PHYSICAL_OPS,
        KNOWN_CLEANUP_VERIFY,
        KNOWN_EVIDENCE,
    )

    clear_extensions()
    extensions = list(getattr(args, "extension", None) or [])
    if getattr(args, "target_config", None):
        extensions = [*_load_target_config(args.target_config).extensions, *extensions]
    if extensions:
        import_extension_modules(extensions)
    mutating = mutating_ops()
    print(json.dumps({
        "operations": [
            {
                "op": op,
                "capability": operation_capability(op),
                "mutating": op in mutating,
            }
            for op in sorted(known_ops())
        ],
        "assertions": sorted(known_assertions()),
        "evidence": sorted(KNOWN_EVIDENCE),
        "cleanup_verify": sorted(KNOWN_CLEANUP_VERIFY),
        "environments": sorted(ALLOWED_ENVIRONMENTS),
        "write_scopes": sorted(ALLOWED_WRITE_SCOPES),
        "refused_operations": sorted(BLOCKED_PHYSICAL_OPS),
        "adapters": list(list_adapters()),
    }, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)

    # Backward compatible: `atest path/to/test.json ...`
    if argv and not argv[0].startswith("-") and argv[0] not in {
        "run",
        "suite",
        "list-adapters",
        "list-capabilities",
        "help",
    }:
        if argv[0].endswith(".json"):
            argv = ["run", *argv]

    parser = _ArgumentParser(
        prog="atest",
        description="ATestFramework host runner (suite + adapter selection)",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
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
            "--registry-dir",
            type=Path,
            default=None,
            help="Host disposable target registry directory (ADR-0014)",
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

    p_caps = sub.add_parser(
        "list-capabilities",
        help="List operations, assertions and evidence kinds a test may use",
    )
    p_caps.add_argument(
        "--target-config",
        type=Path,
        default=None,
        help="Also load the extensions named in this target configuration",
    )
    p_caps.add_argument(
        "--extension",
        action="append",
        default=[],
        help="Python module to import before listing (repeatable)",
    )
    p_caps.set_defaults(func=cmd_list_capabilities)

    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (CliInputError, ExtensionError, TargetConfigError) as exc:
        print(f"atest: error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
