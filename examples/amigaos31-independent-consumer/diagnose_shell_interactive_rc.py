#!/usr/bin/env python3
"""One bounded interactive native Shell return-code diagnostic.

Objective ``NATIVE_SHELL_INTERACTIVE_RETURN_CODE_DIAGNOSTIC``. The only
machine that can receive this execution authority is
``amigaos31-a4000-shell-rc-interactive-1``. The workflow types one
``C:Execute`` of an owned ``Quit 7`` script and one following
``Echo >RAM:atest-shell-rc/case7.rc $RC``. It does not admit general script
execution, and it cannot launch the exhausted three-case objective.

1. Verify the non-editable development wheel.
2. Run the diagnostic specification outside a ManagedSession and require
   refusal for the session-admission reason. A recorded function name is
   not that check.
3. Require zero WinUAE processes and unchanged protected records.
4. Launch one managed session and run the two-command specification once.
5. Record teardown. Do not launch a replacement target.

The route's operation deadline remains 60 seconds. The session budget is
the existing disposable-session limit used by the reclamation consumer,
which has to cover emulator boot and teardown.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any, Callable

HERE = Path(__file__).resolve().parent
SPECS_DIR = HERE / "specs"
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from diagnose_reclamation import (  # noqa: E402
    _json_or_empty,
    probe_reached_session_gate,
    protected_digests,
)
from workflow import (  # noqa: E402
    _read_record,
    _run_atest,
    _sha256_file,
    _utc_now,
    consumer_env,
    outside_session_probe_env,
    verify_non_editable_dev_wheel_install,
)

from atestframework.adapt.amigent.shell_rc_diagnostic import (  # noqa: E402
    INTERACTIVE_OBJECTIVE_ID as OBJECTIVE_ID,
    INTERACTIVE_TARGET_ID as PROPOSED_TARGET_ID,
    SHELL_RC_DIAGNOSTIC_LIVE_CHANNEL_ENABLED,
)

DIAGNOSTIC_SPEC = SPECS_DIR / "shell_interactive_rc.json"
SCHEMA = "atestframework.native_shell_interactive_return_code_diagnostic.v1"
MAX_SESSION_SECONDS = 900


def live_execution_permitted() -> bool:
    """True only when this objective's channel switch is on."""
    return SHELL_RC_DIAGNOSTIC_LIVE_CHANNEL_ENABLED is True


def prepare_execution(*, wheel: Path | None) -> dict[str, Any]:
    """Wheel check used before any probe. It does not launch an emulator."""
    if wheel is None:
        preflight: list[str] = ["installed-package wheel was not supplied"]
        preflight_info: dict[str, Any] = {}
    else:
        preflight_info, preflight = verify_non_editable_dev_wheel_install(wheel)
    return {
        "objective_id": OBJECTIVE_ID,
        "proposed_target_id": PROPOSED_TARGET_ID,
        "live_channel_enabled": live_execution_permitted(),
        "launch_permitted": False,
        "preflight": preflight_info,
        "preflight_problems": preflight,
    }


def evaluate_launch_gate(
    *,
    wheel: Path | None,
    target: str,
    objective: str,
    probe: Callable[[], dict[str, Any]] | None,
    launch: Callable[[], Any] | None,
    winuae_count: int,
    protected_unchanged: bool = True,
    verify: Callable[[Path], tuple[dict[str, Any], list[str]]] | None = None,
) -> dict[str, Any]:
    """Decide whether the one authorised session may start.

    ``probe`` is called. A missing probe, a probe that does not refuse, a
    WinUAE process, or a changed protected record stops the launch.
    """
    report: dict[str, Any] = {
        "objective_id": objective,
        "target": target,
        "live_channel_enabled": live_execution_permitted(),
        "launch_permitted": False,
        "launched": False,
        "probe_executed": False,
        "blocker": None,
    }
    if objective != OBJECTIVE_ID or target != PROPOSED_TARGET_ID:
        report["blocker"] = (
            "execution authority is only "
            f"{OBJECTIVE_ID} on {PROPOSED_TARGET_ID}"
        )
        return report
    if not live_execution_permitted():
        report["blocker"] = "native Shell return-code diagnostic live channel is not authorised"
        return report
    if wheel is None:
        report["blocker"] = "installed-package wheel was not supplied"
        return report
    checker = verify or verify_non_editable_dev_wheel_install
    info, problems = checker(wheel)
    report["preflight"] = info
    report["preflight_problems"] = problems
    if problems:
        report["blocker"] = "installed-package preflight failed"
        return report
    if probe is None:
        report["blocker"] = "outside-session probe was not executed"
        return report
    probe_result = probe()
    report["probe_executed"] = True
    report["outside_session_probe"] = probe_result
    if not probe_result.get("refused_at_session_gate_before_contact"):
        report["blocker"] = (
            "outside-session probe did not refuse for the session-admission reason"
        )
        return report
    if winuae_count != 0:
        report["blocker"] = "WinUAE processes are present"
        return report
    if not protected_unchanged:
        report["blocker"] = "protected historical records changed"
        return report
    report["launch_permitted"] = True
    if launch is None:
        report["blocker"] = "launch callable was not provided"
        report["launch_permitted"] = False
        return report
    launch()
    report["launched"] = True
    return report


def _winuae_count() -> int:
    repo = HERE.parents[1]
    if str(repo) not in sys.path:
        sys.path.insert(0, str(repo))
    from tools.disposable_winuae_session import enumerate_winuae_processes

    return len(enumerate_winuae_processes())


def _cmd_inner(args: argparse.Namespace) -> int:
    from atestframework.admit.disposable_registry import (
        DisposableTargetRegistry,
        inspect_registered_disposition,
    )

    if args.target != PROPOSED_TARGET_ID:
        raise SystemExit(f"refusing inner run for {args.target}")
    env = consumer_env()
    inv_dir = Path(args.invocation_dir)
    target_cfg_path = inv_dir / "consumer-target.json"
    target_cfg = {
        "adapter": "disposable_lifecycle",
        "target_id": "consumer-native-shell-interactive-rc",
        "registered_target": args.target,
        "adapter_options": {"amigent_src": str(Path(args.amigent).resolve())},
    }
    target_cfg_path.write_text(json.dumps(target_cfg, indent=2) + "\n", encoding="utf-8")
    registry = DisposableTargetRegistry()
    reg = registry.load(args.target)
    disp_dir = Path(reg.authoritative_disposition_dir)
    ok_before, reason_before, disp_before = inspect_registered_disposition(
        reg, registry_root=registry.root, allow_active_self_lock=True
    )
    started = _utc_now()
    proc = _run_atest(
        ["run", str(DIAGNOSTIC_SPEC), "--target-config", str(target_cfg_path)],
        env=env,
    )
    finished = _utc_now()
    result = _json_or_empty(proc.stdout)
    run_id = str(result.get("run_id") or "")
    ok_after, reason_after, disp_after = inspect_registered_disposition(
        reg, registry_root=registry.root, allow_active_self_lock=True
    )
    artefacts = []
    root = disp_dir / "artefacts" / run_id if run_id else None
    if root is not None and root.is_dir():
        for body in sorted(root.glob("*.bin")):
            entry: dict[str, Any] = {
                "artefact_id": body.stem,
                "sha256": _sha256_file(body),
            }
            try:
                entry["payload"] = json.loads(body.read_bytes())
            except (OSError, ValueError):
                entry["payload"] = None
            artefacts.append(entry)
    report = {
        "consumer_target_config": target_cfg,
        "run_started_at": started,
        "run_finished_at": finished,
        "run_exit_code": proc.returncode,
        "run_stderr": proc.stderr.strip(),
        "run_result": result,
        "disposition_before": disp_before.value,
        "disposition_before_admissible": ok_before,
        "disposition_before_reason": reason_before,
        "disposition_after": disp_after.value,
        "disposition_after_admissible": ok_after,
        "disposition_after_reason": reason_after,
        "disposition_record_after": _read_record(disp_dir, reg.machine_id),
        "shell_rc_artefacts": artefacts,
    }
    (inv_dir / "inner-session-report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    return 0


def _cmd_outer(args: argparse.Namespace) -> int:
    summary_path = Path(args.summary)
    if summary_path.exists():
        raise SystemExit(f"refusing to overwrite existing summary {summary_path}")
    if args.target != PROPOSED_TARGET_ID or args.objective != OBJECTIVE_ID:
        raise SystemExit(
            "execution authority is only "
            f"{OBJECTIVE_ID} on {PROPOSED_TARGET_ID}"
        )
    env = consumer_env()
    wheel = Path(args.wheel).resolve()

    from atestframework.admit.disposable_registry import DisposableTargetRegistry
    from atestframework.session import _platform as session_plat

    registry = DisposableTargetRegistry()
    reg = registry.load(args.target)
    inv_root = summary_path.resolve().parent / "invocations" / uuid.uuid4().hex
    inv_root.mkdir(parents=True, exist_ok=False)
    protected_before = protected_digests(registry, list(args.protected))

    def probe() -> dict[str, Any]:
        probe_cfg = inv_root / "probe-target.json"
        probe_cfg.write_text(
            json.dumps(
                {
                    "adapter": "disposable_lifecycle",
                    "registered_target": args.target,
                    "adapter_options": {"amigent_src": str(Path(args.amigent).resolve())},
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        probe_env = outside_session_probe_env(env, args.objective)
        return probe_reached_session_gate(
            _run_atest(
                ["run", str(DIAGNOSTIC_SPEC), "--target-config", str(probe_cfg)],
                env=probe_env,
            )
        )

    prelaunch = subprocess.run(
        [
            sys.executable,
            "-m",
            "atestframework.session.cli",
            "verify-prelaunch",
            "--target",
            args.target,
            "--objective",
            args.objective,
        ],
        env=env,
        text=True,
        capture_output=True,
    )
    launched = {"done": False}

    def launch() -> None:
        launched["done"] = True

    gate = evaluate_launch_gate(
        wheel=wheel,
        target=args.target,
        objective=args.objective,
        probe=probe,
        launch=launch,
        winuae_count=_winuae_count(),
        protected_unchanged=True,
    )
    pre_listeners = session_plat.listener_view(reg.endpoint_port)
    summary: dict[str, Any] = {
        "schema": SCHEMA,
        "diagnostic_only": True,
        "acceptance_result": False,
        "application_qualification": False,
        "recorded_at": _utc_now(),
        "expected_git_commit": args.expected_commit,
        "objective_id": args.objective,
        "registered_target": {
            "machine_id": reg.machine_id,
            "endpoint": f"{reg.endpoint_host}:{reg.endpoint_port}",
            "emulator_exe": reg.emulator_exe,
            "emulator_sha256": reg.emulator_sha256,
            "config_path": reg.config_path,
            "config_sha256": reg.config_sha256,
            "authoritative_disposition_dir": reg.authoritative_disposition_dir,
            "provenance": reg.provenance.to_dict(),
        },
        "launch_gate": gate,
        "prelaunch": {
            "verify_prelaunch_exit_code": prelaunch.returncode,
            "verify_prelaunch_stdout": prelaunch.stdout.strip(),
            "verify_prelaunch_stderr": prelaunch.stderr.strip(),
            "endpoint_listeners_before": pre_listeners.listener_count,
        },
        "protected_records_before": protected_before,
    }
    protected_after_probe = protected_digests(registry, list(args.protected))
    launch_ok = (
        gate["launch_permitted"]
        and gate["probe_executed"]
        and gate["outside_session_probe"].get("refused_at_session_gate_before_contact")
        and protected_after_probe == protected_before
        and prelaunch.returncode == 0
        and pre_listeners.complete
        and pre_listeners.listener_count == 0
    )
    if not launch_ok:
        summary["launched"] = False
        summary["stop_reason"] = gate["blocker"] or "pre-launch validation failed"
    else:
        envelope_path = inv_root / "session-envelope.json"
        session_proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "atestframework.session.cli",
                "run",
                "--target",
                args.target,
                "--objective",
                args.objective,
                "--max-duration",
                str(MAX_SESSION_SECONDS),
                "--summary-out",
                str(envelope_path),
                "--",
                sys.executable,
                str(Path(__file__).resolve()),
                "_inner",
                "--target",
                args.target,
                "--amigent",
                str(Path(args.amigent).resolve()),
                "--invocation-dir",
                str(inv_root),
            ],
            env=env,
            text=True,
            capture_output=True,
        )
        if envelope_path.is_file():
            envelope = json.loads(envelope_path.read_text(encoding="utf-8"))
        else:
            envelope = _json_or_empty(session_proc.stdout) or {
                "raw_stderr": session_proc.stderr[-2000:]
            }
        inner_path = inv_root / "inner-session-report.json"
        inner = (
            json.loads(inner_path.read_text(encoding="utf-8"))
            if inner_path.is_file()
            else {}
        )
        post = session_plat.listener_view(reg.endpoint_port)
        endpoint_free = (
            post.complete
            and post.listener_count == 0
            and not session_plat.endpoint_accepting(reg.endpoint_host, reg.endpoint_port)
        )
        teardown = envelope.get("teardown") or {}
        summary["launched"] = True
        summary["managed_session"] = {
            "cli_exit_code": session_proc.returncode,
            "status": envelope.get("status"),
            "session_id": envelope.get("session_id"),
            "process_verification": envelope.get("process_verification"),
            "teardown": teardown,
            "post_check_endpoint_free": endpoint_free,
            "teardown_verified": bool(teardown.get("verified")) and endpoint_free,
            "winuae_after": _winuae_count(),
        }
        summary["diagnostic_run"] = inner
        disposition = (inner.get("disposition_after") or "").upper()
        if disposition == "TAINTED":
            summary["tainted_prelaunch_refusal"] = probe()
    summary["protected_records_after"] = protected_digests(registry, list(args.protected))
    summary["protected_records_unchanged"] = (
        summary["protected_records_after"] == protected_before
    )
    summary["invocation_dir"] = inv_root.name
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    with summary_path.open("x", encoding="utf-8") as fh:
        fh.write(json.dumps(summary, indent=2) + "\n")
    session = summary.get("managed_session") or {}
    run = (summary.get("diagnostic_run") or {}).get("run_result") or {}
    print(
        json.dumps(
            {
                "summary_written": str(summary_path),
                "launched": summary["launched"],
                "run_id": run.get("run_id"),
                "functional": run.get("functional"),
                "cleanup": run.get("cleanup"),
                "disposition_after": (summary.get("diagnostic_run") or {}).get(
                    "disposition_after"
                ),
                "teardown_verified": session.get("teardown_verified"),
                "protected_records_unchanged": summary["protected_records_unchanged"],
            },
            indent=2,
        )
    )
    if not summary["launched"]:
        return 3
    return 0 if session.get("teardown_verified") else 1


def main(argv: list[str] | None = None) -> int:
    argv_list = list(sys.argv[1:] if argv is None else argv)
    if argv_list and argv_list[0] == "_inner":
        inner = argparse.ArgumentParser()
        inner.add_argument("_mode")
        inner.add_argument("--target", required=True)
        inner.add_argument("--amigent", required=True)
        inner.add_argument("--invocation-dir", required=True)
        return _cmd_inner(inner.parse_args(argv_list))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", required=True)
    parser.add_argument("--expected-commit", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--objective", default=OBJECTIVE_ID)
    parser.add_argument("--amigent", required=True)
    parser.add_argument("--summary", required=True)
    parser.add_argument("--protected", action="append", default=[])
    return _cmd_outer(parser.parse_args(argv_list))


if __name__ == "__main__":
    raise SystemExit(main())
