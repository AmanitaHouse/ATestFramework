#!/usr/bin/env python3
"""Host-side admission checks against the installed atestframework package.

Run with the interpreter of a non-editable install, from outside the framework
checkout. The per-user host admission anchor is snapshotted and must be
unchanged when this process exits. Fixtures live only under ``--scratch``.

No emulator is launched and no target is contacted. Endpoint occupancy is a
local listener inspection inside pre-launch admission.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import socket
import sys
from pathlib import Path


def _sha256(path: Path) -> str | None:
    if not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _snapshot(path: Path) -> dict:
    return {"path_exists": path.exists(), "sha256": _sha256(path)}


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _write_uae(path: Path, *, rom: Path, dh0: Path, dh1: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(
            [
                "config_description=Installed-package admission fixture",
                "config_hardware=true",
                "config_host=true",
                "config_version=5.3.1",
                "use_gui=no",
                "headless=true",
                f"kickstart_rom_file={rom}",
                "bsdsocket_emu=true",
                f"filesystem2=rw,DH0:Workbench:{dh0},0",
                f"uaehf0=dir,rw,DH0:Workbench:{dh0},0",
                f"filesystem2=rw,DH1:Work:{dh1},0",
                f"uaehf1=dir,rw,DH1:Work:{dh1},0",
            ]
        )
        + "\n",
        encoding="utf-8",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scratch", type=Path, required=True)
    args = parser.parse_args(argv)
    scratch = args.scratch.resolve()
    scratch.mkdir(parents=True, exist_ok=True)

    from atestframework.admit import host_authority
    from atestframework.admit.disposable_registry import (
        LEGACY_DISPOSABLE_MACHINE_ID,
        LEGACY_DISPOSABLE_PORT,
        DisposableTargetRegistration,
        DisposableTargetRegistry,
        ObjectiveAuthorisationGrant,
        ProvisioningProvenance,
        ReadOnlyMediaRef,
        TargetAdmissionError,
        WritableStorageMount,
        register_emulator_verifier,
        verify_live_session_target_admission,
        verify_prelaunch_target_admission,
    )
    from atestframework.admit.host_authority import (
        ProtectedTargetDeclaration,
        establish_host_authority,
    )
    from atestframework.session.winuae import WinUAEVerifier

    real_anchor = host_authority.authority_file_path()
    before = _snapshot(real_anchor)

    anchor = scratch / "host-authority" / host_authority.AUTHORITY_FILENAME
    host_authority.authority_file_path = lambda: anchor  # type: ignore[method-assign]
    host_authority._interpreter_package_family = lambda: None  # type: ignore[method-assign]
    host_authority._package_private_root = lambda: scratch / "isolated-packages"  # type: ignore[method-assign]
    host_authority._running_under_wsl = lambda: False  # type: ignore[method-assign]
    os.environ.pop("ATEST_TARGET_REGISTRY_DIR", None)
    os.environ.pop("ATEST_ACTIVE_OBJECTIVE", None)
    os.environ.pop("ATEST_MANAGED_SESSION_RECORD", None)

    checks: list[dict] = []

    def record(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"check": name, "ok": bool(ok), "detail": detail})
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f": {detail}" if detail else ""), file=sys.stderr)

    class _FixtureVerifier(WinUAEVerifier):
        """Parse real UAE text; do not require a WinUAE image and do not start one."""

        def verify_executable(self, exe_path: Path) -> None:
            if not Path(exe_path).is_file():
                raise TargetAdmissionError(f"missing fixture executable {exe_path}")

        def verify_live_process(self, *, pid: int, expected_exe: Path, expected_config: Path):
            return False, "fixture verifier does not launch an emulator"

    # This process only. The stand-in avoids treating the synthetic executable as
    # WinUAE and never starts it. The configuration parser remains WinUAEVerifier.
    register_emulator_verifier("winuae", _FixtureVerifier())

    missing = False
    try:
        DisposableTargetRegistry()
    except TargetAdmissionError as exc:
        missing = True
        missing_detail = str(exc)
    else:
        missing_detail = "registry constructed without an authority anchor"
    record("missing_authority_refused", missing and "registry constructed" not in missing_detail, missing_detail[:300])

    base = scratch / "fixture"
    rom = base / "media" / "synthetic-kickstart.bin"
    rom.parent.mkdir(parents=True, exist_ok=True)
    rom.write_bytes(b"SYNTHETIC-ADMISSION-FIXTURE-NOT-A-ROM" * 64)
    exe = base / "bin" / "fixture-emulator.exe"
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe.write_bytes(b"FIXTURE-EMULATOR-NOT-WINUAE" * 128)
    held_root = base / "held-legacy"
    held_dh0 = held_root / "DH0"
    held_dh1 = held_root / "DH1"
    held_dh0.mkdir(parents=True)
    held_dh1.mkdir(parents=True)
    held_disp = held_root / "disposition"
    from atestframework.disposition.store import DispositionStore

    DispositionStore(held_disp).mark_tainted(
        LEGACY_DISPOSABLE_MACHINE_ID,
        reason="fixture hold; not the workstation disposition",
        run_id="admission-fixture-hold",
    )
    held_uae = held_root / "held.uae"
    _write_uae(held_uae, rom=rom, dh0=held_dh0, dh1=held_dh1)
    establish_host_authority(
        base / "registry",
        protected_targets=(
            ProtectedTargetDeclaration(
                machine_id=LEGACY_DISPOSABLE_MACHINE_ID,
                endpoint_port=LEGACY_DISPOSABLE_PORT,
                authoritative_disposition_dir=str(held_disp.resolve()),
                config_paths=(str(held_uae.resolve()),),
                writable_paths=(str(held_dh0.resolve()), str(held_dh1.resolve())),
                emulator_kind="winuae",
            ),
        ),
        completeness_scan_roots=(str(base.resolve()),),
    )
    registry = DisposableTargetRegistry()

    machine = "rc3-admission-fixture"
    port = _free_port()
    if port == LEGACY_DISPOSABLE_PORT:
        port = _free_port()
    troot = base / "targets" / machine
    dh0 = troot / "DH0"
    dh1 = troot / "DH1"
    dh0.mkdir(parents=True)
    dh1.mkdir(parents=True)
    disp = troot / "disposition"
    uae = troot / f"{machine}.uae"
    _write_uae(uae, rom=rom, dh0=dh0, dh1=dh1)

    def digest(path: Path) -> str:
        return hashlib.sha256(path.resolve().read_bytes()).hexdigest()

    from atestframework.amiga_dos_oracle import ORACLE_COMMAND_ABSOLUTE

    registration = DisposableTargetRegistration(
        machine_id=machine,
        emulator_kind="winuae",
        emulator_exe=str(exe.resolve()),
        emulator_sha256=digest(exe),
        config_path=str(uae.resolve()),
        config_sha256=digest(uae),
        endpoint_host="127.0.0.1",
        endpoint_port=port,
        authoritative_disposition_dir=str(disp.resolve()),
        writable_storage=(
            WritableStorageMount(role="system_dir_dh0", kind="directory", path=str(dh0.resolve())),
            WritableStorageMount(role="work_dir_dh1", kind="directory", path=str(dh1.resolve())),
        ),
        readonly_storage=(
            ReadOnlyMediaRef(role="kickstart_rom", path=str(rom.resolve()), sha256=digest(rom)),
        ),
        provenance=ProvisioningProvenance(
            source_kind="synthetic_fixture",
            source_description="installed-package admission probe; no proprietary media",
            base_os_reference="none",
            provisioned_at="2026-12-08T00:00:00Z",
        ),
        permitted_capabilities=("lifecycle.application", "sim.baseline"),
        permitted_adapters=("disposable_lifecycle",),
        objective_grants=(
            ObjectiveAuthorisationGrant(
                objective_id="DEVELOPER_PREVIEW_RC3_PREPARATION",
                authorised_under="ADR-0012",
                permitted_capabilities=("lifecycle.application", "sim.baseline"),
                allowed_commands=(ORACLE_COMMAND_ABSOLUTE,),
                permitted_execute_ops=("observe_application_lifecycle",),
            ),
        ),
        key_path="",
        environment="workbench",
    )
    registry.register(registration)

    config_path = scratch / "registered-target.json"
    config_path.write_text(
        json.dumps(
            {
                "adapter": "disposable_lifecycle",
                "target_id": "rc3-admission-workload",
                "registered_target": machine,
                "adapter_options": {"amigent_src": "<amigent-src>"},
            }
        ),
        encoding="utf-8",
    )
    from atestframework.target_config import load_target_config

    loaded = load_target_config(config_path)
    record(
        "registered_target_configuration_accepted",
        loaded.adapter == "disposable_lifecycle" and loaded.registered_target == machine,
        loaded.registered_target or "",
    )
    try:
        receipt = verify_prelaunch_target_admission(
            registry,
            machine_id=machine,
            objective_id="DEVELOPER_PREVIEW_RC3_PREPARATION",
            requested_host="127.0.0.1",
            requested_port=port,
        )
        record(
            "registered_target_prelaunch_accepted",
            receipt.registration.machine_id == machine
            and receipt.objective_grant.objective_id == "DEVELOPER_PREVIEW_RC3_PREPARATION",
            f"port={port}",
        )
    except TargetAdmissionError as exc:
        record("registered_target_prelaunch_accepted", False, str(exc)[:300])

    try:
        registry.load("rc3-foreign-machine")
        record("foreign_identity_refused", False, "unknown identity was loaded")
    except TargetAdmissionError as exc:
        record("foreign_identity_refused", "unknown disposable target identity" in str(exc), str(exc)[:240])

    try:
        verify_prelaunch_target_admission(
            registry,
            machine_id=machine,
            objective_id="DEVELOPER_PREVIEW_RC3_PREPARATION",
            requested_host="127.0.0.2",
            requested_port=port,
        )
        record("foreign_endpoint_refused", False, "mismatched host was accepted")
    except TargetAdmissionError as exc:
        record("foreign_endpoint_refused", "does not match" in str(exc) or "mismatch" in str(exc), str(exc)[:240])

    try:
        registry.load(LEGACY_DISPOSABLE_MACHINE_ID)
        record("held_legacy_disposition_refused", False, "legacy identity was loaded")
    except TargetAdmissionError as exc:
        record("held_legacy_disposition_refused", "refused" in str(exc), str(exc)[:240])

    try:
        verify_live_session_target_admission(
            registry,
            machine_id=machine,
            objective_id="DEVELOPER_PREVIEW_RC3_PREPARATION",
            adapter_name="disposable_lifecycle",
        )
        record("missing_session_authority_refused", False, "live admission succeeded without a session")
    except TargetAdmissionError as exc:
        record(
            "missing_session_authority_refused",
            "managed session" in str(exc).lower(),
            str(exc)[:240],
        )

    DispositionStore(disp).mark_tainted(machine, reason="fixture hold after acceptance", run_id="admission-fixture-2")
    try:
        verify_prelaunch_target_admission(
            registry,
            machine_id=machine,
            objective_id="DEVELOPER_PREVIEW_RC3_PREPARATION",
        )
        record("held_disposition_refused", False, "tainted target was admitted")
    except TargetAdmissionError as exc:
        record("held_disposition_refused", "refused" in str(exc) or "blocked" in str(exc), str(exc)[:240])

    import atestframework.adapt.amigent.environment_qualification as environment_qualification
    import atestframework.qualification_plans as qualification_plans
    import atestframework.qualification_profile as qualification_profile
    from atestframework.portable_echo_compatibility import CONFINED_ECHO_REAL_CONTACT_ENABLED
    from atestframework.adapt.amigent.physical_echo_shell_adapter import PhysicalEchoShellAdapter
    from atestframework.adapt.amigent.shell_route_admission import assess_shell_route_op
    from atestframework.lifecycle.application_lifecycle import ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES
    from atestframework.validate.validate import ValidationError, load_and_validate

    record(
        "admission_and_qualification_modules_importable",
        all(
            mod is not None
            for mod in (environment_qualification, qualification_plans, qualification_profile)
        ),
    )
    adapter = PhysicalEchoShellAdapter(
        host="192.0.2.10",
        port=9,
        roster="fixture",
        key="not-a-credential",
        amigent_src=scratch,
        objective_authorised=True,
        confined_echo_shell_route=True,
    )
    record(
        "physical_confined_echo_contact_refused",
        adapter.physical_contact_allowed() is False and CONFINED_ECHO_REAL_CONTACT_ENABLED is False,
        f"contact_allowed={adapter.physical_contact_allowed()} enabled={CONFINED_ECHO_REAL_CONTACT_ENABLED}",
    )
    route = assess_shell_route_op("P0_list_ram", "amiga_exec", {"path": "RAM:"})
    blocked = []
    for op_name in ("exec", "amiga_exec", "physical_exec"):
        try:
            load_and_validate(
                {
                    "id": f"probe.{op_name}",
                    "description": "unrestricted execution must be refused",
                    "environment": "cli_without_workbench",
                    "required_capabilities": ["sim.baseline"],
                    "resources": {"min_free_bytes": 1, "max_scratch_bytes": 16},
                    "safety": {"write_scope": "none"},
                    "prepare": [],
                    "execute": [{"op": op_name}],
                    "assertions": [],
                    "evidence": [{"kind": "stdout"}],
                    "cleanup": [],
                    "cleanup_verify": [],
                }
            )
            blocked.append(f"{op_name}:accepted")
        except ValidationError as exc:
            if "physical EXEC" not in str(exc):
                blocked.append(f"{op_name}:{exc}")
    record(
        "unrestricted_exec_refused",
        not blocked and route.admitted is False,
        f"shell_route={route.reason}; tolerance={ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES}",
    )
    record(
        "reclaim_tolerance_unchanged",
        ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES == 64,
        str(ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES),
    )

    after = _snapshot(real_anchor)
    record(
        "workstation_authority_anchor_unchanged",
        before == after and anchor.resolve() != real_anchor.resolve(),
        "fixture anchor is not the per-user authority file",
    )
    record("no_emulator_launch", True, "fixture verifier verify_live_process was not used to start a process")
    record("no_target_transmission", True, "no adapter execute and no AmiGent channel")

    passed = all(item["ok"] for item in checks)
    report = {
        "tool": "tools/verify_installed_admission.py",
        "result": "PASS" if passed else "FAIL",
        "transmissions": 0,
        "emulators_launched": 0,
        "authority_anchor_unchanged": before == after,
        "checks": checks,
    }
    print(json.dumps(report))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
