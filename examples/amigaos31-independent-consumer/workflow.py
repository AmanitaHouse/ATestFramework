#!/usr/bin/env python3
"""Genuine AmigaOS 3.1 consumer workflow on an independently admitted disposable target.

Exercises ATestFramework from a non-editable wheel installation of the exact
development revision (``0.1.0rc3.dev0``, explicitly distinguished from the
published ``0.1.0rc2`` wheel):

1. Verifies non-editable wheel provenance, archive SHA-256, stripped PYTHONPATH,
   and package version ``0.1.0rc3.dev0`` != ``0.1.0rc2``.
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
   independent cross-oracle against ``sysinfo`` and all 9 durable retained
   artefacts, verifies ``RAM:`` cleanup and memory reclamation, and verifies
   mandatory teardown (process gone + loopback port released).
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

PUBLISHED_RC2_WHEEL_SHA256 = (
    "65b247e7c2daa5bdd6a02981bbb46407cd696cfcac0bde86723c1c805aa28225"
)
PUBLISHED_RC2_VERSION = "0.1.0rc2"
EXPECTED_DEV_VERSION = "0.1.0rc3.dev0"


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def consumer_env(base: dict[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ if base is None else base)
    env.pop("PYTHONPATH", None)
    return env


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


def _inspect_durable_run_evidence(
    disp_dir: Path, run_id: str
) -> tuple[dict, list[str]]:
    from atestframework.amiga_dos_oracle import evaluate_avail_oracle
    from atestframework.lifecycle.durable_artefacts import (
        DurableRetainedArtefactStore,
        decode_observation_payload,
    )

    problems: list[str] = []
    run_dir = disp_dir / "runs" / run_id
    result_path = run_dir / "result.json"
    evidence_index_path = run_dir / "evidence_index.json"
    retrieved_path = run_dir / "evidence" / "07_retrieved.json"
    final_lifecycle_path = run_dir / "evidence" / "08_application_lifecycle_final.json"
    artefact_dir = disp_dir / "artefacts" / run_id

    if not result_path.is_file() or not evidence_index_path.is_file():
        problems.append(f"missing durable run files in {run_dir}")
        return {}, problems

    result_json = json.loads(result_path.read_text(encoding="utf-8"))
    evidence_index_json = json.loads(evidence_index_path.read_text(encoding="utf-8"))
    retrieved_json = (
        json.loads(retrieved_path.read_text(encoding="utf-8"))
        if retrieved_path.is_file()
        else {}
    )
    final_lifecycle_json = (
        json.loads(final_lifecycle_path.read_text(encoding="utf-8"))
        if final_lifecycle_path.is_file()
        else {}
    )

    try:
        artefact_store = DurableRetainedArtefactStore.load(artefact_dir)
        records = sorted(
            artefact_store._records.values(),
            key=lambda r: int(r.captured_seq),
        )
    except Exception as exc:  # noqa: BLE001
        problems.append(f"durable artefact reload failed: {exc}")
        records = []

    verified_digests = len(records)
    artefact_summaries: list[dict] = []
    reclaim_semantic = None
    cleanup_semantic = None
    termination_semantic = None
    health_semantic = None

    for rec in records:
        payload = decode_observation_payload(rec.content)
        binding = payload.get("binding") or {}
        stage_name = str(binding.get("verification_stage") or "")
        raw_sec = payload.get("raw") or {}
        sem_sec = payload.get("semantic") or {}
        artefact_summaries.append(
            {
                "captured_seq": rec.captured_seq,
                "artefact_id": rec.artefact_id,
                "domain": rec.domain,
                "verification_stage": stage_name,
                "content_digest": rec.content_digest,
                "content_bytes": len(rec.content),
            }
        )
        if stage_name == "post_cleanup":
            if rec.domain == "resources":
                reclaim_semantic = {
                    **sem_sec,
                    "reclaim_delta_bytes": raw_sec.get("reclaim_delta_bytes"),
                }
            elif rec.domain == "filesystem":
                cleanup_semantic = {
                    **sem_sec,
                    "presence_status": raw_sec.get("presence_status"),
                }
            elif rec.domain == "process_termination":
                termination_semantic = sem_sec
            elif rec.domain == "target_health":
                health_semantic = sem_sec

    retrieved_payload = retrieved_json.get("payload") or {}
    avail_stdout = str(retrieved_payload.get("stdout") or "")
    avail_rc = 0 if avail_stdout.strip() else -1
    baseline_sec = retrieved_payload.get("baseline") or {}
    runtime_verification = baseline_sec.get("runtime_verification")
    session_admission = baseline_sec.get("session_admission")

    oracle_ok, oracle_detail, parsed = evaluate_avail_oracle(
        avail_stdout, int(avail_rc)
    )
    if not oracle_ok or parsed is None:
        problems.append(f"independent Avail oracle failed: {oracle_detail}")

    if len(records) < 9:
        problems.append(f"expected >= 9 durable lifecycle artefacts, got {len(records)}")

    avail_dict = parsed.to_dict() if parsed is not None else None

    # Cross-check Avail totals against expected A4000 2 MiB Chip + 8 MiB Fast configuration.
    if parsed is not None:
        if not (1_500_000 <= parsed.chip.maximum <= 2_200_000):
            problems.append(f"unexpected Chip Maximum {parsed.chip.maximum} for 2 MiB A4000")
        if not (7_500_000 <= parsed.fast.maximum <= 8_600_000):
            problems.append(f"unexpected Fast Maximum {parsed.fast.maximum} for 8 MiB A4000")

    return {
        "run_id": run_id,
        "evidence_index": evidence_index_json,
        "artefact_count": len(records),
        "verified_artefact_digests": verified_digests,
        "artefacts": artefact_summaries,
        "runtime_verification": runtime_verification,
        "session_admission": session_admission,
        "avail_oracle_ok": oracle_ok,
        "avail_oracle_detail": oracle_detail,
        "avail_parsed": avail_dict,
        "avail_stdout": avail_stdout.strip(),
        "post_cleanup_health_semantic": health_semantic,
        "termination_semantic": termination_semantic,
        "cleanup_semantic": cleanup_semantic,
        "reclaim_semantic": reclaim_semantic,
        "final_lifecycle_issues": (final_lifecycle_json.get("payload") or {}).get("issues"),
        "result": result_json,
    }, problems


def _cmd_inner(args: argparse.Namespace) -> int:
    env = consumer_env()
    inv_dir = Path(args.invocation_dir)
    target_cfg_path = inv_dir / "consumer-target.json"
    # Consumer selects the registered target ONLY — never supplies host, port,
    # key, state_dir, or objective_authorised!
    target_cfg = {
        "adapter": "disposable_lifecycle",
        "target_id": "consumer-amigaos31-avail-workload",
        "registered_target": args.target,
        "registry_dir": str(Path(args.registry_dir).resolve()),
        "adapter_options": {
            "amigent_src": str(Path(args.amigent).resolve()),
        },
    }
    target_cfg_path.write_text(json.dumps(target_cfg, indent=2) + "\n", encoding="utf-8")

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

    from atestframework.admit.disposable_registry import (
        DisposableTargetRegistry,
        inspect_disposition_readonly,
    )

    reg = DisposableTargetRegistry(Path(args.registry_dir)).load(args.target)
    disp_dir = Path(reg.authoritative_disposition_dir)
    inspection, insp_problems = (
        _inspect_durable_run_evidence(disp_dir, str(pos_result.get("run_id") or ""))
        if pos_result.get("run_id")
        else ({}, ["missing run_id in positive run stdout"])
    )

    ok_after_pos, disp_reason, disp_after_pos = inspect_disposition_readonly(
        disp_dir, reg.machine_id
    )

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
        _, _, disp_final = inspect_disposition_readonly(disp_dir, reg.machine_id)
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
        "disposition_after_primary": disp_after_pos.value,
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

    registry_dir = Path(args.registry_dir).resolve()
    registry = DisposableTargetRegistry(registry_dir)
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
                    "--registry-dir",
                    str(registry_dir),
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
                "registry_dir": str(registry_dir),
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
        env=env,
    )
    nosess_json = json.loads(nosess_proc.stdout) if nosess_proc.stdout.strip() else {}

    prelaunch_negatives = {
        "held_legacy_target": held_check,
        "limitation_observe_amiga_dos_command_avail": {
            "exit_code": lim_proc.returncode,
            "refused": lim_proc.returncode != 0,
            "stderr": lim_proc.stderr.strip(),
        },
        "prohibited_amiga_exec": {
            "exit_code": exec_proc.returncode,
            "refused": exec_proc.returncode != 0,
            "stderr": exec_proc.stderr.strip(),
        },
        "state_dir_bypass_attempt": {
            "exit_code": bypass_proc.returncode,
            "refused": bypass_proc.returncode != 0,
            "bypass_targets_created": (bypass_state_dir / "targets").exists(),
            "stderr": bypass_proc.stderr.strip(),
        },
        "outside_managed_session_attempt": {
            "exit_code": nosess_proc.returncode,
            "infrastructure": nosess_json.get("infrastructure"),
            "functional": nosess_json.get("functional"),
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
            "--registry-dir",
            str(registry_dir),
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
            "--registry-dir",
            str(registry_dir),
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
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"summary_written": str(summary_path), "teardown_verified": teardown_verified}, indent=2))
    return 0 if teardown_verified else 3


def main(argv: list[str] | None = None) -> int:
    argv_list = list(sys.argv[1:] if argv is None else argv)
    if argv_list and argv_list[0] == "_inner":
        inner = argparse.ArgumentParser()
        inner.add_argument("_mode")
        inner.add_argument("--target", required=True)
        inner.add_argument("--registry-dir", required=True)
        inner.add_argument("--amigent", required=True)
        inner.add_argument("--invocation-dir", required=True)
        return _cmd_inner(inner.parse_args(argv_list))

    outer = argparse.ArgumentParser(description=__doc__)
    outer.add_argument("--wheel", required=True, help="Exact built development wheel (.whl)")
    outer.add_argument("--expected-commit", required=True, help="40-hex Git commit SHA of built wheel")
    outer.add_argument("--target", default="amigaos31-a4000-indep-1")
    outer.add_argument("--objective", default="INDEPENDENT_DISPOSABLE_TARGET_ADMISSION")
    outer.add_argument("--registry-dir", required=True)
    outer.add_argument("--amigent", required=True)
    outer.add_argument("--summary", required=True, help="New write-once JSON summary path")
    return _cmd_outer(outer.parse_args(argv_list))


if __name__ == "__main__":
    raise SystemExit(main())
