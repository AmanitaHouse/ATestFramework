#!/usr/bin/env python3
"""Qualified AmigaOS 3.1 application lifecycle in one ManagedSession.

The harness first runs the pre-registered initialisation/qualification plan,
stops on any rejection or hold, seals a fresh application-ready Stage 3
reading against that evidence, then runs the existing C:Avail lifecycle at the
unchanged 64-byte reclaim tolerance.  Cold-start comparison remains separate.
"""

from __future__ import annotations

import argparse
import csv
import importlib
import io
import json
import os
import subprocess
import sys
import tomllib
import uuid
import zipfile
from importlib.metadata import PackageNotFoundError, distribution, packages_distributions
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
WORKSPACE_ROOT = HERE.parents[1]
SPECS = HERE / "specs"
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import acceptance  # noqa: E402
from diagnose_reclamation import (  # noqa: E402
    _json_or_empty,
    probe_reached_session_gate,
    protected_digests,
)
from qualify_execution_environment import write_plan_spec  # noqa: E402
from workflow import (  # noqa: E402
    _read_record,
    _run_atest,
    _sha256_file,
    _utc_now,
    consumer_env,
    outside_session_probe_env,
    verify_non_editable_dev_wheel_install,
)

OBJECTIVE = "QUALIFIED_APPLICATION_LIFECYCLE_VALIDATION"
MULTI_OBJECTIVE = "MULTI_APPLICATION_LIFECYCLE_VALIDATION"
MULTI_OBJECTIVE_R2 = "MULTI_APPLICATION_LIFECYCLE_VALIDATION_R2"
MULTI_OBJECTIVE_R3_COPY = "MULTI_APPLICATION_LIFECYCLE_VALIDATION_R3_COPY"
ECHO_OBJECTIVE = "COMMON_ECHO_DISPOSABLE_LIVE_VALIDATION"
MULTI_OBJECTIVES = frozenset(
    {MULTI_OBJECTIVE, MULTI_OBJECTIVE_R2, MULTI_OBJECTIVE_R3_COPY}
)
SUPPORTED_OBJECTIVES = frozenset({OBJECTIVE, ECHO_OBJECTIVE, *MULTI_OBJECTIVES})
PLAN = "Q-amigaos31-a4000-workbench-newshell"
SCHEMA = "atestframework.qualified_application_lifecycle_invocation.v1"
PREFLIGHT_SCHEMA = "atestframework.qualified_application_lifecycle_preflight.v1"
DEFAULT_APPLICATION_SPEC = {
    OBJECTIVE: SPECS / "avail_lifecycle_pass.json",
    ECHO_OBJECTIVE: SPECS / "echo_lifecycle_pass.json",
    MULTI_OBJECTIVE: SPECS / "sort_lifecycle_pass.json",
    MULTI_OBJECTIVE_R2: SPECS / "sort_lifecycle_pass.json",
    MULTI_OBJECTIVE_R3_COPY: SPECS / "copy_lifecycle_pass.json",
}
ECHO_WORKLOAD_ID = "consumer-amigaos31-echo-workload"
AVAIL_WORKLOAD_ID = "consumer-amigaos31-qualified-avail-workload"
QUALIFIED_ALLOWED_COMMANDS = frozenset(
    {
        "C:Echo ATEST_ORACLE_OK",
        "C:Avail",
        "C:Avail >NIL:",
        "C:Resident",
        "NewShell",
        "NewCLI",
        "NewShell FROM NIL:",
    }
)
MULTI_ALLOWED_COMMANDS = frozenset(
    {
        "C:Echo ATEST_ORACLE_OK",
        "C:Avail",
        "C:Sort FROM RAM:atest/lifecycle-disposable/unsorted.txt TO RAM:atest/lifecycle-disposable/sorted.txt",
        "C:Copy FROM RAM:atest/lifecycle-disposable/source.bin TO RAM:atest/lifecycle-disposable/dest.bin",
        "C:Avail >NIL:",
        "C:Resident",
        "NewShell",
        "NewCLI",
        "NewShell FROM NIL:",
    }
)
# Resident Echo is the only application command. NewShell and C:Avail belong
# to the qualification binding and are not application workloads.
ECHO_ALLOWED_COMMANDS = frozenset({"Echo ATEST_ORACLE_OK"})
ECHO_QUALIFICATION_COMMANDS = frozenset({"C:Avail", "NewShell"})
ADMITTED_ECHO_TEST_ID = "amigaos31.indep.echo_lifecycle"
# R3_COPY authorises sealed C:Copy only — Sort is excluded from the grant.
MULTI_R3_COPY_ALLOWED_COMMANDS = frozenset(
    {
        "C:Echo ATEST_ORACLE_OK",
        "C:Avail",
        "C:Copy FROM RAM:atest/lifecycle-disposable/source.bin TO RAM:atest/lifecycle-disposable/dest.bin",
        "C:Avail >NIL:",
        "C:Resident",
        "NewShell",
        "NewCLI",
        "NewShell FROM NIL:",
    }
)


def _allowed_commands_for_objective(objective_id: str) -> frozenset[str]:
    if objective_id == ECHO_OBJECTIVE:
        return ECHO_ALLOWED_COMMANDS
    if objective_id == MULTI_OBJECTIVE_R3_COPY:
        return MULTI_R3_COPY_ALLOWED_COMMANDS
    if objective_id in {MULTI_OBJECTIVE, MULTI_OBJECTIVE_R2}:
        return MULTI_ALLOWED_COMMANDS
    return QUALIFIED_ALLOWED_COMMANDS
MAX_SESSION_SECONDS = 1800
# Host-side imports that must resolve in the selected interpreter before any
# emulator launch. AmiGent screen capture requires Pillow; Capstone is required
# by AmiGent analysis helpers used on the disposable path.
REQUIRED_PREFLIGHT_IMPORTS = (
    "atestframework",
    "atestframework.session.cli",
    "atestframework.qualification_profile",
    "PIL",
    "PIL.Image",
    "capstone",
    "packaging",
)
AMIGENT_LIFECYCLE_HELPER_IMPORTS = (
    "amigent.safety",
    "amigent.screentext",
    "amigent.amigentd",
    "amigent.channel",
    "amigent.pictures",
)


def _check(checks: list[dict[str, Any]], name: str, ok: bool, detail: Any) -> bool:
    checks.append({"check": name, "passed": bool(ok), "detail": detail})
    return bool(ok)


def _verified_qualification_handoff(
    *,
    disposition: Path,
    run_id: str,
    reported_result: dict[str, Any],
    machine_id: str,
    session_id: str,
    objective_id: str,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]], list[str]]:
    """Verify retained qualification result, Stage 3 and profile before app contact."""
    from atestframework.lifecycle.durable_artefacts import (
        DurableRetainedArtefactStore,
        decode_observation_payload,
    )

    problems: list[str] = []
    retained: list[dict[str, Any]] = []
    run_dir = disposition / "runs" / run_id
    result = _json_or_empty(
        (run_dir / "result.json").read_text(encoding="utf-8")
        if (run_dir / "result.json").is_file()
        else ""
    )
    if not result or any(
        result.get(field) != reported_result.get(field)
        for field in (
            "run_id",
            "functional",
            "infrastructure",
            "cleanup",
            "tainted",
            "evidence_completeness",
        )
    ):
        problems.append("reported qualification result does not match retained result")
    if (
        result.get("functional") != "PASS"
        or result.get("infrastructure") != "COMPLETED"
        or result.get("cleanup") != "CLEAN"
        or result.get("tainted") is not False
        or result.get("evidence_completeness") != "COMPLETE"
        or result.get("messages")
        or acceptance._stage_failures(result)
    ):
        problems.append("retained qualification result is not a complete clean pass")
    try:
        store = DurableRetainedArtefactStore.load(
            disposition / "artefacts" / run_id
        )
        records = list(store._records.values())
    except Exception as exc:  # noqa: BLE001
        return None, retained, problems + [
            f"qualification artefact store verification failed: {exc}"
        ]
    identity, identity_problems = acceptance._independent_identity(
        run_dir=run_dir,
        run_id=run_id,
        machine_id=machine_id,
        session_id=session_id,
        objective_id=objective_id,
    )
    problems.extend(identity_problems)
    sealed_live = acceptance._load_sealed_live_admission(run_dir)
    profile_candidates: list[dict[str, Any]] = []
    for record in records:
        try:
            payload = decode_observation_payload(record.content)
        except Exception as exc:  # noqa: BLE001
            problems.append(f"qualification artefact {record.artefact_id} refused: {exc}")
            continue
        retained.append(
            {
                "artefact_id": record.artefact_id,
                "content_digest": record.content_digest,
                "domain": record.domain,
                "payload": payload,
            }
        )
        if record.domain != "reclamation_diagnostic":
            continue
        binding = payload.get("binding") or {}
        profile = (
            ((payload.get("raw") or {}).get("qualification") or {}).get(
                "profile_assessment"
            )
            or {}
        )
        if not profile:
            continue
        if (
            binding.get("run_id") != run_id
            or binding.get("target_id") != machine_id
            or binding.get("session_id") != session_id
            or binding.get("objective_id") != objective_id
            or binding.get("verification_stage") != "cleanup"
        ):
            problems.append("accepted qualification profile has mismatched binding")
            continue
        profile_candidates.append(profile)
    profile = profile_candidates[0] if len(profile_candidates) == 1 else None
    if profile is None or profile.get("verdict") != "ACCEPT":
        problems.append(
            "qualification requires exactly one retained, bound accepted profile"
        )
    cold = (
        (profile.get("cold_start_comparison") or {}).get("cold")
        if isinstance(profile, dict)
        else None
    )
    live_payloads = [
        item["payload"]
        for item in retained
        if item.get("domain") == acceptance.LIVE_BASELINE_DOMAIN
    ]
    observed_cold: dict[str, int] = {}
    if len(live_payloads) == 1:
        sysinfo = (live_payloads[0].get("raw") or {}).get("sysinfo") or {}
        try:
            observed_cold = {
                "total_free": int(str(sysinfo["total_free"]).strip()),
                "chip_free": int(str(sysinfo["chip_free"]).strip()),
                "fast_free": int(str(sysinfo["fast_free"]).strip()),
            }
        except (KeyError, TypeError, ValueError):
            pass
    if (
        observed_cold.get("total_free")
        != observed_cold.get("chip_free", 0) + observed_cold.get("fast_free", 0)
        or observed_cold != cold
    ):
        problems.append(
            "qualification cold profile does not match retained Stage 3 sysinfo"
        )
    problems.extend(
        acceptance._validate_current_live_baseline(
            run_id=run_id,
            baseline_payload=acceptance._baseline_evidence_payload(run_dir),
            store=store,
            records=records,
            identity=identity,
            sealed_admission=sealed_live,
            reclaim_baseline_free_bytes=(
                cold.get("total_free") if isinstance(cold, dict) else None
            ),
        )
    )
    return profile, retained, problems


def _write_target_config(
    path: Path,
    *,
    target: str,
    amigent: Path,
    qualified_admission: Path | None = None,
    objective: str = OBJECTIVE,
) -> dict[str, Any]:
    options: dict[str, Any] = {"amigent_src": str(amigent.resolve())}
    if qualified_admission is not None:
        options["qualified_environment_admission_path"] = str(
            qualified_admission.resolve()
        )
    workload_id = (
        ECHO_WORKLOAD_ID if objective == ECHO_OBJECTIVE else AVAIL_WORKLOAD_ID
    )
    config = {
        "adapter": "disposable_lifecycle",
        "target_id": workload_id,
        "registered_target": target,
        "adapter_options": options,
    }
    path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    return config


def _echo_application_definition(path: Path) -> None:
    """Refuse any application spec other than the admitted resident Echo definition."""
    try:
        spec = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"application spec is not the admitted Echo definition: {exc}") from exc
    execute = spec.get("execute") if isinstance(spec, dict) else None
    command = None
    op_name = None
    if isinstance(execute, list) and len(execute) == 1 and isinstance(execute[0], dict):
        command = execute[0].get("command")
        op_name = execute[0].get("op")
    if (
        not isinstance(spec, dict)
        or spec.get("id") != ADMITTED_ECHO_TEST_ID
        or op_name != "observe_application_lifecycle"
        or command != "Echo ATEST_ORACLE_OK"
    ):
        raise SystemExit(
            f"application spec {path} is not the admitted resident Echo definition "
            f"for {ECHO_OBJECTIVE}"
        )


def _resolve_application_spec(objective: str, application_spec: str | None) -> Path:
    if objective == ECHO_OBJECTIVE:
        path = Path(application_spec) if application_spec else DEFAULT_APPLICATION_SPEC[ECHO_OBJECTIVE]
        if not path.is_file():
            raise SystemExit(f"application spec not found: {path}")
        _echo_application_definition(path)
        return path
    if application_spec:
        path = Path(application_spec)
        if not path.is_file():
            raise SystemExit(f"application spec not found: {path}")
        return path
    default = DEFAULT_APPLICATION_SPEC.get(objective)
    if default is None or not default.is_file():
        raise SystemExit(f"no default application spec for objective {objective}")
    return default


def _cmd_inner(args: argparse.Namespace) -> int:
    from atestframework.adapt.application_ready_baseline import (
        build_qualification_evidence_record,
        build_qualified_environment_admission,
    )
    from atestframework.admit.disposable_registry import (
        DisposableTargetRegistry,
        inspect_registered_disposition,
        verify_live_session_target_admission,
    )
    from atestframework.qualification_profile import (
        PROFILE_ID,
        PROFILE_OPERATING_SYSTEM,
        PROFILE_ROUTE_ID,
    )

    env = consumer_env()
    inv = Path(args.invocation_dir)
    application_spec = _resolve_application_spec(
        args.objective, getattr(args, "application_spec", None)
    )
    registry = DisposableTargetRegistry()
    reg = registry.load(args.target)
    disposition = Path(reg.authoritative_disposition_dir)
    receipt = verify_live_session_target_admission(
        registry,
        machine_id=args.target,
        objective_id=args.objective,
        adapter_name="disposable_lifecycle",
        allow_active_self_lock=True,
    )
    before_ok, before_reason, before_disp = inspect_registered_disposition(
        reg, registry_root=registry.root, allow_active_self_lock=True
    )
    report: dict[str, Any] = {
        "disposition_before": before_disp.value,
        "disposition_before_admissible": before_ok,
        "disposition_before_reason": before_reason,
    }
    if before_disp.value in {"TAINTED", "RECOVERY_REQUIRED"} or not before_ok:
        report["halt_reason"] = "mandatory disposition hold before qualification"
        (inv / "inner-session-report.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )
        return 0

    if args.objective == ECHO_OBJECTIVE:
        try:
            qdoc = json.loads(Path(args.qualification_spec).read_text(encoding="utf-8"))
            q_execute = qdoc.get("execute") or [{}]
            q_plan = q_execute[0].get("plan") if q_execute else None
        except (OSError, ValueError, AttributeError, IndexError):
            q_plan = None
        if q_plan != PLAN:
            report["halt_reason"] = (
                f"qualification plan {q_plan!r} is not the admitted ADR-0015 plan {PLAN!r}"
            )
            (inv / "inner-session-report.json").write_text(
                json.dumps(report, indent=2) + "\n", encoding="utf-8"
            )
            return 0

    qualification_cfg = inv / "qualification-target.json"
    _write_target_config(
        qualification_cfg,
        target=args.target,
        amigent=Path(args.amigent),
        objective=args.objective,
    )
    q_proc = _run_atest(
        ["run", args.qualification_spec, "--target-config", str(qualification_cfg)],
        env=env,
    )
    q_result = _json_or_empty(q_proc.stdout)
    q_run_id = str(q_result.get("run_id") or "")
    profile, retained, qualification_problems = (
        _verified_qualification_handoff(
            disposition=disposition,
            run_id=q_run_id,
            reported_result=q_result,
            machine_id=reg.machine_id,
            session_id=receipt.session_id,
            objective_id=args.objective,
        )
        if q_run_id
        else (None, [], ["qualification run_id is missing"])
    )
    cold_provenance_path = (
        disposition
        / "runs"
        / q_run_id
        / "evidence"
        / "live_baseline_admission.json"
    )
    cold_provenance = (
        json.loads(cold_provenance_path.read_text(encoding="utf-8"))
        if cold_provenance_path.is_file()
        else None
    )
    after_q_ok, after_q_reason, after_q_disp = inspect_registered_disposition(
        reg, registry_root=registry.root, allow_active_self_lock=True
    )
    report["qualification"] = {
        "exit_code": q_proc.returncode,
        "stderr": q_proc.stderr.strip(),
        "result": q_result,
        "profile_assessment": profile,
        "retained_artefacts": retained,
        "evidence_problems": qualification_problems,
        "disposition_after": after_q_disp.value,
        "disposition_reason": after_q_reason,
    }
    qualified = (
        q_proc.returncode == 0
        and q_result.get("functional") == "PASS"
        and q_result.get("infrastructure") == "COMPLETED"
        and q_result.get("cleanup") == "CLEAN"
        and q_result.get("tainted") is False
        and isinstance(profile, dict)
        and profile.get("verdict") == "ACCEPT"
        and isinstance(cold_provenance, dict)
        and not qualification_problems
        and after_q_ok
        and after_q_disp.value == "CLEAN"
    )
    if not qualified:
        report["halt_reason"] = "qualification did not pass; application phase not contacted"
    else:
        evidence = build_qualification_evidence_record(
            evidence_id=f"{q_run_id}:qualification",
            profile_id=PROFILE_ID,
            initialisation=profile["initialisation"],
            qualification=profile["qualification"],
            framework_resources=profile["framework_resources"],
            run_id=q_run_id,
            objective_id=args.objective,
            target_id=reg.machine_id,
            operating_system=PROFILE_OPERATING_SYSTEM,
            route_id=PROFILE_ROUTE_ID,
            boot_id=receipt.session_id,
            session_id=receipt.session_id,
        )
        admission = build_qualified_environment_admission(
            qualification_evidence=evidence,
            cold_baseline=profile["cold_start_comparison"]["cold"],
            cold_baseline_provenance=cold_provenance,
            profile_id=PROFILE_ID,
        )
        admission_path = inv / "qualified-environment-admission.json"
        admission_path.write_text(
            json.dumps(admission, indent=2) + "\n", encoding="utf-8"
        )
        app_cfg = inv / "application-target.json"
        target_cfg = _write_target_config(
            app_cfg,
            target=args.target,
            amigent=Path(args.amigent),
            qualified_admission=admission_path,
            objective=args.objective,
        )
        app_proc = _run_atest(
            [
                "run",
                str(application_spec),
                "--target-config",
                str(app_cfg),
            ],
            env=env,
        )
        app_result = _json_or_empty(app_proc.stdout)
        app_run_id = str(app_result.get("run_id") or "")
        inspection, problems = (
            acceptance.inspect_run_evidence(
                disposition,
                app_run_id,
                machine_id=reg.machine_id,
                session_id=receipt.session_id,
                objective_id=args.objective,
            )
            if app_run_id
            else ({}, ["missing application run_id"])
        )
        after_app_ok, after_app_reason, after_app_disp = inspect_registered_disposition(
            reg, registry_root=registry.root, allow_active_self_lock=True
        )
        report["qualified_environment_admission"] = {
            "path": admission_path.name,
            "sha256": _sha256_file(admission_path),
            "profile_id": PROFILE_ID,
            "qualification_evidence_id": evidence["evidence_id"],
            "qualification_evidence_digest": evidence["content_digest"],
        }
        report["application"] = {
            "target_config": target_cfg,
            "exit_code": app_proc.returncode,
            "stderr": app_proc.stderr.strip(),
            "result": app_result,
            "evidence_inspection": inspection,
            "evidence_problems": problems,
            "disposition_after": after_app_disp.value,
            "disposition_after_admissible": after_app_ok,
            "disposition_reason": after_app_reason,
            "disposition_record_after": _read_record(disposition, reg.machine_id),
        }
    (inv / "inner-session-report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    return 0


def _preflight_template(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    required = {
        "schema",
        "objective_id",
        "registered_target",
        "endpoint_host",
        "endpoint_port",
        "authoritative_disposition_path",
        "permitted_capabilities",
        "permitted_execute_ops",
        "allowed_commands",
        "max_reclaim_tolerance_bytes",
    }
    echo_fields = {"qualification_commands", "admitted_qualification_plan"}
    if isinstance(value, dict) and value.get("objective_id") == ECHO_OBJECTIVE:
        required = required | echo_fields
    if not isinstance(value, dict) or set(value) != required:
        raise ValueError(f"preflight template fields must be exactly {sorted(required)}")
    if value["schema"] != "atestframework.qualified_live_target_template.v1":
        raise ValueError("preflight template schema is not admitted")
    if value["objective_id"] not in SUPPORTED_OBJECTIVES:
        raise ValueError(
            f"objective_id must be one of {sorted(SUPPORTED_OBJECTIVES)}"
        )
    if value["endpoint_host"] not in {"127.0.0.1", "::1", "localhost"}:
        raise ValueError("endpoint must be loopback")
    if not isinstance(value["endpoint_port"], int) or not 1 <= value["endpoint_port"] <= 65535:
        raise ValueError("endpoint_port must be an integer in 1..65535")
    required_capabilities = {
        "diag.environment_qualification",
        "lifecycle.application",
        "obs.amiga_dos_command",
        "sim.baseline",
        "sim.cleanup",
        "sim.filesystem",
    }
    if set(value["permitted_capabilities"]) != required_capabilities:
        raise ValueError("dry target template capabilities do not match")
    if set(value["permitted_execute_ops"]) != {
        "qualify_execution_environment",
        "observe_application_lifecycle",
    }:
        raise ValueError("dry target template execute operations do not match")
    expected_commands = _allowed_commands_for_objective(str(value["objective_id"]))
    if set(value["allowed_commands"]) != expected_commands:
        raise ValueError("dry target template commands do not match")
    if value["max_reclaim_tolerance_bytes"] != 64:
        raise ValueError("dry target template reclaim tolerance must be 64")
    if value["objective_id"] == ECHO_OBJECTIVE:
        if set(value["qualification_commands"]) != ECHO_QUALIFICATION_COMMANDS:
            raise ValueError("dry target template qualification commands do not match")
        if value["admitted_qualification_plan"] != PLAN:
            raise ValueError("dry target template qualification plan is not admitted")
        if "C:Avail" in set(value["allowed_commands"]):
            raise ValueError("C:Avail is not an Echo application command")
    return value


def _winuae_processes() -> list[dict[str, str]]:
    if os.name != "nt":
        return []
    proc = subprocess.run(
        ["tasklist", "/FO", "CSV", "/NH"],
        text=True,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            "tasklist failed while checking for conflicting WinUAE processes: "
            + (proc.stderr.strip() or f"exit {proc.returncode}")
        )
    rows = []
    for row in csv.reader(io.StringIO(proc.stdout)):
        if row and "winuae" in row[0].lower():
            rows.append({"image": row[0], "pid": row[1] if len(row) > 1 else ""})
    return rows


def verify_amigent_source(amigent: Path) -> tuple[bool, dict[str, str]]:
    """Verify both the source shape and the module location it imports."""
    amigent = amigent.resolve()
    amigent_init = amigent / "amigent" / "__init__.py"
    ok = amigent_init.is_file()
    imported = ""
    if ok:
        old_path = list(sys.path)
        previous = sys.modules.pop("amigent", None)
        try:
            sys.path.insert(0, str(amigent))
            module = importlib.import_module("amigent")
            imported = str(Path(module.__file__).resolve())
            imported_path = Path(imported)
            ok = imported_path == amigent_init.resolve() or amigent_init.resolve() in (
                imported_path.parents
            )
        except Exception as exc:  # noqa: BLE001
            ok = False
            imported = f"{type(exc).__name__}: {exc}"
        finally:
            sys.path[:] = old_path
            sys.modules.pop("amigent", None)
            if previous is not None:
                sys.modules["amigent"] = previous
    return ok, {"source": str(amigent), "module": imported}


def verify_amigent_host_dependencies(amigent: Path) -> tuple[bool, dict[str, Any]]:
    """Verify AmiGent's declared host dependencies and lifecycle helper imports.

    This runs entirely on the selected host interpreter. It imports every
    active dependency declared by AmiGent, checks its installed distribution
    and version constraint, then imports and initialises the concrete screen
    and channel helpers used by the disposable lifecycle adapter. No connect
    method is called.
    """
    amigent = amigent.resolve()
    package_dir = amigent / "amigent"
    project_file = amigent.parent / "pyproject.toml"
    detail: dict[str, Any] = {
        "interpreter": sys.executable,
        "source": str(amigent),
        "declaration": str(project_file),
        "declared_dependencies": [],
        "helper_imports": {},
        "helper_initialisation": {},
        "problems": [],
    }
    problems: list[str] = detail["problems"]
    try:
        project = tomllib.loads(project_file.read_text(encoding="utf-8"))
        declared = (project.get("project") or {}).get("dependencies")
    except (OSError, tomllib.TOMLDecodeError) as exc:
        declared = None
        problems.append(f"cannot read AmiGent dependency declaration: {exc}")
    if not isinstance(declared, list) or not declared:
        problems.append("AmiGent project.dependencies is missing or empty")
        declared = []

    try:
        from packaging.requirements import InvalidRequirement, Requirement
        from packaging.utils import canonicalize_name
    except Exception as exc:  # noqa: BLE001
        InvalidRequirement = ValueError  # type: ignore[assignment,misc]
        Requirement = None  # type: ignore[assignment,misc]
        canonicalize_name = None  # type: ignore[assignment]
        problems.append(f"requirement parser is unavailable: {exc}")

    package_map = packages_distributions()
    declared_names: set[str] = set()
    for raw in declared:
        row: dict[str, Any] = {"declaration": raw}
        detail["declared_dependencies"].append(row)
        if not isinstance(raw, str):
            row["passed"] = False
            row["error"] = "dependency declaration is not a string"
            problems.append(row["error"])
            continue
        if Requirement is None or canonicalize_name is None:
            row["passed"] = False
            row["error"] = "requirement parser is unavailable"
            continue
        try:
            requirement = Requirement(raw)
        except InvalidRequirement as exc:
            row["passed"] = False
            row["error"] = f"invalid requirement: {exc}"
            problems.append(f"{raw}: {row['error']}")
            continue
        if requirement.marker is not None and not requirement.marker.evaluate():
            row.update(name=requirement.name, skipped_by_marker=True, passed=True)
            continue
        canonical = canonicalize_name(requirement.name)
        declared_names.add(canonical)
        row.update(name=requirement.name, specifier=str(requirement.specifier))
        try:
            dist = distribution(requirement.name)
        except PackageNotFoundError:
            row["passed"] = False
            row["error"] = "distribution is not installed"
            problems.append(f"{requirement.name}: distribution is not installed")
            continue
        installed = dist.version
        distribution_location = Path(dist.locate_file("")).resolve()
        top_levels = sorted(
            name
            for name, distributions in package_map.items()
            if any(canonicalize_name(item) == canonical for item in distributions)
        )
        imported_locations: dict[str, str] = {}
        import_errors: dict[str, str] = {}
        location_ok = True
        for top_level in top_levels:
            try:
                module = importlib.import_module(top_level)
                module_path = (
                    Path(str(module.__file__)).resolve()
                    if getattr(module, "__file__", None)
                    else None
                )
                imported_locations[top_level] = str(module_path or "")
                if module_path is None or (
                    module_path != distribution_location
                    and distribution_location not in module_path.parents
                ):
                    location_ok = False
            except Exception as exc:  # noqa: BLE001
                import_errors[top_level] = f"{type(exc).__name__}: {exc}"
        version_ok = not requirement.specifier or requirement.specifier.contains(
            installed, prereleases=True
        )
        row.update(
            installed_version=installed,
            distribution_location=str(distribution_location),
            top_level_packages=top_levels,
            imported_locations=imported_locations,
            import_errors=import_errors,
            import_locations_match_distribution=location_ok,
            version_satisfies_declaration=version_ok,
        )
        row["passed"] = bool(
            top_levels and not import_errors and location_ok and version_ok
        )
        if not row["passed"]:
            problems.append(
                f"{requirement.name}: installed package does not satisfy its declaration"
            )
    for required in ("mcp", "pillow", "capstone"):
        if required not in declared_names:
            problems.append(f"AmiGent does not declare required dependency {required}")

    old_path = list(sys.path)
    previous_modules = {
        name: module
        for name, module in list(sys.modules.items())
        if name == "amigent" or name.startswith("amigent.")
    }
    for name in previous_modules:
        sys.modules.pop(name, None)
    try:
        sys.path.insert(0, str(amigent))
        imported_helpers: dict[str, Any] = {}
        for name in AMIGENT_LIFECYCLE_HELPER_IMPORTS:
            try:
                module = importlib.import_module(name)
                imported_helpers[name] = module
                module_path = Path(str(module.__file__)).resolve()
                detail["helper_imports"][name] = str(module_path)
                if package_dir.resolve() not in module_path.parents:
                    problems.append(
                        f"{name} imported from outside configured AmiGent source"
                    )
            except Exception as exc:  # noqa: BLE001
                detail["helper_imports"][name] = f"{type(exc).__name__}: {exc}"
                problems.append(f"{name} import failed: {exc}")
        if len(imported_helpers) == len(AMIGENT_LIFECYCLE_HELPER_IMPORTS):
            try:
                from PIL import Image

                pictures = imported_helpers["amigent.pictures"]
                screentext = imported_helpers["amigent.screentext"]
                screen_type = imported_helpers["amigent.amigentd"].Amigentd
                channel_type = imported_helpers["amigent.channel"].AmigaChannel
                screen = screen_type(
                    "offline-preflight.invalid", 1, timeout=0.01, key="offline"
                )
                channel = channel_type(
                    "offline-preflight.invalid",
                    1,
                    timeout=0.01,
                    key="offline",
                    address="127.0.0.1",
                )
                png = pictures.png(Image.new("RGB", (2, 2)))
                rendered = screentext.render(
                    screentext.parse(""), "", "", None, False
                )
                detail["helper_initialisation"] = {
                    "screen_type": type(screen).__name__,
                    "channel_type": type(channel).__name__,
                    "picture_png_signature": png[:8].hex(),
                    "screen_text_rendered": isinstance(rendered, str),
                    "network_contact": False,
                }
            except Exception as exc:  # noqa: BLE001
                problems.append(
                    f"AmiGent lifecycle helper initialisation failed: {exc}"
                )
    finally:
        sys.path[:] = old_path
        for name in list(sys.modules):
            if name == "amigent" or name.startswith("amigent."):
                sys.modules.pop(name, None)
        sys.modules.update(previous_modules)
    return not problems, detail


def verify_wheel_matches_workspace_source(wheel: Path) -> tuple[bool, dict[str, Any]]:
    """Compare every versioned package source file with the supplied wheel."""
    source_root = Path(__file__).resolve().parents[2] / "src" / "atestframework"
    missing: list[str] = []
    mismatched: list[str] = []
    source_members: set[str] = set()
    checked = 0
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
        for source in sorted(source_root.rglob("*")):
            if (
                not source.is_file()
                or "__pycache__" in source.parts
                or source.suffix in {".pyc", ".pyo"}
            ):
                continue
            relative = source.relative_to(source_root).as_posix()
            member = f"atestframework/{relative}"
            source_members.add(member)
            if member not in names:
                missing.append(relative)
                continue
            checked += 1
            if archive.read(member) != source.read_bytes():
                mismatched.append(relative)
        wheel_members = {
            name
            for name in names
            if name.startswith("atestframework/")
            and not name.endswith("/")
            and "__pycache__" not in name
            and not name.endswith((".pyc", ".pyo"))
        }
        data_package_files = sorted(
            name
            for name in names
            if ".data/" in name
            and (
                "/purelib/atestframework/" in name
                or "/platlib/atestframework/" in name
            )
        )
    extra = sorted(wheel_members - source_members)
    detail = {
        "source_root": str(source_root),
        "files_compared": checked,
        "missing_from_wheel": missing,
        "content_mismatches": mismatched,
        "extra_wheel_package_files": extra,
        "wheel_data_package_files": data_package_files,
    }
    return (
        checked > 0
        and not missing
        and not mismatched
        and not extra
        and not data_package_files
    ), detail


def verify_source_revision(expected_commit: str | None) -> tuple[bool, dict[str, Any]]:
    """Bind live preflight to a clean 40-hex repository revision."""
    if expected_commit is None:
        return True, {"mode": "dry_workspace", "expected_commit": None}
    expected = expected_commit.strip().lower()
    valid = len(expected) == 40 and all(ch in "0123456789abcdef" for ch in expected)
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=WORKSPACE_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    status = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all"],
        cwd=WORKSPACE_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    actual = head.stdout.strip().lower()
    clean = status.returncode == 0 and not status.stdout.strip()
    detail = {
        "expected_commit": expected,
        "head_commit": actual,
        "tracked_worktree_clean": clean,
    }
    return bool(valid and head.returncode == 0 and actual == expected and clean), detail


def run_preflight(
    *,
    wheel: Path,
    amigent: Path,
    out: Path,
    target: str | None,
    template: Path | None,
    objective: str = OBJECTIVE,
    expected_commit: str | None = None,
    application_spec: str | None = None,
) -> dict[str, Any]:
    """Run host-only checks and write one invocation JSON; never launch an emulator."""
    from atestframework.admit.host_authority import load_host_authority
    from atestframework.admit.disposable_registry import DisposableTargetRegistry
    from atestframework.admit.registered_binding import enforce_objective_grant_scope
    from atestframework.model.load import load_test_file
    from atestframework.session import _platform as session_plat

    if objective not in SUPPORTED_OBJECTIVES:
        raise SystemExit(
            f"objective must be one of {sorted(SUPPORTED_OBJECTIVES)}"
        )
    if target and not expected_commit:
        raise SystemExit("registered-target preflight requires --expected-commit")
    if out.exists():
        raise SystemExit(f"refusing to overwrite preflight result {out}")
    resolved_application_spec = _resolve_application_spec(objective, application_spec)
    checks: list[dict[str, Any]] = []
    install, problems = verify_non_editable_dev_wheel_install(wheel.resolve())
    _check(checks, "installed_package_provenance", not problems, problems or install)
    wheel_source_ok, wheel_source_detail = verify_wheel_matches_workspace_source(
        wheel.resolve()
    )
    revision_ok, revision_detail = verify_source_revision(expected_commit)
    _check(
        checks,
        "source_revision_and_wheel_content",
        wheel_source_ok and revision_ok,
        {"revision": revision_detail, "wheel_source": wheel_source_detail},
    )

    imports: dict[str, str] = {}
    import_ok = True
    # See REQUIRED_PREFLIGHT_IMPORTS. Missing Pillow tainted
    # amigaos31-a4000-qualified-1 during screen capture before this check.
    for name in REQUIRED_PREFLIGHT_IMPORTS:
        try:
            module = importlib.import_module(name)
            imports[name] = str(getattr(module, "__file__", ""))
        except Exception as exc:  # noqa: BLE001
            import_ok = False
            imports[name] = f"{type(exc).__name__}: {exc}"
    _check(checks, "required_imports", import_ok, imports)

    amigent_ok, amigent_detail = verify_amigent_source(amigent)
    _check(
        checks,
        "amigent_source_and_import_location",
        amigent_ok,
        amigent_detail,
    )
    dependencies_ok, dependencies_detail = verify_amigent_host_dependencies(amigent)
    _check(
        checks,
        "amigent_dependency_contract_and_helpers",
        dependencies_ok,
        dependencies_detail,
    )

    authority = None
    try:
        authority = load_host_authority()
        authority_detail: Any = {
            "anchor_present": True,
            "registry_root_present": bool(authority.registry_root),
            "protected_target_count": len(authority.protected_targets),
        }
    except Exception as exc:  # noqa: BLE001
        authority_detail = f"{type(exc).__name__}: {exc}"
    _check(checks, "host_admission_authority_present", authority is not None, authority_detail)

    selected: dict[str, Any] = {}
    port = None
    registry = None
    reg = None
    config_ok = False
    scope_ok = False
    outside_ok = False
    if target:
        try:
            registry = DisposableTargetRegistry()
            reg = registry.load(target)
            selected = {
                "machine_id": reg.machine_id,
                "endpoint_host": reg.endpoint_host,
                "endpoint_port": reg.endpoint_port,
                "authoritative_disposition_path": reg.authoritative_disposition_dir,
            }
            port = reg.endpoint_port
            application_spec = resolved_application_spec
            config_ok = objective in SUPPORTED_OBJECTIVES
            grant = reg.find_objective_grant(objective)
            selected["objective_grant"] = {
                "objective_id": grant.objective_id,
                "permitted_capabilities": list(grant.permitted_capabilities),
                "permitted_execute_ops": list(grant.permitted_execute_ops),
                "allowed_commands": list(grant.allowed_commands),
                "qualification_commands": list(grant.qualification_commands),
                "admitted_qualification_plan": grant.admitted_qualification_plan,
                "max_reclaim_tolerance_bytes": grant.max_reclaim_tolerance_bytes,
            }
            q_spec = json.loads(
                (SPECS / "environment_qualification.json").read_text(encoding="utf-8")
            )
            q_spec["execute"][0]["plan"] = PLAN
            q_path = out.parent / f".{out.name}.qualification-probe.json"
            q_path.parent.mkdir(parents=True, exist_ok=True)
            q_path.write_text(json.dumps(q_spec), encoding="utf-8")
            expected_commands = _allowed_commands_for_objective(objective)
            try:
                enforce_objective_grant_scope(
                    reg,
                    grant,
                    load_test_file(q_path),
                    adapter_name="disposable_lifecycle",
                )
                enforce_objective_grant_scope(
                    reg,
                    grant,
                    load_test_file(application_spec),
                    adapter_name="disposable_lifecycle",
                )
                scope_ok = (
                    set(grant.permitted_capabilities)
                    == {
                        "diag.environment_qualification",
                        "lifecycle.application",
                        "obs.amiga_dos_command",
                        "sim.baseline",
                        "sim.cleanup",
                        "sim.filesystem",
                    }
                    and set(grant.permitted_execute_ops)
                    == {
                        "qualify_execution_environment",
                        "observe_application_lifecycle",
                    }
                    and set(grant.allowed_commands) == expected_commands
                    and grant.max_reclaim_tolerance_bytes == 64
                    and (
                        objective not in MULTI_OBJECTIVES
                        or set(grant.permitted_prepare_ops) == {"mkdir", "write"}
                    )
                    and (
                        objective != MULTI_OBJECTIVE_R3_COPY
                        or "C:Sort" not in " ".join(grant.allowed_commands)
                    )
                    and (
                        objective != ECHO_OBJECTIVE
                        or (
                            set(grant.permitted_prepare_ops) == {"mkdir"}
                            and set(grant.allowed_commands) == ECHO_ALLOWED_COMMANDS
                            and set(grant.qualification_commands)
                            == ECHO_QUALIFICATION_COMMANDS
                            and grant.admitted_qualification_plan == PLAN
                            and "C:Avail" not in set(grant.allowed_commands)
                            and "C:Sort" not in " ".join(grant.allowed_commands)
                            and "C:Copy" not in " ".join(grant.allowed_commands)
                            and "C:Echo ATEST_ORACLE_OK" not in set(
                                grant.allowed_commands
                            )
                        )
                    )
                )
            finally:
                q_path.unlink(missing_ok=True)
            probe_cfg = out.parent / f".{out.name}.probe-target.json"
            _write_target_config(
                probe_cfg, target=target, amigent=amigent, objective=objective
            )
            probe = _run_atest(
                [
                    "run",
                    str(application_spec),
                    "--target-config",
                    str(probe_cfg),
                ],
                env=outside_session_probe_env(consumer_env(), objective),
            )
            outside_detail = probe_reached_session_gate(probe)
            outside_ok = bool(outside_detail["refused_at_session_gate_before_contact"])
            probe_cfg.unlink(missing_ok=True)
        except Exception as exc:  # noqa: BLE001
            selected["error"] = f"{type(exc).__name__}: {exc}"
            outside_detail = selected["error"]
    elif template:
        try:
            selected = _preflight_template(template)
            port = selected["endpoint_port"]
            config_ok = True
            expected_commands = _allowed_commands_for_objective(objective)
            scope_ok = (
                objective in SUPPORTED_OBJECTIVES
                and selected["objective_id"] == objective
                and set(selected["permitted_capabilities"])
                == {
                    "diag.environment_qualification",
                    "lifecycle.application",
                    "obs.amiga_dos_command",
                    "sim.baseline",
                    "sim.cleanup",
                    "sim.filesystem",
                }
                and set(selected["permitted_execute_ops"])
                == {
                    "qualify_execution_environment",
                    "observe_application_lifecycle",
                }
                and set(selected["allowed_commands"]) == expected_commands
                and selected["max_reclaim_tolerance_bytes"] == 64
                and (
                    objective != MULTI_OBJECTIVE_R3_COPY
                    or "C:Sort" not in " ".join(selected["allowed_commands"])
                )
                and (
                    objective != ECHO_OBJECTIVE
                    or (
                        set(selected["qualification_commands"])
                        == ECHO_QUALIFICATION_COMMANDS
                        and selected["admitted_qualification_plan"] == PLAN
                        and "C:Avail" not in set(selected["allowed_commands"])
                    )
                )
            )
            outside_detail = "pending real registered target; harness refusal logic unit-tested"
            outside_ok = True
        except Exception as exc:  # noqa: BLE001
            selected = {"error": f"{type(exc).__name__}: {exc}"}
            outside_detail = selected["error"]
    else:
        raise SystemExit("preflight requires --target or --dry-target-template")
    _check(checks, "target_configuration_shape", config_ok, selected)
    _check(checks, "objective_scope_and_permitted_operations", scope_ok, selected)
    _check(checks, "outside_session_refusal", outside_ok, outside_detail)

    disposition_path = Path(str(selected.get("authoritative_disposition_path") or ""))
    writable = False
    if str(disposition_path):
        parent = disposition_path if disposition_path.exists() else disposition_path.parent
        while not parent.exists() and parent != parent.parent:
            parent = parent.parent
        writable = parent.is_dir() and os.access(parent, os.W_OK)
    _check(
        checks,
        "authoritative_disposition_path_writable",
        writable,
        str(disposition_path),
    )

    host_capability = (
        sys.executable
        and (HERE / "qualified_application_lifecycle.py").is_file()
        and resolved_application_spec.is_file()
    )
    _check(
        checks,
        "host_execution_capability",
        bool(host_capability),
        {"python": sys.executable, "platform": sys.platform},
    )
    process_check_error = ""
    try:
        process_conflicts = _winuae_processes()
    except Exception as exc:  # noqa: BLE001
        process_conflicts = []
        process_check_error = f"{type(exc).__name__}: {exc}"
    view = session_plat.listener_view(int(port)) if port else None
    no_conflict = (
        not process_check_error
        and not process_conflicts
        and view is not None
        and view.complete
        and view.listener_count == 0
    )
    _check(
        checks,
        "no_conflicting_emulator_or_listener",
        no_conflict,
        {
            "winuae_processes": process_conflicts,
            "process_check_error": process_check_error,
            "endpoint_port": port,
            "listener_complete": getattr(view, "complete", False),
            "listener_count": getattr(view, "listener_count", None),
            "listener_pids": sorted(getattr(view, "pids", ())),
        },
    )
    _check(
        checks,
        "harness_arguments",
        objective in SUPPORTED_OBJECTIVES
        and PLAN == "Q-amigaos31-a4000-workbench-newshell",
        {
            "objective": objective,
            "plan": PLAN,
            "application_spec": str(resolved_application_spec),
        },
    )
    report = {
        "schema": PREFLIGHT_SCHEMA,
        "recorded_at": _utc_now(),
        "interpreter": sys.executable,
        "objective_id": objective,
        "plan": PLAN,
        "application_spec": str(resolved_application_spec),
        "expected_git_commit": expected_commit,
        "target_mode": "registered" if target else "dry_template",
        "installation": install,
        "selected_target": selected,
        "checks": checks,
        "ready": all(item["passed"] for item in checks),
        "live_launch_ready": bool(target) and all(item["passed"] for item in checks),
        "emulator_launched": False,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(report, indent=2) + "\n")
    return report


def _cmd_preflight(args: argparse.Namespace) -> int:
    report = run_preflight(
        wheel=Path(args.wheel),
        amigent=Path(args.amigent),
        out=Path(args.out),
        target=args.target,
        template=Path(args.dry_target_template) if args.dry_target_template else None,
        objective=args.objective,
        expected_commit=args.expected_commit,
        application_spec=getattr(args, "application_spec", None),
    )
    if args.sanitised_copy:
        source = Path(args.out)
        replacements = {
            str(Path.cwd().resolve()): "<WORKSPACE>",
            str(Path(args.amigent).resolve()): "<AMIGENT_SRC>",
            str(Path(args.wheel).resolve()): "<WHEEL>",
            str(Path(sys.prefix).resolve()): "<CONSUMER_VENV>",
        }

        def sanitise(value: Any) -> Any:
            if isinstance(value, dict):
                return {key: sanitise(item) for key, item in value.items()}
            if isinstance(value, list):
                return [sanitise(item) for item in value]
            if isinstance(value, str):
                out = value
                for actual, replacement in replacements.items():
                    out = out.replace(actual, replacement).replace(
                        actual.replace("\\", "/"), replacement
                    )
                return out
            return value

        public = sanitise(report)
        public["sanitised_repository_copy"] = True
        public["source_report_sha256"] = _sha256_file(source)
        public_path = Path(args.sanitised_copy)
        public_path.parent.mkdir(parents=True, exist_ok=True)
        with public_path.open("x", encoding="utf-8") as handle:
            handle.write(json.dumps(public, indent=2) + "\n")
    print(json.dumps({"preflight": args.out, "ready": report["ready"]}, indent=2))
    return 0 if report["ready"] else 1


def _require_live_preflight(
    path: Path,
    *,
    wheel: Path,
    target: str,
    objective: str,
    expected_commit: str,
    amigent: Path,
) -> dict[str, Any]:
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"live preflight report is unavailable or invalid: {exc}") from exc
    install = report.get("installation") or {}
    selected = report.get("selected_target") or {}
    checks = report.get("checks")
    check_by_name = {
        str(item.get("check")): item
        for item in checks or []
        if isinstance(item, dict)
    }
    required_checks = {
        "installed_package_provenance",
        "source_revision_and_wheel_content",
        "required_imports",
        "amigent_source_and_import_location",
        "amigent_dependency_contract_and_helpers",
        "host_admission_authority_present",
        "target_configuration_shape",
        "objective_scope_and_permitted_operations",
        "outside_session_refusal",
        "authoritative_disposition_path_writable",
        "host_execution_capability",
        "no_conflicting_emulator_or_listener",
        "harness_arguments",
    }
    expected_wheel_sha = _sha256_file(wheel)
    failures: list[str] = []
    if report.get("schema") != PREFLIGHT_SCHEMA:
        failures.append("schema")
    if report.get("target_mode") != "registered":
        failures.append("target_mode")
    if report.get("ready") is not True or report.get("live_launch_ready") is not True:
        failures.append("readiness")
    if (
        report.get("objective_id") not in SUPPORTED_OBJECTIVES
        or objective not in SUPPORTED_OBJECTIVES
        or report.get("objective_id") != objective
    ):
        failures.append("objective")
    if report.get("plan") != PLAN:
        failures.append("plan")
    if report.get("expected_git_commit") != expected_commit:
        failures.append("expected_git_commit")
    if Path(str(report.get("interpreter") or "")).resolve() != Path(sys.executable).resolve():
        failures.append("interpreter")
    if selected.get("machine_id") != target:
        failures.append("registered_target")
    if install.get("wheel_sha256") != expected_wheel_sha:
        failures.append("wheel_sha256")
    if Path(str(install.get("wheel_path") or "")).resolve() != wheel.resolve():
        failures.append("wheel_path")
    if (
        len(checks or []) != len(required_checks)
        or set(check_by_name) != required_checks
        or not all(
        isinstance(item, dict) and item.get("passed") is True for item in checks
        )
    ):
        failures.append("checks")
    amigent_detail = (
        check_by_name.get("amigent_source_and_import_location", {}).get("detail")
        or {}
    )
    if Path(str(amigent_detail.get("source") or "")).resolve() != amigent.resolve():
        failures.append("amigent_source")
    if failures:
        raise SystemExit(
            "live preflight does not authorise this invocation: "
            + ", ".join(sorted(set(failures)))
        )
    return report


def _qualified_followup_check(
    *,
    registry,
    registration,
    objective_id: str,
    application: dict[str, Any],
    env: dict[str, str],
) -> dict[str, Any]:
    """Host-side follow-up after a qualified application run.

    CLEAN outcomes need no further check under qualified scope. TAINTED outcomes
    require an independent authoritative disposition read and a host-side
    admission refusal that cannot contact the target, open another session, or
    transmit another target command.
    """
    from atestframework.admit.disposable_registry import inspect_registered_disposition

    disposition_after = application.get("disposition_after")
    if disposition_after != "TAINTED":
        return {"mode": "qualified_scope_no_followup"}

    record = application.get("disposition_record_after") or {}
    app_result = application.get("result") or {}
    run_id = str(app_result.get("run_id") or "")
    ok, reason, disp = inspect_registered_disposition(
        registration,
        registry_root=registry.root,
        allow_active_self_lock=True,
    )
    # Host-side only: verify-prelaunch never starts an emulator or opens a
    # managed session, and therefore cannot contact the target.
    prelaunch_cmd = [
        sys.executable,
        "-m",
        "atestframework.session.cli",
        "verify-prelaunch",
        "--target",
        registration.machine_id,
        "--objective",
        objective_id,
        "--registry-dir",
        str(registry.root),
    ]
    prelaunch = subprocess.run(
        prelaunch_cmd,
        env=env,
        text=True,
        capture_output=True,
    )
    prelaunch_payload = _json_or_empty(prelaunch.stdout)
    prelaunch_reason = str(
        prelaunch_payload.get("reason") or prelaunch.stderr.strip() or ""
    )
    refused = (
        prelaunch.returncode != 0
        and prelaunch_payload.get("status") == "refused"
        and bool(prelaunch_reason)
    )
    refusal_messages = [reason]
    if prelaunch_reason:
        refusal_messages.append(prelaunch_reason)
    return {
        "mode": "post_taint_prerequisite_blocked_check",
        "exit_code": prelaunch.returncode,
        "result": {
            # Only an actual host-side refusal may claim PREREQUISITE_BLOCKED.
            # Successful or malformed admission responses remain incomplete.
            "infrastructure": (
                "PREREQUISITE_BLOCKED" if refused else "ADMISSION_CHECK_INCOMPLETE"
            ),
            "functional": "NOT_EXECUTED",
            "messages": [m for m in refusal_messages if m],
        },
        "disposition_after": disp.value,
        "disposition_reason": reason,
        "disposition_admissible": ok,
        "bound_run_id": run_id,
        "bound_taint_run_id": record.get("taint_run_id"),
        "bound_target_id": registration.machine_id,
        "prelaunch": {
            "exit_code": prelaunch.returncode,
            "stdout": prelaunch.stdout.strip(),
            "stderr": prelaunch.stderr.strip(),
            "payload": prelaunch_payload,
            "refused": refused,
            "command": prelaunch_cmd,
        },
    }


def _cmd_run(args: argparse.Namespace) -> int:
    summary_path = Path(args.summary)
    if summary_path.exists():
        raise SystemExit(f"refusing to overwrite existing summary {summary_path}")
    wheel = Path(args.wheel).resolve()
    if args.objective not in SUPPORTED_OBJECTIVES:
        raise SystemExit(
            f"qualified lifecycle run objective must be one of "
            f"{sorted(SUPPORTED_OBJECTIVES)}"
        )
    application_spec = _resolve_application_spec(
        args.objective, getattr(args, "application_spec", None)
    )
    revision_ok, revision_detail = verify_source_revision(args.expected_commit)
    wheel_source_ok, wheel_source_detail = verify_wheel_matches_workspace_source(wheel)
    if not revision_ok or not wheel_source_ok:
        raise SystemExit(
            "qualified lifecycle source/wheel verification failed: "
            f"revision={revision_detail}, wheel_source={wheel_source_detail}"
        )
    installation, problems = verify_non_editable_dev_wheel_install(wheel)
    if problems:
        raise SystemExit(f"consumer wheel verification failed: {problems}")
    amigent_ok, amigent_detail = verify_amigent_source(Path(args.amigent))
    if not amigent_ok:
        raise SystemExit(f"AmiGent source verification failed: {amigent_detail}")
    preflight = _require_live_preflight(
        Path(args.preflight),
        wheel=wheel,
        target=args.target,
        objective=args.objective,
        expected_commit=args.expected_commit,
        amigent=Path(args.amigent),
    )
    try:
        conflicts = _winuae_processes()
    except Exception as exc:  # noqa: BLE001
        raise SystemExit(f"cannot verify absence of conflicting WinUAE: {exc}") from exc
    if conflicts:
        raise SystemExit(
            f"refusing launch while unrelated WinUAE processes exist: {conflicts}"
        )

    from atestframework.admit.disposable_registry import DisposableTargetRegistry
    from atestframework.session import _platform as session_plat

    registry = DisposableTargetRegistry()
    reg = registry.load(args.target)
    inv = summary_path.resolve().parent / "invocations" / uuid.uuid4().hex
    inv.mkdir(parents=True, exist_ok=False)
    qualification_spec = write_plan_spec(PLAN, inv)
    before = protected_digests(registry, list(args.protected))
    missing_protected = sorted(
        machine_id for machine_id, digest in before.items() if not digest
    )
    if missing_protected:
        raise SystemExit(
            "protected target records are missing or unreadable: "
            + ", ".join(missing_protected)
        )
    probe_cfg = inv / "probe-target.json"
    _write_target_config(
        probe_cfg,
        target=args.target,
        amigent=Path(args.amigent),
        objective=args.objective,
    )
    env = consumer_env()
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
    probe_env = outside_session_probe_env(env, args.objective)
    q_probe = probe_reached_session_gate(
        _run_atest(
            ["run", str(qualification_spec), "--target-config", str(probe_cfg)],
            env=probe_env,
        )
    )
    app_probe_proc = _run_atest(
        [
            "run",
            str(application_spec),
            "--target-config",
            str(probe_cfg),
        ],
        env=probe_env,
    )
    app_probe = probe_reached_session_gate(app_probe_proc)
    pre_view = session_plat.listener_view(reg.endpoint_port)
    launch_ok = (
        prelaunch.returncode == 0
        and q_probe["refused_at_session_gate_before_contact"]
        and app_probe["refused_at_session_gate_before_contact"]
        and pre_view.complete
        and pre_view.listener_count == 0
    )
    summary: dict[str, Any] = {
        "schema": SCHEMA,
        "recorded_at": _utc_now(),
        "expected_git_commit": args.expected_commit,
        "objective_id": args.objective,
        "plan": PLAN,
        "profile_id": "amigaos31-a4000-disposable-workbench-newshell-avail",
        "qualified_environment_scope": True,
        "installation": installation,
        "preflight": {
            "path": str(Path(args.preflight).resolve()),
            "sha256": _sha256_file(Path(args.preflight)),
            "schema": preflight.get("schema"),
            "live_launch_ready": preflight.get("live_launch_ready"),
        },
        "registered_target": {
            "machine_id": reg.machine_id,
            "endpoint": f"{reg.endpoint_host}:{reg.endpoint_port}",
            "authoritative_disposition_dir": reg.authoritative_disposition_dir,
            "provenance": reg.provenance.to_dict(),
        },
        "prelaunch_negatives": {
            "outside_managed_session_attempt": app_probe_proc
            and {
                **_json_or_empty(app_probe_proc.stdout),
                "exit_code": app_probe_proc.returncode,
                "stderr": app_probe_proc.stderr.strip(),
            },
            "qualification_outside_session_probe": q_probe,
            "application_outside_session_probe": app_probe,
        },
        "protected_records_before": before,
    }
    if not launch_ok:
        summary.update(launched=False, stop_reason="prelaunch checks failed")
    else:
        envelope_path = inv / "session-envelope.json"
        proc = subprocess.run(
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
                "--objective",
                args.objective,
                "--amigent",
                str(Path(args.amigent).resolve()),
                "--invocation-dir",
                str(inv),
                "--qualification-spec",
                str(qualification_spec),
                "--application-spec",
                str(application_spec),
            ],
            env=env,
            text=True,
            capture_output=True,
        )
        envelope = (
            json.loads(envelope_path.read_text(encoding="utf-8"))
            if envelope_path.is_file()
            else _json_or_empty(proc.stdout)
        )
        inner_path = inv / "inner-session-report.json"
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
            "cli_exit_code": proc.returncode,
            "status": envelope.get("status"),
            "session_id": envelope.get("session_id"),
            "process_verification": envelope.get("process_verification"),
            "teardown": teardown,
            "post_check_endpoint_free": endpoint_free,
            "teardown_verified": bool(teardown.get("verified")) and endpoint_free,
        }
        summary["qualified_execution"] = inner
        profile = (inner.get("qualification") or {}).get("profile_assessment") or {}
        app = inner.get("application") or {}
        sealed_path = (
            Path(reg.authoritative_disposition_dir)
            / "runs"
            / str((app.get("result") or {}).get("run_id") or "")
            / "evidence"
            / "application_ready_baseline_admission.json"
        )
        sealed = (
            json.loads(sealed_path.read_text(encoding="utf-8"))
            if sealed_path.is_file()
            else {}
        )
        summary["result_sections"] = {
            "cold_start_comparison": profile.get("cold_start_comparison")
            or {"verdict": "NOT_EXECUTED", "independent": True},
            "initialisation_accounting": profile.get("initialisation")
            or {"verdict": "NOT_EXECUTED"},
            "qualification": profile.get("qualification")
            or {"verdict": "NOT_EXECUTED"},
            "application_ready_baseline": sealed
            or {"verdict": "NOT_ESTABLISHED"},
            "application": app.get("result") or {"functional": "NOT_EXECUTED"},
            "disposition_and_teardown": {
                "disposition": app.get("disposition_after")
                or (inner.get("qualification") or {}).get("disposition_after"),
                "teardown_verified": summary["managed_session"]["teardown_verified"],
            },
        }
        summary["cold_start_result_remains_independent"] = True
        summary["historical_cold_start_failure_overwritten"] = False
        summary["genuine_execution"] = {
            "positive_run_result": app.get("result") or {},
            "evidence_inspection": app.get("evidence_inspection") or {},
            "evidence_problems": app.get("evidence_problems") or [],
            "disposition_before_primary": (
                inner.get("qualification") or {}
            ).get("disposition_after"),
            "disposition_after_primary": app.get("disposition_after"),
            "disposition_record_after_primary": app.get("disposition_record_after"),
            "followup_check": _qualified_followup_check(
                registry=registry,
                registration=reg,
                objective_id=args.objective,
                application=app,
                env=env,
            ),
        }
    summary["protected_records_after"] = protected_digests(
        registry, list(args.protected)
    )
    summary["protected_records_unchanged"] = (
        summary["protected_records_after"] == before
    )
    summary["held_target_preserved"] = summary["protected_records_unchanged"]
    summary["invocation_dir"] = inv.name
    verdict = acceptance.assess(summary)
    summary["acceptance"] = verdict
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    with summary_path.open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(summary, indent=2) + "\n")
    print(
        json.dumps(
            {
                "summary": str(summary_path),
                "verdict": verdict["verdict"],
                "teardown_verified": (
                    summary.get("managed_session") or {}
                ).get("teardown_verified"),
            },
            indent=2,
        )
    )
    return int(verdict["exit_code"])


def main(argv: list[str] | None = None) -> int:
    values = list(sys.argv[1:] if argv is None else argv)
    if values and values[0] == "_inner":
        parser = argparse.ArgumentParser()
        parser.add_argument("_mode")
        parser.add_argument("--target", required=True)
        parser.add_argument("--objective", required=True)
        parser.add_argument("--amigent", required=True)
        parser.add_argument("--invocation-dir", required=True)
        parser.add_argument("--qualification-spec", required=True)
        parser.add_argument("--application-spec")
        return _cmd_inner(parser.parse_args(values))
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    pre = sub.add_parser("preflight")
    pre.add_argument("--wheel", required=True)
    pre.add_argument("--amigent", required=True)
    choice = pre.add_mutually_exclusive_group(required=True)
    choice.add_argument("--target")
    choice.add_argument("--dry-target-template")
    pre.add_argument("--objective", default=OBJECTIVE)
    pre.add_argument("--application-spec")
    pre.add_argument(
        "--expected-commit",
        help="Required for registered-target preflight; exact clean 40-hex HEAD",
    )
    pre.add_argument("--out", required=True)
    pre.add_argument(
        "--sanitised-copy",
        help="Optional write-once repository-safe copy of the preflight JSON",
    )
    run = sub.add_parser("run")
    run.add_argument("--wheel", required=True)
    run.add_argument("--expected-commit", required=True)
    run.add_argument("--preflight", required=True)
    run.add_argument("--target", required=True)
    run.add_argument("--objective", default=OBJECTIVE)
    run.add_argument("--application-spec")
    run.add_argument("--amigent", required=True)
    run.add_argument("--summary", required=True)
    run.add_argument("--protected", action="append", required=True)
    args = parser.parse_args(values)
    return _cmd_preflight(args) if args.command == "preflight" else _cmd_run(args)


if __name__ == "__main__":
    raise SystemExit(main())
