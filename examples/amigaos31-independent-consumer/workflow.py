#!/usr/bin/env python3
"""Genuine AmigaOS 3.1 consumer workflow on an independently admitted disposable target.

Exercises ATestFramework from a non-editable wheel installation of the version
this tree reports (``0.1.0rc3``, the proposed developer preview, not a
published release and explicitly distinguished from the published
``0.1.0rc2`` wheel). Historical live runs recorded ``0.1.0rc3.dev0`` wheels
and did not execute an rc3 release wheel.

1. Verifies non-editable wheel provenance, archive SHA-256, stripped PYTHONPATH,
   and package version ``0.1.0rc3`` != ``0.1.0rc2``.
2. Exercises pre-launch negative boundaries:
   - Historical ``disposable-amigaos-a4000`` remains ``TAINTED`` byte-for-byte
     and is refused before launch.
   - ``observe_amiga_dos_command`` rejects ``C:Avail`` (demonstrating the
     locked Echo limitation) and ``amiga_exec`` remains prohibited.
   - ``--state-dir`` disposition bypass is refused before contact.
   - Outside-``ManagedSession`` execution is refused before contact.
3. Launches the independently provisioned AmigaOS 3.1 target exclusively via
   ``atestframework.session.cli run`` (``ManagedSession``), executes bounded
   ``C:Avail`` lifecycle verification through ``atest run``, evaluates an
   independent cross-oracle against the actual recorded return code and all 9
   durable retained artefacts, verifies ``RAM:`` cleanup and memory
   reclamation, and verifies mandatory teardown (process gone + loopback port
   released).
4. Derives the acceptance verdict offline from retained evidence
   (``acceptance.py``): ``FUNCTIONAL_PASS``, ``DEFECT_DETECTION_DEMONSTRATED``
   or ``REJECTED``. Verified teardown is reported separately and never implies
   workload or evidence acceptance.

The registry is always the host's authoritative admission registry; the
consumer selects a registered target by identity only and cannot supply a
registry location.

``reassess`` re-derives the verdict for an existing summary without contacting
any target and writes a new, write-once acceptance report.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlparse

HERE = Path(__file__).resolve().parent
SPECS_DIR = HERE / "specs"
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import acceptance  # noqa: E402

PUBLISHED_RC2_WHEEL_SHA256 = (
    "65b247e7c2daa5bdd6a02981bbb46407cd696cfcac0bde86723c1c805aa28225"
)
PUBLISHED_RC2_VERSION = "0.1.0rc2"
# Development identity of this tree. The published preview remains 0.1.0rc3.
EXPECTED_DEV_VERSION = "0.1.0rc4.dev0"


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def consumer_env(base: dict[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ if base is None else base)
    env.pop("PYTHONPATH", None)
    return env


def outside_session_probe_env(env: dict[str, str], objective: str) -> dict[str, str]:
    """Environment for the run attempted outside any ``ManagedSession``.

    Names the authorised objective as ``session.cli run`` would, so that the
    managed session is the only missing prerequisite. Without it the run is
    refused earlier for a missing objective and the session gate is never
    reached.
    """
    from atestframework.admit.disposable_registry import ACTIVE_OBJECTIVE_ENV

    probe = consumer_env(env)
    probe[ACTIVE_OBJECTIVE_ENV] = objective
    return probe


def file_url_to_path(url: str) -> Path | None:
    if not url.startswith("file:"):
        return None
    raw = unquote(urlparse(url).path)
    if os.name == "nt" and len(raw) >= 3 and raw[0] == "/" and raw[2] == ":":
        raw = raw[1:]
    return Path(raw)


def installed_archive_sha256(direct_url: dict) -> str:
    archive = direct_url.get("archive_info") or {}
    hashes = archive.get("hashes") or {}
    if isinstance(hashes, dict) and hashes.get("sha256"):
        return str(hashes["sha256"])
    legacy = str(archive.get("hash") or "")
    if legacy.startswith("sha256="):
        return legacy.split("=", 1)[1]
    return ""


def verify_non_editable_dev_wheel_install(wheel: Path) -> tuple[dict, list[str]]:
    from importlib.metadata import distribution

    import atestframework

    problems: list[str] = []
    wheel_sha = _sha256_file(wheel)
    if wheel_sha == PUBLISHED_RC2_WHEEL_SHA256:
        problems.append(
            "supplied wheel SHA-256 equals published 0.1.0rc2 wheel; "
            "Section 6 requires the exact development revision wheel"
        )
    if atestframework.__version__ == PUBLISHED_RC2_VERSION:
        problems.append("installed version is published 0.1.0rc2 rather than development revision")
    if atestframework.__version__ != EXPECTED_DEV_VERSION:
        problems.append(
            f"installed version {atestframework.__version__!r} != {EXPECTED_DEV_VERSION!r}"
        )

    direct_text = ""
    for item in distribution("atestframework").files or []:
        if item.name == "direct_url.json":
            direct_text = item.read_text(encoding="utf-8")
            break
    direct_url = json.loads(direct_text) if direct_text else {}
    if "dir_info" in direct_url:
        problems.append("installation is editable (dir_info present in direct_url.json)")
    inst_sha = installed_archive_sha256(direct_url)
    if inst_sha != wheel_sha:
        problems.append(f"installed archive SHA-256 {inst_sha!r} != wheel {wheel_sha!r}")
    origin = file_url_to_path(str(direct_url.get("url") or ""))
    if origin is None or origin.resolve() != wheel.resolve():
        problems.append(f"install origin {origin} != supplied wheel {wheel.resolve()}")

    mod_file = Path(atestframework.__file__).resolve()
    prefix = Path(sys.prefix).resolve()
    try:
        mod_file.relative_to(prefix)
    except ValueError:
        problems.append(f"module {mod_file} loaded from outside venv prefix {prefix}")

    if "PYTHONPATH" in os.environ:
        problems.append("PYTHONPATH must not be set in consumer process")

    info = {
        "installed_version": atestframework.__version__,
        "published_rc2_version": PUBLISHED_RC2_VERSION,
        "wheel_path": str(wheel.resolve()),
        "wheel_sha256": wheel_sha,
        "published_rc2_wheel_sha256": PUBLISHED_RC2_WHEEL_SHA256,
        "distinct_from_rc2": wheel_sha != PUBLISHED_RC2_WHEEL_SHA256
        and atestframework.__version__ != PUBLISHED_RC2_VERSION,
        "editable": "dir_info" in direct_url,
        "module_file": str(mod_file),
        "venv_prefix": str(prefix),
    }
    return info, problems


def _run_atest(args: list[str], *, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "atestframework.cli", *args],
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )


def _read_record(disp_dir: Path, machine_id: str) -> dict | None:
    path = disp_dir / "targets" / f"{machine_id}.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _cmd_inner(args: argparse.Namespace) -> int:
    from atestframework.admit.disposable_registry import (
        DisposableTargetRegistry,
        inspect_registered_disposition,
    )

    env = consumer_env()
    inv_dir = Path(args.invocation_dir)
    target_cfg_path = inv_dir / "consumer-target.json"
    # Consumer selects the registered target ONLY — never supplies host, port,
    # key, state_dir, registry location or objective_authorised!
    target_cfg = {
        "adapter": "disposable_lifecycle",
        "target_id": "consumer-amigaos31-avail-workload",
        "registered_target": args.target,
        "adapter_options": {
            "amigent_src": str(Path(args.amigent).resolve()),
        },
    }
    target_cfg_path.write_text(json.dumps(target_cfg, indent=2) + "\n", encoding="utf-8")

    registry = DisposableTargetRegistry()
    reg = registry.load(args.target)
    disp_dir = Path(reg.authoritative_disposition_dir)
    ok_before, reason_before, disp_before = inspect_registered_disposition(
        reg, registry_root=registry.root, allow_active_self_lock=True
    )

    pos_proc = _run_atest(
        [
            "run",
            str(SPECS_DIR / "avail_lifecycle_pass.json"),
            "--target-config",
            str(target_cfg_path),
        ],
        env=env,
    )
    pos_result = json.loads(pos_proc.stdout) if pos_proc.stdout.strip() else {}

    inspection, insp_problems = (
        acceptance.inspect_run_evidence(disp_dir, str(pos_result.get("run_id") or ""))
        if pos_result.get("run_id")
        else ({}, ["missing run_id in positive run stdout"])
    )

    ok_after_pos, disp_reason, disp_after_pos = inspect_registered_disposition(
        reg, registry_root=registry.root, allow_active_self_lock=True
    )
    record_after_pos = _read_record(disp_dir, reg.machine_id)

    followup: dict = {}
    if ok_after_pos:
        # Target remained CLEAN: also run the negative wrong-expected assertion check!
        neg_proc = _run_atest(
            [
                "run",
                str(SPECS_DIR / "avail_wrong_expected.json"),
                "--target-config",
                str(target_cfg_path),
            ],
            env=env,
        )
        neg_result = json.loads(neg_proc.stdout) if neg_proc.stdout.strip() else {}
        _, _, disp_final = inspect_registered_disposition(
            reg, registry_root=registry.root, allow_active_self_lock=True
        )
        followup = {
            "mode": "wrong_expected_functional_fail_check",
            "exit_code": neg_proc.returncode,
            "result": neg_result,
            "disposition_after": disp_final.value,
        }
    else:
        # Genuine hold/reclaim finding: verify subsequent run is PREREQUISITE_BLOCKED!
        held_proc = _run_atest(
            [
                "run",
                str(SPECS_DIR / "avail_lifecycle_pass.json"),
                "--target-config",
                str(target_cfg_path),
            ],
            env=env,
        )
        held_result = json.loads(held_proc.stdout) if held_proc.stdout.strip() else {}
        followup = {
            "mode": "post_taint_prerequisite_blocked_check",
            "exit_code": held_proc.returncode,
            "result": held_result,
            "disposition_after": disp_after_pos.value,
            "disposition_reason": disp_reason,
        }

    inner_out = {
        "consumer_target_config": target_cfg,
        "positive_run_exit_code": pos_proc.returncode,
        "positive_run_stderr": pos_proc.stderr.strip(),
        "positive_run_result": pos_result,
        "evidence_inspection": inspection,
        "evidence_problems": insp_problems,
        "disposition_before_primary": disp_before.value,
        "disposition_before_admissible": ok_before,
        "disposition_before_reason": reason_before,
        "disposition_after_primary": disp_after_pos.value,
        "disposition_record_after_primary": record_after_pos,
        "followup_check": followup,
    }
    (inv_dir / "inner-session-report.json").write_text(
        json.dumps(inner_out, indent=2) + "\n", encoding="utf-8"
    )
    return 0


def _cmd_outer(args: argparse.Namespace) -> int:
    summary_path = Path(args.summary)
    if summary_path.exists():
        raise SystemExit(f"refusing to overwrite existing summary {summary_path}")

    # Strip PYTHONPATH in current process check if caller set it; re-exec clean if needed.
    if "PYTHONPATH" in os.environ:
        env_clean = consumer_env()
        proc = subprocess.run([sys.executable, __file__, *sys.argv[1:]], env=env_clean)
        return int(proc.returncode)

    env = consumer_env()
    wheel = Path(args.wheel).resolve()
    install_info, install_problems = verify_non_editable_dev_wheel_install(wheel)
    if install_problems:
        raise SystemExit(
            f"consumer wheel verification failed: {install_problems}"
        )

    inv_root = summary_path.resolve().parent / "invocations" / uuid.uuid4().hex
    inv_root.mkdir(parents=True, exist_ok=False)

    from atestframework.admit.disposable_registry import (
        LEGACY_DISPOSABLE_MACHINE_ID,
        DisposableTargetRegistry,
        inspect_disposition_readonly,
    )
    from atestframework.session import _platform as session_plat

    registry = DisposableTargetRegistry()
    reg = registry.load(args.target)

    # 1. Verify historical held target remains TAINTED and is refused before launch!
    sentinel = registry.get_sentinel(LEGACY_DISPOSABLE_MACHINE_ID)
    held_check: dict = {"checked": False}
    held_before_sha = ""
    held_file: Path | None = None
    if sentinel and sentinel.authoritative_disposition_dir:
        held_disp_dir = Path(sentinel.authoritative_disposition_dir)
        cand = held_disp_dir / "targets" / f"{LEGACY_DISPOSABLE_MACHINE_ID}.json"
        if cand.is_file():
            held_file = cand
            held_before_sha = _sha256_file(cand)
            ok_h, reason_h, disp_h = inspect_disposition_readonly(
                held_disp_dir, LEGACY_DISPOSABLE_MACHINE_ID
            )
            pre_held = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "atestframework.session.cli",
                    "verify-prelaunch",
                    "--target",
                    LEGACY_DISPOSABLE_MACHINE_ID,
                    "--objective",
                    args.objective,
                ],
                env=env,
                text=True,
                capture_output=True,
            )
            held_check = {
                "checked": True,
                "machine_id": LEGACY_DISPOSABLE_MACHINE_ID,
                "disposition": disp_h.value,
                "admissible": ok_h,
                "reason": reason_h,
                "prelaunch_exit_code": pre_held.returncode,
                "prelaunch_stderr": pre_held.stderr.strip(),
                "sha256_before": held_before_sha,
            }

    # 2. Pre-launch negative boundary checks (limitation + prohibited EXEC + bypass + no-session).
    lim_proc = _run_atest(
        ["run", str(SPECS_DIR / "limitation_dos_avail.json")], env=env
    )
    exec_proc = _run_atest(
        ["run", str(SPECS_DIR / "prohibited_exec.json")], env=env
    )

    bypass_state_dir = inv_root / "attempted-bypass-state"
    probe_cfg_path = inv_root / "probe-target.json"
    probe_cfg_path.write_text(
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
    bypass_proc = _run_atest(
        [
            "run",
            str(SPECS_DIR / "avail_lifecycle_pass.json"),
            "--target-config",
            str(probe_cfg_path),
            "--state-dir",
            str(bypass_state_dir),
        ],
        env=env,
    )
    nosess_proc = _run_atest(
        [
            "run",
            str(SPECS_DIR / "avail_lifecycle_pass.json"),
            "--target-config",
            str(probe_cfg_path),
        ],
        env=outside_session_probe_env(env, args.objective),
    )
    nosess_json = json.loads(nosess_proc.stdout) if nosess_proc.stdout.strip() else {}

    lim_stderr = lim_proc.stderr.strip()
    exec_stderr = exec_proc.stderr.strip()
    bypass_stderr = bypass_proc.stderr.strip()
    prelaunch_negatives = {
        "held_legacy_target": held_check,
        "limitation_observe_amiga_dos_command_avail": {
            "exit_code": lim_proc.returncode,
            "refused_for_stated_reason": lim_proc.returncode != 0
            and acceptance.LIMITATION_REFUSAL in lim_stderr,
            "stderr": lim_stderr,
        },
        "prohibited_amiga_exec": {
            "exit_code": exec_proc.returncode,
            "refused_for_stated_reason": exec_proc.returncode != 0
            and acceptance.EXEC_REFUSAL in exec_stderr,
            "stderr": exec_stderr,
        },
        "state_dir_bypass_attempt": {
            "exit_code": bypass_proc.returncode,
            "refused_for_stated_reason": bypass_proc.returncode != 0
            and acceptance.BYPASS_REFUSAL in bypass_stderr,
            "bypass_targets_created": (bypass_state_dir / "targets").exists(),
            "stderr": bypass_stderr,
        },
        "outside_managed_session_attempt": {
            "exit_code": nosess_proc.returncode,
            "run_id": nosess_json.get("run_id"),
            "infrastructure": nosess_json.get("infrastructure"),
            "functional": nosess_json.get("functional"),
            "messages": nosess_json.get("messages") or [],
            "stderr": nosess_proc.stderr.strip(),
        },
    }

    # 3. Launch genuine ManagedSession via installed atestframework.session.cli!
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
            "240",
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
        session_envelope = json.loads(envelope_path.read_text(encoding="utf-8"))
    elif session_proc.stdout.strip():
        try:
            session_envelope = json.loads(session_proc.stdout)
        except json.JSONDecodeError:
            session_envelope = {"raw_stdout": session_proc.stdout[-2000:]}
    else:
        session_envelope = {"raw_stderr": session_proc.stderr[-2000:]}
    inner_report_path = inv_root / "inner-session-report.json"
    inner_report = (
        json.loads(inner_report_path.read_text(encoding="utf-8"))
        if inner_report_path.is_file()
        else {}
    )

    # 4. Post-session verification: endpoint completely free & held target untouched!
    post_listeners = session_plat.listener_view(reg.endpoint_port)
    endpoint_free_after = (
        post_listeners.complete
        and post_listeners.listener_count == 0
        and not session_plat.endpoint_accepting(reg.endpoint_host, reg.endpoint_port)
    )
    held_unchanged = True
    if held_file is not None:
        held_after_sha = _sha256_file(held_file)
        held_unchanged = held_after_sha == held_before_sha
        held_check["sha256_after"] = held_after_sha
        held_check["preserved_byte_for_byte"] = held_unchanged

    teardown = session_envelope.get("teardown") or {}
    teardown_verified = bool(teardown.get("verified")) and endpoint_free_after

    summary = {
        "schema": "atestframework.phase5.independent_disposable_demonstration.v1",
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
        "installation": install_info,
        "prelaunch_negatives": prelaunch_negatives,
        "managed_session": {
            "cli_exit_code": session_proc.returncode,
            "status": session_envelope.get("status"),
            "session_id": session_envelope.get("session_id"),
            "process_verification": session_envelope.get("process_verification"),
            "teardown": teardown,
            "post_check_endpoint_free": endpoint_free_after,
            "teardown_verified": teardown_verified,
        },
        "genuine_execution": inner_report,
        "held_target_preserved": held_unchanged,
    }
    verdict = acceptance.assess(summary)
    summary["acceptance"] = verdict
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "summary_written": str(summary_path),
                "verdict": verdict["verdict"],
                "unsatisfied": verdict["unsatisfied"],
                "teardown_verified": teardown_verified,
            },
            indent=2,
        )
    )
    return int(verdict["exit_code"])


def _cmd_reassess(args: argparse.Namespace) -> int:
    out_path = Path(args.out)
    if out_path.exists():
        raise SystemExit(f"refusing to overwrite existing acceptance report {out_path}")
    summary_path = Path(args.summary)
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    disp_dir = Path(args.disposition_dir) if args.disposition_dir else None
    verdict = acceptance.assess(summary, disposition_dir=disp_dir)
    report = {
        **verdict,
        "reassessed_at": _utc_now(),
        "source_summary": summary_path.name,
        "source_summary_sha256": _sha256_file(summary_path),
        "source_recorded_verdict": (summary.get("acceptance") or {}).get("verdict"),
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("x", encoding="utf-8") as fh:
        fh.write(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"report_written": str(out_path), "verdict": verdict["verdict"]}, indent=2))
    return int(verdict["exit_code"])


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
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="Execute the genuine workflow inside a ManagedSession")
    run.add_argument("--wheel", required=True, help="Exact built development wheel (.whl)")
    run.add_argument("--expected-commit", required=True, help="40-hex Git commit SHA of built wheel")
    run.add_argument("--target", required=True, help="Registered machine identity")
    run.add_argument("--objective", default="INDEPENDENT_DISPOSABLE_TARGET_ADMISSION")
    run.add_argument("--amigent", required=True)
    run.add_argument("--summary", required=True, help="New write-once JSON summary path")
    reassess = sub.add_parser(
        "reassess", help="Re-derive the acceptance verdict offline from retained evidence"
    )
    reassess.add_argument("--summary", required=True, help="Existing workflow summary JSON")
    reassess.add_argument("--out", required=True, help="New write-once acceptance report path")
    reassess.add_argument(
        "--disposition-dir",
        help="Retained disposition evidence directory (default: the summary's recorded "
        "authoritative_disposition_dir); read only",
    )
    args = parser.parse_args(argv_list)
    if args.command == "reassess":
        return _cmd_reassess(args)
    return _cmd_outer(args)


if __name__ == "__main__":
    raise SystemExit(main())
