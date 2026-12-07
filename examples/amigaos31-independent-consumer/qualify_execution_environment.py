#!/usr/bin/env python3
"""Execution environment qualification on a disposable AmigaOS 3.1 target.

Objective ``AMIGAOS31_EXECUTION_ENVIRONMENT_QUALIFICATION`` (ADR-0012).
Diagnostic only: this harness never produces an application acceptance
verdict, a functional pass or an approved baseline.

1. Verifies the non-editable development wheel exactly as ``workflow.py`` does.
2. Writes the qualification definition for one pre-registered plan into the
   invocation directory and records its SHA-256.
3. Pre-launch, with no emulator running, the consumer probe and the
   qualification definition must each be refused at the managed-session gate
   before contact. Any other outcome stops the harness before launch.
4. Launches the target once through ``atestframework.session.cli run``
   (``ManagedSession``) and runs the definition once through ``atest run``.
   The unchanged Stage 8 cleanup and reclaim verification applies; a failure
   keeps its negative result and normal disposition.
5. Records the session teardown, the endpoint state and the SHA-256 of every
   protected record before and after.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPECS_DIR = HERE / "specs"
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from diagnose_reclamation import (  # noqa: E402
    PROBE_SPEC,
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

TEMPLATE_SPEC = SPECS_DIR / "environment_qualification.json"
SCHEMA = "atestframework.amigaos31_environment_qualification.v1"
MAX_SESSION_SECONDS = 1800


def write_plan_spec(plan: str, out_dir: Path) -> Path:
    """The committed template with only the pre-registered plan identifier set."""
    from atestframework.qualification_plans import PLANS

    if plan not in PLANS:
        raise SystemExit(f"plan {plan!r} is not pre-registered")
    spec = json.loads(TEMPLATE_SPEC.read_text(encoding="utf-8"))
    spec["execute"][0]["plan"] = plan
    path = out_dir / f"environment_qualification-{plan}.json"
    path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
    return path


def retained_qualification(disp_dir: Path, run_id: str) -> list[dict]:
    """Decoded diagnostic and live-baseline artefacts retained for the run."""
    root = disp_dir / "artefacts" / run_id
    out = []
    for pattern in ("art-reclamation_diagnostic-*.json", "art-baseline_observation-*.json"):
        for meta in sorted(root.glob(pattern)):
            body = meta.with_suffix(".bin")
            entry = {"artefact_id": meta.stem,
                     "meta": json.loads(meta.read_text(encoding="utf-8"))}
            if body.is_file():
                entry["sha256"] = _sha256_file(body)
                entry["payload"] = json.loads(body.read_bytes())
            out.append(entry)
    return out


def _cmd_inner(args: argparse.Namespace) -> int:
    from atestframework.admit.disposable_registry import (
        DisposableTargetRegistry,
        inspect_registered_disposition,
    )

    env = consumer_env()
    inv_dir = Path(args.invocation_dir)
    spec_path = Path(args.spec)
    target_cfg_path = inv_dir / "consumer-target.json"
    target_cfg = {
        "adapter": "disposable_lifecycle",
        "target_id": "consumer-amigaos31-environment-qualification",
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
    proc = _run_atest(["run", str(spec_path), "--target-config", str(target_cfg_path)], env=env)
    finished = _utc_now()
    result = _json_or_empty(proc.stdout)
    run_id = str(result.get("run_id") or "")
    ok_after, reason_after, disp_after = inspect_registered_disposition(
        reg, registry_root=registry.root, allow_active_self_lock=True
    )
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
        "retained_artefacts": retained_qualification(disp_dir, run_id) if run_id else [],
    }
    (inv_dir / "inner-session-report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    return 0


def _cmd_outer(args: argparse.Namespace) -> int:
    summary_path = Path(args.summary)
    if summary_path.exists():
        raise SystemExit(f"refusing to overwrite existing summary {summary_path}")
    env = consumer_env()
    wheel = Path(args.wheel).resolve()
    install_info, install_problems = verify_non_editable_dev_wheel_install(wheel)
    if install_problems:
        raise SystemExit(f"consumer wheel verification failed: {install_problems}")

    from atestframework.admit.disposable_registry import DisposableTargetRegistry
    from atestframework.session import _platform as session_plat

    registry = DisposableTargetRegistry()
    reg = registry.load(args.target)
    inv_root = summary_path.resolve().parent / "invocations" / uuid.uuid4().hex
    inv_root.mkdir(parents=True, exist_ok=False)
    spec_path = write_plan_spec(args.plan, inv_root)
    protected_before = protected_digests(registry, list(args.protected))

    prelaunch = subprocess.run(
        [sys.executable, "-m", "atestframework.session.cli", "verify-prelaunch",
         "--target", args.target, "--objective", args.objective],
        env=env, text=True, capture_output=True,
    )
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
    consumer_probe = probe_reached_session_gate(
        _run_atest(["run", str(PROBE_SPEC), "--target-config", str(probe_cfg)], env=probe_env)
    )
    qualification_probe = probe_reached_session_gate(
        _run_atest(["run", str(spec_path), "--target-config", str(probe_cfg)], env=probe_env)
    )
    pre_listeners = session_plat.listener_view(reg.endpoint_port)
    summary: dict = {
        "schema": SCHEMA,
        "diagnostic_only": True,
        "acceptance_result": None,
        "recorded_at": _utc_now(),
        "expected_git_commit": args.expected_commit,
        "objective_id": args.objective,
        "plan": args.plan,
        "plan_spec_sha256": _sha256_file(spec_path),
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
        "installation": install_info,
        "prelaunch": {
            "verify_prelaunch_exit_code": prelaunch.returncode,
            "verify_prelaunch_stdout": prelaunch.stdout.strip(),
            "verify_prelaunch_stderr": prelaunch.stderr.strip(),
            "endpoint_listeners_before": pre_listeners.listener_count,
            "consumer_outside_session_probe": consumer_probe,
            "qualification_outside_session_probe": qualification_probe,
        },
        "protected_records_before": protected_before,
    }
    launch_ok = (
        prelaunch.returncode == 0
        and consumer_probe["refused_at_session_gate_before_contact"]
        and qualification_probe["refused_at_session_gate_before_contact"]
        and pre_listeners.complete
        and pre_listeners.listener_count == 0
    )
    if not launch_ok:
        summary["launched"] = False
        summary["stop_reason"] = "pre-launch probe validation or admission failed"
    else:
        envelope_path = inv_root / "session-envelope.json"
        session_proc = subprocess.run(
            [
                sys.executable, "-m", "atestframework.session.cli", "run",
                "--target", args.target, "--objective", args.objective,
                "--max-duration", str(MAX_SESSION_SECONDS),
                "--summary-out", str(envelope_path),
                "--",
                sys.executable, str(Path(__file__).resolve()), "_inner",
                "--target", args.target,
                "--amigent", str(Path(args.amigent).resolve()),
                "--invocation-dir", str(inv_root),
                "--spec", str(spec_path),
            ],
            env=env, text=True, capture_output=True,
        )
        if envelope_path.is_file():
            envelope = json.loads(envelope_path.read_text(encoding="utf-8"))
        else:
            envelope = _json_or_empty(session_proc.stdout) or {
                "raw_stderr": session_proc.stderr[-2000:]
            }
        inner_path = inv_root / "inner-session-report.json"
        inner = json.loads(inner_path.read_text(encoding="utf-8")) if inner_path.is_file() else {}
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
        }
        summary["qualification_run"] = inner
    summary["protected_records_after"] = protected_digests(registry, list(args.protected))
    summary["protected_records_unchanged"] = (
        summary["protected_records_after"] == protected_before
    )
    summary["invocation_dir"] = inv_root.name
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    with summary_path.open("x", encoding="utf-8") as fh:
        fh.write(json.dumps(summary, indent=2) + "\n")
    session = summary.get("managed_session") or {}
    run = (summary.get("qualification_run") or {}).get("run_result") or {}
    print(json.dumps({
        "summary_written": str(summary_path),
        "launched": summary["launched"],
        "plan": args.plan,
        "run_id": run.get("run_id"),
        "functional": run.get("functional"),
        "cleanup": run.get("cleanup"),
        "disposition_after": (summary.get("qualification_run") or {}).get("disposition_after"),
        "teardown_verified": session.get("teardown_verified"),
        "protected_records_unchanged": summary["protected_records_unchanged"],
    }, indent=2))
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
        inner.add_argument("--spec", required=True)
        return _cmd_inner(inner.parse_args(argv_list))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", required=True)
    parser.add_argument("--expected-commit", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--plan", required=True, help="Pre-registered plan identifier")
    parser.add_argument(
        "--objective", default="AMIGAOS31_EXECUTION_ENVIRONMENT_QUALIFICATION"
    )
    parser.add_argument(
        "--amigent", required=True,
        help="AmiGent source root: the directory containing the amigent package",
    )
    parser.add_argument("--summary", required=True, help="New write-once JSON summary path")
    parser.add_argument(
        "--protected", action="append", default=[],
        help="Machine identity whose authoritative record must stay unchanged (repeatable)",
    )
    return _cmd_outer(parser.parse_args(argv_list))


if __name__ == "__main__":
    raise SystemExit(main())
