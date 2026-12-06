"""Installed CLI entry point for registered disposable emulator sessions.

Usable directly from a non-editable wheel installation without a framework
source checkout::

    python -m atestframework.session.cli run \\
        --registry-dir <registry> \\
        --target <machine_id> \\
        --objective <objective_id> \\
        -- <command...>
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from atestframework.admit.disposable_registry import (
    ACTIVE_OBJECTIVE_ENV,
    TARGET_REGISTRY_ENV,
    DisposableTargetRegistry,
    TargetAdmissionError,
    inspect_registered_disposition,
    verify_prelaunch_target_admission,
)
from atestframework.session.managed import (
    SESSION_RECORD_ENV,
    BoundProcess,
    ManagedSession,
    SessionError,
    SessionTeardownError,
    load_session_records,
    reap_orphaned_sessions,
)
from atestframework.session.winuae import (
    registered_disposable_winuae_spec,
    verify_winuae_live_process,
)


def _emit(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, indent=2, default=str), flush=True)


def _default_session_record_dir(registry_root: Path) -> Path:
    return registry_root.parent / "sessions"


def _authoritative_registry(args: argparse.Namespace) -> DisposableTargetRegistry | None:
    """Return the host's authoritative registry, or emit a refusal and return None."""
    try:
        return DisposableTargetRegistry(args.registry_dir)
    except TargetAdmissionError as exc:
        _emit(
            {
                "status": "refused",
                "target": getattr(args, "target", None),
                "reason": str(exc),
            }
        )
        return None


def _cmd_inspect(args: argparse.Namespace) -> int:
    registry = _authoritative_registry(args)
    if registry is None:
        return 1
    if args.target:
        try:
            reg = registry.load(args.target)
        except TargetAdmissionError as exc:
            _emit({"status": "refused", "target": args.target, "reason": str(exc)})
            return 1
        ok, reason, disp = inspect_registered_disposition(reg, registry_root=registry.root)
        _emit(
            {
                "status": "ok",
                "machine_id": reg.machine_id,
                "endpoint": {"host": reg.endpoint_host, "port": reg.endpoint_port},
                "disposition": disp.value,
                "admissible": ok,
                "disposition_detail": reason,
                "registration": reg.to_dict(),
            }
        )
        return 0 if ok else 1

    rows = []
    for reg in registry.list_registrations():
        ok, reason, disp = inspect_registered_disposition(reg, registry_root=registry.root)
        rows.append(
            {
                "machine_id": reg.machine_id,
                "endpoint": f"{reg.endpoint_host}:{reg.endpoint_port}",
                "disposition": disp.value,
                "admissible": ok,
                "detail": reason,
            }
        )
    _emit({"registry_dir": str(registry.root), "targets": rows})
    return 0


def _cmd_verify_prelaunch(args: argparse.Namespace) -> int:
    registry = _authoritative_registry(args)
    if registry is None:
        return 1
    try:
        receipt = verify_prelaunch_target_admission(
            registry,
            machine_id=args.target,
            objective_id=args.objective,
            requested_state_dir=args.state_dir,
        )
    except TargetAdmissionError as exc:
        _emit({"status": "refused", "target": args.target, "reason": str(exc)})
        return 1
    _emit(
        {
            "status": "admissible",
            "machine_id": receipt.registration.machine_id,
            "objective_id": receipt.objective_grant.objective_id,
            "endpoint": {
                "host": receipt.registration.endpoint_host,
                "port": receipt.registration.endpoint_port,
            },
            "authoritative_disposition_dir": str(receipt.authoritative_disposition_dir),
            "writable_paths": list(receipt.config_verification.writable_paths),
        }
    )
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    command = list(args.command)
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        _emit({"status": "refused", "reason": "no workload command given after --"})
        return 2

    registry = _authoritative_registry(args)
    if registry is None:
        return 2
    record_dir = Path(
        args.record_dir
        if args.record_dir is not None
        else _default_session_record_dir(registry.root)
    )
    try:
        spec, receipt = registered_disposable_winuae_spec(
            registry,
            machine_id=args.target,
            objective_id=args.objective,
            record_dir=record_dir,
            requested_state_dir=args.state_dir,
            ready_timeout=args.ready_timeout,
            max_duration=args.max_duration,
        )
    except SessionError as exc:
        _emit({"status": "refused_before_launch", "target": args.target, "reason": str(exc)})
        return 2

    reg = receipt.registration
    session = ManagedSession(spec)
    summary: dict[str, Any] = {
        "machine_id": reg.machine_id,
        "objective_id": receipt.objective_grant.objective_id,
        "session_id": session.session_id,
        "endpoint": {"host": reg.endpoint_host, "port": reg.endpoint_port},
        "command": command,
    }
    child: BoundProcess | None = None
    rc: int | None = None
    try:
        with session:
            summary["session_record"] = str(session.record_path)
            summary["reaped_orphans"] = session.reaped
            assert session.identity is not None
            proc_ok, proc_detail = verify_winuae_live_process(
                pid=session.identity.pid,
                expected_exe=Path(reg.emulator_exe),
                expected_config=Path(reg.config_path),
            )
            summary["process_verification"] = {
                "ok": proc_ok,
                "pid": session.identity.pid,
                "creation_token": session.identity.creation_token,
                "detail": proc_detail,
            }
            if not proc_ok:
                session.mark_outcome("process_verification_failed")
                rc = 2
            else:
                env = dict(os.environ)
                env[SESSION_RECORD_ENV] = str(session.record_path)
                env[TARGET_REGISTRY_ENV] = str(registry.root)
                env[ACTIVE_OBJECTIVE_ENV] = receipt.objective_grant.objective_id
                try:
                    child = BoundProcess(command, env=env)
                    rc = child.wait()
                finally:
                    if child is not None:
                        child.stop()
                if rc != 0:
                    session.mark_outcome(f"command_rc_{rc}")
    except SessionTeardownError as exc:
        summary["status"] = "TEARDOWN_NOT_VERIFIED"
        summary["teardown"] = exc.report.to_dict()
        _emit(summary)
        return 3
    except SessionError as exc:
        summary["status"] = "SESSION_FAILED"
        summary["reason"] = str(exc)
        teardown = session.teardown_report
        if teardown is not None:
            summary["teardown"] = teardown.to_dict()
            if not teardown.verified:
                _emit(summary)
                return 3
        _emit(summary)
        return 2
    except BaseException as exc:  # noqa: BLE001
        summary["status"] = "CANCELLED"
        summary["reason"] = f"{type(exc).__name__}: {exc}"
        teardown = session.teardown_report or session.teardown(
            f"cancelled:{type(exc).__name__}"
        )
        summary["teardown"] = teardown.to_dict()
        _emit(summary)
        return 130 if teardown.verified else 3

    assert session.teardown_report is not None
    summary["teardown"] = session.teardown_report.to_dict()
    summary["command_rc"] = rc
    summary["status"] = "COMPLETED_TEARDOWN_VERIFIED"
    if args.summary_out is not None:
        out_p = Path(args.summary_out)
        if out_p.exists():
            summary["summary_write_error"] = f"refusing to overwrite {out_p}"
            _emit(summary)
            return 2
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    _emit(summary)
    return int(rc or 0)


def _cmd_reap(args: argparse.Namespace) -> int:
    registry = _authoritative_registry(args)
    if registry is None:
        return 2
    record_dir = Path(
        args.record_dir
        if args.record_dir is not None
        else _default_session_record_dir(registry.root)
    )
    reaped = reap_orphaned_sessions(record_dir)
    bad = [
        r
        for r in reaped
        if r.get("teardown") and not r["teardown"].get("verified")
    ]
    _emit(
        {
            "status": "reap_failed" if bad else "ok",
            "reaped": reaped,
            "session_records_count": len(load_session_records(record_dir)),
        }
    )
    return 3 if bad else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="atest-session",
        description="Registered disposable emulator session manager (ADR-0014)",
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_inspect = sub.add_parser("inspect", help="Inspect registered disposable targets")
    p_inspect.add_argument("--registry-dir", type=Path, default=None)
    p_inspect.add_argument("--target", default=None)
    p_inspect.set_defaults(func=_cmd_inspect)

    p_pre = sub.add_parser("verify-prelaunch", help="Run pre-launch admission checks without starting an emulator")
    p_pre.add_argument("--registry-dir", type=Path, default=None)
    p_pre.add_argument("--target", required=True)
    p_pre.add_argument("--objective", required=True)
    p_pre.add_argument("--state-dir", type=Path, default=None)
    p_pre.set_defaults(func=_cmd_verify_prelaunch)

    p_run = sub.add_parser("run", help="Launch registered target in ManagedSession, run workload, and verify teardown")
    p_run.add_argument("--registry-dir", type=Path, default=None)
    p_run.add_argument("--target", required=True, help="Registered machine_id")
    p_run.add_argument("--objective", required=True, help="Authorised objective_id")
    p_run.add_argument("--state-dir", type=Path, default=None)
    p_run.add_argument("--record-dir", type=Path, default=None)
    p_run.add_argument("--ready-timeout", type=float, default=180.0)
    p_run.add_argument("--max-duration", type=float, default=900.0)
    p_run.add_argument("--summary-out", type=Path, default=None)
    p_run.add_argument("command", nargs=argparse.REMAINDER)
    p_run.set_defaults(func=_cmd_run)

    p_reap = sub.add_parser("reap", help="Reap orphaned sessions")
    p_reap.add_argument("--registry-dir", type=Path, default=None)
    p_reap.add_argument("--record-dir", type=Path, default=None)
    p_reap.set_defaults(func=_cmd_reap)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
