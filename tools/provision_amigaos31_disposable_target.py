#!/usr/bin/env python3
"""Provision and register an independent AmigaOS 3.1 WinUAE disposable target (ADR-0014).

Constructs a fresh, separately owned disposable AmigaOS 3.1 environment from a
documented read-only Commodore AmigaOS 3.1 base file tree, shared read-only
Kickstart 3.1 ROM, verified AmiGent daemon binary, and standalone WinUAE
executable.

Safety invariants:
- Never modifies the upstream base OS directory, ROM, WinUAE installation, or
  any existing target / held disposition state.
- Refuses if ``--base-os-dir`` overlaps any registered target or protected
  sentinel (cloning a held target is structurally refused).
- Refuses to overwrite an existing target provisioning root.
- Generates a fresh per-target cryptographic AmiGent key and minimal
  ``S:UserStartup`` that starts ``C:amigentd`` on the dedicated loopback port
  without pre-opening an interactive Shell window.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from atestframework.admit.disposable_registry import (  # noqa: E402
    DisposableTargetRegistration,
    DisposableTargetRegistry,
    ObjectiveAuthorisationGrant,
    ProvisioningProvenance,
    ReadOnlyMediaRef,
    TargetAdmissionError,
    WritableStorageMount,
    canonicalise_host_path,
    sha256_file,
    storage_identities_overlap,
    verify_prelaunch_target_admission,
)
from atestframework.amiga_dos_oracle import (  # noqa: E402
    AVAIL_COMMAND_ABSOLUTE,
    COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE,
    ORACLE_COMMAND_ABSOLUTE,
)

EXCLUDED_DEV_RELATIVE_PATHS = frozenset(
    {
        "s/userstartup",
        "s/user-startup",
        "s/sasc",
        "s/sasc.info",
        "wbstartup/stormscreenmanager",
        "wbstartup/stormscreenmanager.info",
    }
)

PERMITTED_DISPOSABLE_CAPABILITIES = (
    "lifecycle.application",
    "obs.amiga_dos_command",
    "sim.baseline",
    "sim.cleanup",
    "sim.filesystem",
)
# Read-only reclamation diagnostics (AMIGAOS31_RECLAMATION_DIAGNOSIS); granted
# only when the operator's objective names them.
RECLAMATION_DIAGNOSIS_CAPABILITY = "diag.reclamation"
RECLAMATION_DIAGNOSIS_OP = "diagnose_reclamation"
# Execution environment qualification (AMIGAOS31_EXECUTION_ENVIRONMENT_QUALIFICATION):
# every command text a pre-registered plan may type, and nothing else.
ENVIRONMENT_QUALIFICATION_CAPABILITY = "diag.environment_qualification"
ENVIRONMENT_QUALIFICATION_OP = "qualify_execution_environment"
ENVIRONMENT_QUALIFICATION_COMMANDS = (
    "C:Avail >NIL:",
    "C:Resident",
    "NewShell",
    "NewCLI",
    "NewShell FROM NIL:",
)
QUALIFIED_APPLICATION_LIFECYCLE_OBJECTIVE = (
    "QUALIFIED_APPLICATION_LIFECYCLE_VALIDATION"
)
MULTI_APPLICATION_LIFECYCLE_OBJECTIVE = (
    "MULTI_APPLICATION_LIFECYCLE_VALIDATION"
)
MULTI_APPLICATION_LIFECYCLE_OBJECTIVE_R2 = (
    "MULTI_APPLICATION_LIFECYCLE_VALIDATION_R2"
)
MULTI_APPLICATION_LIFECYCLE_OBJECTIVE_R3_COPY = (
    "MULTI_APPLICATION_LIFECYCLE_VALIDATION_R3_COPY"
)
OLHA_0404_EXTRACT_OBJECTIVE = "OLHA_0404_EXTRACT"
APOLLOEXPLORER_QUALIFIED_LIFECYCLE_OBJECTIVE = (
    "APOLLOEXPLORER_QUALIFIED_LIFECYCLE_ACCEPTANCE"
)
APOLLOEXPLORER_RESOURCE_RECLAMATION_OBJECTIVE = (
    "APOLLOEXPLORER_RESOURCE_RECLAMATION_CORRECTION"
)
# Historical closed objective retains the same grant shape for fixture continuity.
QUALIFIED_APPLICATION_LIFECYCLE_OBJECTIVES = (
    "QUALIFIED_APPLICATION_LIFECYCLE_ACCEPTANCE",
    QUALIFIED_APPLICATION_LIFECYCLE_OBJECTIVE,
    MULTI_APPLICATION_LIFECYCLE_OBJECTIVE,
    MULTI_APPLICATION_LIFECYCLE_OBJECTIVE_R2,
    MULTI_APPLICATION_LIFECYCLE_OBJECTIVE_R3_COPY,
    APOLLOEXPLORER_QUALIFIED_LIFECYCLE_OBJECTIVE,
    APOLLOEXPLORER_RESOURCE_RECLAMATION_OBJECTIVE,
)
# Built-in adapters always permitted; AE consumer adapter is granted only for
# the ApolloExplorer qualified lifecycle / FreeArgs correction objectives
# (narrow reusable extension).
BASE_PERMITTED_ADAPTERS = ("disposable_lifecycle", "confined_echo_shell")
AE_APPLICATION_LIFECYCLE_ADAPTER = "ae_application_lifecycle"
AE_APPLICATION_OBJECTIVES = (
    APOLLOEXPLORER_QUALIFIED_LIFECYCLE_OBJECTIVE,
    APOLLOEXPLORER_RESOURCE_RECLAMATION_OBJECTIVE,
)


def permitted_adapters_for_objective(objective_id: str) -> tuple[str, ...]:
    """Return the adapter allowlist for a freshly provisioned target."""
    if objective_id in AE_APPLICATION_OBJECTIVES:
        return (*BASE_PERMITTED_ADAPTERS, AE_APPLICATION_LIFECYCLE_ADAPTER)
    return BASE_PERMITTED_ADAPTERS


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def grant_active_for_objective(
    objective_id: str, machine_id: str | None = None
) -> bool:
    """Active authority is the diagnostic objective on the one proposed machine.

    Every other objective keeps its existing active grant. This objective stays
    inactive for any other machine, and when the machine is omitted.
    """
    from atestframework.adapt.amigent.shell_rc_diagnostic import (
        INTERACTIVE_OBJECTIVE_ID,
        OBJECTIVE_ID,
    )

    if objective_id in {OBJECTIVE_ID, INTERACTIVE_OBJECTIVE_ID}:
        # Both Shell return-code live budgets are exhausted.
        return False
    return True


def objective_grant_scope(
    objective_id: str,
    *,
    permit_reclamation_diagnosis: bool = False,
    permit_environment_qualification: bool = False,
) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    """Return capabilities, execute operations and commands for one objective."""
    from atestframework.adapt.amigent.shell_rc_diagnostic import (
        ADMITTED_CAPABILITIES,
        ADMITTED_COMMANDS,
        DIAGNOSTIC_OP,
        INTERACTIVE_COMMANDS,
        INTERACTIVE_OBJECTIVE_ID,
        OBJECTIVE_ID,
    )

    if objective_id == OBJECTIVE_ID:
        # Exact diagnostic scope. Not added to any other objective.
        return (ADMITTED_CAPABILITIES, (DIAGNOSTIC_OP,), ADMITTED_COMMANDS)
    if objective_id == INTERACTIVE_OBJECTIVE_ID:
        return (ADMITTED_CAPABILITIES, (DIAGNOSTIC_OP,), INTERACTIVE_COMMANDS)
    if objective_id == COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE:
        from atestframework.amiga_dos_oracle import DISPOSABLE_ECHO_ROUTE_COMMAND

        # Application command only. Qualification commands are a separate binding.
        return (
            (*PERMITTED_DISPOSABLE_CAPABILITIES, ENVIRONMENT_QUALIFICATION_CAPABILITY),
            ("observe_application_lifecycle", ENVIRONMENT_QUALIFICATION_OP),
            (DISPOSABLE_ECHO_ROUTE_COMMAND,),
        )
    if objective_id == OLHA_0404_EXTRACT_OBJECTIVE:
        from atestframework.amiga_dos_oracle import OLHA_COMMAND_ABSOLUTE

        # One extract. Echo, Avail, Sort, Copy and qualification are not granted.
        return (
            PERMITTED_DISPOSABLE_CAPABILITIES,
            ("observe_application_lifecycle",),
            (OLHA_COMMAND_ABSOLUTE,),
        )
    if objective_id == MULTI_APPLICATION_LIFECYCLE_OBJECTIVE_R3_COPY:
        from atestframework.amiga_dos_oracle import COPY_COMMAND_ABSOLUTE

        # Copy-only application workload; Sort is not authorised under R3_COPY.
        return (
            (*PERMITTED_DISPOSABLE_CAPABILITIES, ENVIRONMENT_QUALIFICATION_CAPABILITY),
            ("observe_application_lifecycle", ENVIRONMENT_QUALIFICATION_OP),
            (
                ORACLE_COMMAND_ABSOLUTE,
                AVAIL_COMMAND_ABSOLUTE,
                COPY_COMMAND_ABSOLUTE,
                *ENVIRONMENT_QUALIFICATION_COMMANDS,
            ),
        )
    if objective_id in {
        MULTI_APPLICATION_LIFECYCLE_OBJECTIVE,
        MULTI_APPLICATION_LIFECYCLE_OBJECTIVE_R2,
    }:
        from atestframework.amiga_dos_oracle import (
            COPY_COMMAND_ABSOLUTE,
            SORT_COMMAND_ABSOLUTE,
        )

        return (
            (*PERMITTED_DISPOSABLE_CAPABILITIES, ENVIRONMENT_QUALIFICATION_CAPABILITY),
            ("observe_application_lifecycle", ENVIRONMENT_QUALIFICATION_OP),
            (
                ORACLE_COMMAND_ABSOLUTE,
                AVAIL_COMMAND_ABSOLUTE,
                SORT_COMMAND_ABSOLUTE,
                COPY_COMMAND_ABSOLUTE,
                *ENVIRONMENT_QUALIFICATION_COMMANDS,
            ),
        )
    if objective_id in QUALIFIED_APPLICATION_LIFECYCLE_OBJECTIVES:
        return (
            (*PERMITTED_DISPOSABLE_CAPABILITIES, ENVIRONMENT_QUALIFICATION_CAPABILITY),
            ("observe_application_lifecycle", ENVIRONMENT_QUALIFICATION_OP),
            (
                ORACLE_COMMAND_ABSOLUTE,
                AVAIL_COMMAND_ABSOLUTE,
                *ENVIRONMENT_QUALIFICATION_COMMANDS,
            ),
        )
    capabilities = PERMITTED_DISPOSABLE_CAPABILITIES
    execute_ops: tuple[str, ...] = ("observe_application_lifecycle",)
    allowed_commands: tuple[str, ...] = (
        ORACLE_COMMAND_ABSOLUTE,
        AVAIL_COMMAND_ABSOLUTE,
    )
    if permit_reclamation_diagnosis:
        capabilities = (*capabilities, RECLAMATION_DIAGNOSIS_CAPABILITY)
        execute_ops = (*execute_ops, RECLAMATION_DIAGNOSIS_OP)
    if permit_environment_qualification:
        capabilities = (*capabilities, ENVIRONMENT_QUALIFICATION_CAPABILITY)
        execute_ops = (*execute_ops, ENVIRONMENT_QUALIFICATION_OP)
        allowed_commands = (*allowed_commands, *ENVIRONMENT_QUALIFICATION_COMMANDS)
    return capabilities, execute_ops, allowed_commands


def objective_qualification_binding(objective_id: str) -> tuple[tuple[str, ...], str]:
    """Return qualification-only commands and the admitted plan, if any.

    Historical objectives keep an empty binding and continue to authorise plan
    commands through ``allowed_commands``.
    """
    if objective_id != COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE:
        return (), ""
    from atestframework.qualification_plans import (
        ADR0015_QUALIFICATION_PLAN,
        plan_commands,
    )

    return plan_commands(ADR0015_QUALIFICATION_PLAN), ADR0015_QUALIFICATION_PLAN


def _verify_clean_commodore_source(
    base_os_dir: Path, registry: DisposableTargetRegistry
) -> dict[str, str]:
    if not base_os_dir.is_dir():
        raise TargetAdmissionError(f"base OS source directory not found: {base_os_dir}")
    src_id = canonicalise_host_path(base_os_dir, must_exist=True, scan_nested_links=True)

    # Structurally forbid cloning any held sentinel or existing registered target!
    for sentinel in registry.list_sentinels():
        for wp in sentinel.writable_paths:
            if Path(wp).exists():
                wp_id = canonicalise_host_path(wp, must_exist=True)
                ov, why = storage_identities_overlap(src_id, wp_id)
                if ov:
                    raise TargetAdmissionError(
                        f"refusing to clone protected/held target {sentinel.machine_id!r} "
                        f"as provisioning source: {why}"
                    )
    for existing in registry.list_registrations():
        for wm in existing.writable_storage:
            if Path(wm.path).exists():
                wm_id = canonicalise_host_path(wm.path, must_exist=True)
                ov, why = storage_identities_overlap(src_id, wm_id)
                if ov:
                    raise TargetAdmissionError(
                        f"refusing to clone registered target {existing.machine_id!r} "
                        f"as provisioning source: {why}"
                    )

    required_files = (
        "S/Startup-Sequence",
        "C/Avail",
        "C/Version",
        "C/Execute",
        "C/LoadWB",
        "C/SetPatch",
    )
    digests: dict[str, str] = {}
    for rel in required_files:
        fp = base_os_dir / Path(rel)
        if not fp.is_file():
            raise TargetAdmissionError(
                f"base OS source {base_os_dir} is missing required Commodore 3.1 file {rel!r}"
            )
        digests[rel] = sha256_file(fp)

    # Genuine Commodore AmigaOS 3.1 has Echo as a Kickstart ROM resident, not disk C:Echo.
    if (base_os_dir / "C" / "Echo").exists():
        raise TargetAdmissionError(
            f"base OS source {base_os_dir} contains disk C/Echo; refusing modified/cloned source"
        )
    return digests


def _copy_clean_base_tree(src_root: Path, dst_dh0: Path) -> tuple[int, list[str]]:
    copied_files = 0
    skipped: list[str] = []
    for root, dirs, files in os.walk(src_root, followlinks=False):
        rel_dir = Path(root).relative_to(src_root)
        target_dir = dst_dh0 / rel_dir
        target_dir.mkdir(parents=True, exist_ok=True)
        # Do not traverse any symlinks/reparse points.
        dirs[:] = [
            d for d in dirs if not os.path.islink(os.path.join(root, d))
        ]
        for fname in files:
            rel_path = (rel_dir / fname).as_posix()
            if rel_path.lstrip("./").lower() in EXCLUDED_DEV_RELATIVE_PATHS:
                skipped.append(rel_path)
                continue
            src_file = Path(root) / fname
            dst_file = target_dir / fname
            shutil.copy2(src_file, dst_file)
            copied_files += 1
    return copied_files, sorted(skipped)


def _render_uae_config(
    *,
    machine_id: str,
    rom_path: Path,
    dh0_dir: Path,
    dh1_dir: Path,
) -> str:
    lines = [
        f"config_description=ATestFramework Independent Disposable Target ({machine_id})",
        "config_hardware=true",
        "config_host=true",
        "config_version=5.3.1",
        "use_gui=no",
        "use_debugger=false",
        f"kickstart_rom_file={rom_path.resolve()}",
        "kickstart_rom_file_id=D6BAE334,KS ROM v3.1 (A4000)",
        "ide_mb_rom_file=:ENABLED",
        "kickshifter=false",
        "scsidevice_disable=false",
        "floppy0=",
        "floppy0type=-1",
        "floppy1=",
        "floppy1type=-1",
        "floppy2=",
        "floppy3=",
        "nr_floppies=0",
        "floppy_speed=0",
        "parallel_on_demand=false",
        "serial_on_demand=false",
        "scsi=false",
        "uaeserial=false",
        "sana2=false",
        "bsdsocket_emu=true",
        "synchronize_clock=false",
        "sound_output=normal",
        "sound_volume=0",
        "comp_trustbyte=direct",
        "comp_trustword=direct",
        "comp_trustlong=direct",
        "comp_trustnaddr=direct",
        "comp_nf=true",
        "comp_constjump=true",
        "comp_flushmode=soft",
        "compfpu=false",
        "comp_catchfault=true",
        "cachesize=16384",
        "joyport0=mouse",
        "joyport0autofire=none",
        "joyport1=kbd1",
        "joyport1autofire=none",
        "gfx_framerate=1",
        "gfx_width=720",
        "gfx_height=568",
        "gfx_width_windowed=720",
        "gfx_height_windowed=568",
        "gfx_lores=false",
        "gfx_resolution=hires",
        "gfx_linemode=double2",
        "gfx_fullscreen_amiga=false",
        "gfx_fullscreen_picasso=false",
        "gfx_colour_mode=32bit",
        "gfx_api=direct3d11",
        "gfx_api_options=hardware",
        "immediate_blits=false",
        "waiting_blits=automatic",
        "ntsc=false",
        "chipset=aga",
        "collision_level=playfields",
        "chipset_compatible=A4000",
        "ksmirror_e0=false",
        "fatgary=0",
        "ramsey=15",
        "z3_autoconfig=true",
        "unmapped_address_space=zero",
        "eclocksync=Gayle",
        "ide=a4000",
        "fastmem_size=0",
        "a3000mem_size=8",
        "z3mem_size=0",
        "bogomem_size=0",
        "chipmem_size=4",
        "cpu_speed=max",
        "cpu_throttle=0.0",
        "cpu_type=68040",
        "cpu_model=68040",
        "fpu_model=68040",
        "cpu_compatible=false",
        "cpu_24bit_addressing=false",
        "cpu_data_cache=false",
        "cpu_cycle_exact=false",
        "cpu_memory_cycle_exact=false",
        "blitter_cycle_exact=false",
        "cycle_exact=false",
        "fpu_strict=false",
        "kbd_lang=us",
        f"filesystem2=rw,DH0:System:{dh0_dir.resolve()},0",
        f"uaehf0=dir,rw,DH0:System:{dh0_dir.resolve()},0",
        f"filesystem2=rw,DH1:Work:{dh1_dir.resolve()},0",
        f"uaehf1=dir,rw,DH1:Work:{dh1_dir.resolve()},0",
    ]
    return "\n".join(lines) + "\n"


def provision_target(
    *,
    machine_id: str,
    target_root: Path,
    registry_dir: Path | None,
    winuae_exe: Path,
    rom_file: Path,
    base_os_dir: Path,
    amigentd_bin: Path,
    port: int,
    objective_id: str,
    authorised_under: str,
    max_reclaim_tolerance_bytes: int = 64,
    permit_reclamation_diagnosis: bool = False,
    permit_environment_qualification: bool = False,
) -> dict[str, object]:
    # The qualified objective alone receives both phases automatically. Other
    # objectives retain their existing narrower defaults and opt-in flags.
    capabilities, execute_ops, allowed_commands = objective_grant_scope(
        objective_id,
        permit_reclamation_diagnosis=permit_reclamation_diagnosis,
        permit_environment_qualification=permit_environment_qualification,
    )
    qualification_commands, admitted_plan = objective_qualification_binding(objective_id)
    if target_root.exists():
        raise TargetAdmissionError(
            f"target_root already exists and will never be overwritten: {target_root}"
        )
    if not winuae_exe.is_file():
        raise TargetAdmissionError(f"WinUAE executable not found: {winuae_exe}")
    if not rom_file.is_file():
        raise TargetAdmissionError(f"Kickstart ROM not found: {rom_file}")
    if not amigentd_bin.is_file():
        raise TargetAdmissionError(f"amigentd binary not found: {amigentd_bin}")

    registry = DisposableTargetRegistry(registry_dir)
    base_digests = _verify_clean_commodore_source(base_os_dir, registry)

    dh0_dir = target_root / "DH0"
    dh1_dir = target_root / "DH1"
    disp_dir = target_root / "disposition"
    dh0_dir.mkdir(parents=True, exist_ok=False)
    dh1_dir.mkdir(parents=True, exist_ok=False)
    disp_dir.mkdir(parents=True, exist_ok=False)

    copied_count, skipped = _copy_clean_base_tree(base_os_dir, dh0_dir)

    # Install verified amigentd binary and dedicated per-target key.
    dst_amigentd = dh0_dir / "C" / "amigentd"
    shutil.copy2(amigentd_bin, dst_amigentd)
    daemon_sha = sha256_file(dst_amigentd)

    fresh_key = secrets.token_hex(16)
    # Write Amiga files with pure LF (\n) — CRLF (\r\n) breaks AmigaDOS ReadArgs!
    (dh0_dir / "S" / "amigent.key").write_bytes((fresh_key + "\n").encode("ascii"))
    host_key_file = target_root / "host-amigent.key"
    host_key_file.write_bytes((fresh_key + "\n").encode("ascii"))

    # Minimal S:UserStartup: launch amigentd ONLY (no pre-opened interactive Shell!).
    user_startup = (
        "; Independent ATestFramework disposable AmigaOS 3.1 target (ADR-0014)\n"
        "; Starts AmiGent daemon on dedicated loopback port without pre-opening a Shell.\n"
        "FailAt 21\n"
        f"Run >NIL: C:amigentd PORT {port} KEY S:amigent.key QUIET\n"
    )
    (dh0_dir / "S" / "UserStartup").write_bytes(user_startup.encode("iso-8859-1"))

    uae_path = target_root / f"{machine_id}.uae"
    uae_path.write_text(
        _render_uae_config(
            machine_id=machine_id,
            rom_path=rom_file,
            dh0_dir=dh0_dir,
            dh1_dir=dh1_dir,
        ),
        encoding="utf-8",
    )

    provisioned_at = _utc_now()
    provenance = ProvisioningProvenance(
        source_kind="clean_commodore_amigaos31_host_tree",
        source_description=(
            "Provisioned from read-only Commodore AmigaOS 3.1 (Kickstart 40.68 / "
            "Workbench 40.42, Cloanto Classic Support Startup-Sequence 40.5) host "
            "tree with workstation developer customisations excluded, dedicated "
            "amigentd binary and fresh per-target key; not cloned from held target."
        ),
        base_os_reference="Commodore AmigaOS 3.1 (Kickstart 40.68 A4000 / Workbench 40.42)",
        provisioned_at=provisioned_at,
        daemon_sha256=daemon_sha,
        source_paths=(
            str(base_os_dir.resolve()),
            str(rom_file.resolve()),
            str(amigentd_bin.resolve()),
            str(winuae_exe.resolve()),
        ),
        cloned_from_held_target=False,
        notes=(
            f"copied_files={copied_count}",
            f"excluded_dev_files={skipped}",
            f"base_avail_sha256={base_digests['C/Avail']}",
            f"base_version_sha256={base_digests['C/Version']}",
        ),
    )
    prepare_ops: tuple[str, ...] = ("mkdir",)
    if objective_id in {
        MULTI_APPLICATION_LIFECYCLE_OBJECTIVE,
        MULTI_APPLICATION_LIFECYCLE_OBJECTIVE_R2,
        MULTI_APPLICATION_LIFECYCLE_OBJECTIVE_R3_COPY,
        OLHA_0404_EXTRACT_OBJECTIVE,
    }:
        prepare_ops = ("mkdir", "write")
    grant = ObjectiveAuthorisationGrant(
        objective_id=objective_id,
        authorised_under=authorised_under,
        permitted_capabilities=capabilities,
        allowed_commands=allowed_commands,
        permitted_prepare_ops=prepare_ops,
        permitted_cleanup_ops=("rmdir",),
        permitted_execute_ops=execute_ops,
        max_reclaim_tolerance_bytes=max_reclaim_tolerance_bytes,
        active=grant_active_for_objective(objective_id, machine_id),
        qualification_commands=qualification_commands,
        admitted_qualification_plan=admitted_plan,
    )
    registration = DisposableTargetRegistration(
        machine_id=machine_id,
        emulator_kind="winuae",
        emulator_exe=str(winuae_exe.resolve()),
        emulator_sha256=sha256_file(winuae_exe),
        config_path=str(uae_path.resolve()),
        config_sha256=sha256_file(uae_path),
        endpoint_host="127.0.0.1",
        endpoint_port=port,
        authoritative_disposition_dir=str(disp_dir.resolve()),
        writable_storage=(
            WritableStorageMount(
                role="system_volume_dh0",
                kind="directory",
                path=str(dh0_dir.resolve()),
            ),
            WritableStorageMount(
                role="work_volume_dh1",
                kind="directory",
                path=str(dh1_dir.resolve()),
            ),
        ),
        readonly_storage=(
            ReadOnlyMediaRef(
                role="kickstart_rom_31_a4000",
                path=str(rom_file.resolve()),
                sha256=sha256_file(rom_file),
            ),
        ),
        provenance=provenance,
        permitted_capabilities=capabilities,
        permitted_adapters=permitted_adapters_for_objective(objective_id),
        objective_grants=(grant,),
        key_path=str(host_key_file.resolve()),
        environment="workbench",
        registered_at=provisioned_at,
    )
    registry.register(registration)
    receipt = verify_prelaunch_target_admission(
        registry,
        machine_id=machine_id,
        objective_id=objective_id,
    )
    manifest = {
        "machine_id": machine_id,
        "provisioned_at": provisioned_at,
        "target_root": str(target_root.resolve()),
        "registry_dir": str(registry.root),
        "endpoint": f"127.0.0.1:{port}",
        "winuae_exe": registration.emulator_exe,
        "winuae_sha256": registration.emulator_sha256,
        "uae_config": registration.config_path,
        "uae_config_sha256": registration.config_sha256,
        "rom_path": str(rom_file.resolve()),
        "rom_sha256": registration.readonly_storage[0].sha256,
        "amigentd_sha256": daemon_sha,
        "base_os_digests": base_digests,
        "copied_file_count": copied_count,
        "excluded_dev_files": skipped,
        "authoritative_disposition_dir": str(receipt.authoritative_disposition_dir),
        "prelaunch_verified": True,
    }
    (target_root / "provisioning-manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--machine-id", required=True)
    parser.add_argument("--target-root", type=Path, required=True)
    parser.add_argument(
        "--registry-dir",
        type=Path,
        default=None,
        help="Must equal the host's authoritative registry (default: that registry)",
    )
    parser.add_argument(
        "--winuae-exe",
        type=Path,
        default=Path(r"D:\Program Files\WinUAE\winuae64.exe"),
    )
    parser.add_argument(
        "--rom-file",
        type=Path,
        default=Path(r"D:\Development\per\amiga\amiga-os-310-a4000.rom"),
    )
    parser.add_argument(
        "--base-os-dir",
        type=Path,
        default=Path(r"D:\Development\per\amiga\A4000Test\DH0"),
    )
    parser.add_argument(
        "--amigentd-bin",
        type=Path,
        default=Path(r"D:\Development\per\amigent\src\amigent\amiga\bin\amigentd"),
    )
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument(
        "--objective-id", default="INDEPENDENT_DISPOSABLE_TARGET_ADMISSION"
    )
    parser.add_argument("--authorised-under", default="ADR-0012")
    parser.add_argument("--max-reclaim-tolerance-bytes", type=int, default=64)
    parser.add_argument(
        "--permit-reclamation-diagnosis",
        action="store_true",
        help="Also grant the read-only diagnose_reclamation operation",
    )
    parser.add_argument(
        "--permit-environment-qualification",
        action="store_true",
        help="Also grant qualify_execution_environment and its plan commands",
    )
    args = parser.parse_args(argv)
    try:
        manifest = provision_target(
            machine_id=args.machine_id,
            target_root=args.target_root,
            registry_dir=args.registry_dir,
            winuae_exe=args.winuae_exe,
            rom_file=args.rom_file,
            base_os_dir=args.base_os_dir,
            amigentd_bin=args.amigentd_bin,
            port=args.port,
            objective_id=args.objective_id,
            authorised_under=args.authorised_under,
            max_reclaim_tolerance_bytes=args.max_reclaim_tolerance_bytes,
            permit_reclamation_diagnosis=args.permit_reclamation_diagnosis,
            permit_environment_qualification=args.permit_environment_qualification,
        )
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"status": "refused", "error": str(exc)}, indent=2))
        return 2
    print(json.dumps({"status": "provisioned_and_verified", **manifest}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
