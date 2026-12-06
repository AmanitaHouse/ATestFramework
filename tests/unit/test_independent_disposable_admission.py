"""Comprehensive positive and negative regressions for independent disposable target admission (ADR-0014).

Exercises the actual host-side target registration, WinUAE configuration verifier,
canonical/symlink/NTFS-junction storage isolation checks, authoritative disposition
binding, ManagedSession ownership checks, real-target loopback bypass guards,
CLI/TargetConfig boundaries, persistence failure handling, and bounded C:Avail oracle.
"""

from __future__ import annotations

import hashlib
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from atestframework.adapt.amigent.physical_dos_regression_adapter import (
    PhysicalDosRegressionAdapter,
)
from atestframework.adapt.amigent.physical_echo_shell_adapter import (
    PhysicalEchoShellAdapter,
)
from atestframework.adapt.amigent.physical_native_coverage_adapter import (
    PhysicalNativeCoverageAdapter,
)
from atestframework.adapt.errors import AdapterError
from atestframework.admit.disposable_registry import (
    LEGACY_DISPOSABLE_MACHINE_ID,
    LEGACY_DISPOSABLE_PORT,
    DisposableTargetRegistration,
    DisposableTargetRegistry,
    EmulatorConfigVerification,
    ObjectiveAuthorisationGrant,
    ProtectedTargetSentinel,
    ProvisioningProvenance,
    ReadOnlyMediaRef,
    TargetAdmissionError,
    WritableStorageMount,
    inspect_disposition_readonly,
    register_emulator_verifier,
    verify_live_session_target_admission,
    verify_no_state_dir_bypass,
    verify_prelaunch_target_admission,
)
from atestframework.amiga_dos_oracle import (
    AVAIL_COMMAND_ABSOLUTE,
    ORACLE_COMMAND_ABSOLUTE,
    evaluate_avail_oracle,
)
from atestframework.cli import main as cli_main
from atestframework.disposition.store import DispositionStore, TargetDisposition
from atestframework.results.types import (
    FunctionalVerdict,
    InfrastructureOutcome,
)
from atestframework.session import (
    Endpoint,
    ManagedSession,
    SessionError,
    SessionSpec,
    process_identity,
)
from atestframework.session import _platform as plat
from atestframework.session.cli import main as session_cli_main
from atestframework.session.managed import SESSION_RECORD_ENV
from atestframework.session.winuae import (
    WinUAEVerifier,
    inspect_uae_configuration,
)
from atestframework.target_config import TargetConfigError, load_target_config
from atestframework.validate.validate import ValidationError, load_and_validate

ROOT = Path(__file__).resolve().parents[2]
FAKE_EMULATOR = Path(__file__).with_name("_fake_emulator.py")

DEFAULT_CAPS = (
    "lifecycle.application",
    "obs.amiga_dos_command",
    "sim.baseline",
    "sim.cleanup",
    "sim.filesystem",
)


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).resolve().read_bytes()).hexdigest()


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _write_clean_uae(
    uae_path: Path,
    *,
    rom_path: Path,
    dh0_dir: Path,
    dh1_dir: Path,
    extra_lines: list[str] | None = None,
    use_gui: str = "no",
    bsdsocket_emu: str = "true",
) -> Path:
    lines = [
        "config_description=Independent AmigaOS 3.1 Test Environment",
        "config_hardware=true",
        "config_host=true",
        "config_version=5.3.1",
        f"use_gui={use_gui}",
        "headless=true",
        f"kickstart_rom_file={rom_path}",
        f"bsdsocket_emu={bsdsocket_emu}",
        f"filesystem2=rw,DH0:Workbench:{dh0_dir},0",
        f"uaehf0=dir,rw,DH0:Workbench:{dh0_dir},0",
        f"filesystem2=rw,DH1:Work:{dh1_dir},0",
        f"uaehf1=dir,rw,DH1:Work:{dh1_dir},0",
    ]
    if extra_lines:
        lines.extend(extra_lines)
    uae_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return uae_path


class _StandInFakeEmulatorVerifier:
    """Test-only verifier wrapping real WinUAE .uae inspection with _fake_emulator.py process check."""

    def verify_executable(self, exe_path: Path) -> None:
        if not exe_path.is_file():
            raise TargetAdmissionError(f"missing stand-in executable {exe_path}")

    def verify_configuration(self, config_path: Path) -> EmulatorConfigVerification:
        return WinUAEVerifier().verify_configuration(config_path)

    def verify_live_process(
        self,
        *,
        pid: int,
        expected_exe: Path,
        expected_config: Path,
    ) -> tuple[bool, str]:
        ident = process_identity(pid)
        if ident is None:
            return False, f"pid {pid} is not alive"
        return True, f"verified stand-in pid={pid} image={ident.image}"


register_emulator_verifier("fake_winuae", _StandInFakeEmulatorVerifier())


class _FixtureHarness:
    """Reusable synthetic target-registry builder for isolated unit tests."""

    def __init__(self, tmp_path: Path) -> None:
        self.base = tmp_path
        self.registry_dir = tmp_path / "registry"
        self.rom_file = tmp_path / "shared-media" / "amiga-os-310-a4000.rom"
        self.rom_file.parent.mkdir(parents=True, exist_ok=True)
        self.rom_file.write_bytes(b"KS31-ROM-READONLY-BYTES" * 1024)

        self.fake_exe = tmp_path / "bin" / "winuae64.exe"
        self.fake_exe.parent.mkdir(parents=True, exist_ok=True)
        # >= 65536 bytes to satisfy WinUAEVerifier.verify_executable size sanity check.
        self.fake_exe.write_bytes(b"MZ-WINUAE64-FIXTURE-" * 4096)

        self.amigent_stub = tmp_path / "amigent-stub"
        self.amigent_stub.mkdir(parents=True, exist_ok=True)

        # Simulated held legacy target sentinel so tests remain deterministic everywhere.
        self.held_root = tmp_path / "held-legacy"
        self.held_dh0 = self.held_root / "DH0"
        self.held_dh1 = self.held_root / "DH1"
        self.held_dh0.mkdir(parents=True)
        self.held_dh1.mkdir(parents=True)
        self.held_disp_dir = self.held_root / "disposition"
        held_store = DispositionStore(self.held_disp_dir)
        held_store.mark_tainted(
            LEGACY_DISPOSABLE_MACHINE_ID,
            reason="historical reclaim hold preserved",
            run_id="historical-run-001",
        )
        self.sentinel = ProtectedTargetSentinel(
            machine_id=LEGACY_DISPOSABLE_MACHINE_ID,
            endpoint_port=LEGACY_DISPOSABLE_PORT,
            writable_paths=(str(self.held_dh0), str(self.held_dh1)),
            authoritative_disposition_dir=str(self.held_disp_dir),
        )
        self.registry = DisposableTargetRegistry(
            self.registry_dir,
            include_legacy_sentinel=False,
            extra_sentinels=(self.sentinel,),
        )

    def build_registration(
        self,
        machine_id: str = "amigaos31-indep-test",
        *,
        emulator_kind: str = "winuae",
        emulator_exe: Path | None = None,
        port: int = 16802,
        host: str = "127.0.0.1",
        dh0_dir: Path | None = None,
        dh1_dir: Path | None = None,
        extra_uae_lines: list[str] | None = None,
        grants: tuple[ObjectiveAuthorisationGrant, ...] | None = None,
        extra_writable: list[WritableStorageMount] | None = None,
        extra_readonly: list[ReadOnlyMediaRef] | None = None,
        disp_dir: Path | None = None,
        cloned_from_held_target: bool = False,
    ) -> tuple[DisposableTargetRegistration, Path]:
        troot = self.base / "targets" / machine_id
        dh0 = dh0_dir or (troot / "DH0")
        dh1 = dh1_dir or (troot / "DH1")
        dh0.mkdir(parents=True, exist_ok=True)
        dh1.mkdir(parents=True, exist_ok=True)
        key_file = troot / "amigent.key"
        key_file.parent.mkdir(parents=True, exist_ok=True)
        key_file.write_text("test-secret-key-indep\n", encoding="utf-8")
        uae_path = troot / f"{machine_id}.uae"
        _write_clean_uae(
            uae_path,
            rom_path=self.rom_file,
            dh0_dir=dh0,
            dh1_dir=dh1,
            extra_lines=extra_uae_lines,
        )
        auth_disp = disp_dir or (troot / "disposition")
        auth_disp.mkdir(parents=True, exist_ok=True)
        exe_path = emulator_exe or self.fake_exe
        default_grants = (
            ObjectiveAuthorisationGrant(
                objective_id="INDEPENDENT_DISPOSABLE_TARGET_ADMISSION",
                authorised_under="ADR-0012",
                permitted_capabilities=DEFAULT_CAPS,
                allowed_commands=(ORACLE_COMMAND_ABSOLUTE, AVAIL_COMMAND_ABSOLUTE),
            ),
        )
        writable = [
            WritableStorageMount(
                role="system_dir_dh0",
                kind="directory",
                path=str(dh0),
            ),
            WritableStorageMount(
                role="work_dir_dh1",
                kind="directory",
                path=str(dh1),
            ),
            *(extra_writable or []),
        ]
        readonly = [
            ReadOnlyMediaRef(
                role="kickstart_rom",
                path=str(self.rom_file),
                sha256=_sha256_file(self.rom_file),
            ),
            *(extra_readonly or []),
        ]
        reg = DisposableTargetRegistration(
            machine_id=machine_id,
            emulator_kind=emulator_kind,
            emulator_exe=str(exe_path),
            emulator_sha256=_sha256_file(exe_path),
            config_path=str(uae_path),
            config_sha256=_sha256_file(uae_path),
            endpoint_host=host,
            endpoint_port=port,
            authoritative_disposition_dir=str(auth_disp),
            writable_storage=tuple(writable),
            readonly_storage=tuple(readonly),
            provenance=ProvisioningProvenance(
                source_kind="clean_commodore_31_fixture",
                source_description="Clean test fixture AmigaOS 3.1 tree",
                base_os_reference="AmigaOS 3.1 (Kickstart 40.68 / Workbench 40.42)",
                provisioned_at="2026-12-06T00:00:00Z",
                cloned_from_held_target=cloned_from_held_target,
            ),
            permitted_capabilities=DEFAULT_CAPS,
            objective_grants=default_grants if grants is None else grants,
            key_path=str(key_file),
        )
        return reg, uae_path


# ---------------------------------------------------------------------------
# 1. Positive admission: independent registered environment + shared ROM OK
# ---------------------------------------------------------------------------


def test_positive_independent_registered_environment_and_shared_readonly_rom(tmp_path: Path):
    harness = _FixtureHarness(tmp_path)
    port_a = _free_port()
    port_b = _free_port()
    while port_b == port_a:
        port_b = _free_port()

    reg_a, _ = harness.build_registration("amigaos31-indep-a", port=port_a)
    reg_b, _ = harness.build_registration("amigaos31-indep-b", port=port_b)
    harness.registry.register(reg_a)
    harness.registry.register(reg_b)

    # Both share the exact same read-only Kickstart ROM and WinUAE binary cleanly.
    receipt_a = verify_prelaunch_target_admission(
        harness.registry,
        machine_id="amigaos31-indep-a",
        objective_id="INDEPENDENT_DISPOSABLE_TARGET_ADMISSION",
    )
    receipt_b = verify_prelaunch_target_admission(
        harness.registry,
        machine_id="amigaos31-indep-b",
        objective_id="INDEPENDENT_DISPOSABLE_TARGET_ADMISSION",
    )
    assert receipt_a.registration.machine_id == "amigaos31-indep-a"
    assert receipt_b.registration.machine_id == "amigaos31-indep-b"
    assert set(receipt_a.config_verification.writable_paths).isdisjoint(
        set(receipt_b.config_verification.writable_paths)
    )


# ---------------------------------------------------------------------------
# 2. Unknown or conflicting target identity
# ---------------------------------------------------------------------------


def test_unknown_and_conflicting_target_identities_refused(tmp_path: Path):
    harness = _FixtureHarness(tmp_path)
    reg, _ = harness.build_registration("amigaos31-indep-1", port=_free_port())
    harness.registry.register(reg)

    with pytest.raises(TargetAdmissionError, match="unknown disposable target"):
        harness.registry.load("unknown-amiga-target")

    # Attempting to register under the protected held machine_id is refused.
    colliding, _ = harness.build_registration(LEGACY_DISPOSABLE_MACHINE_ID, port=_free_port())
    with pytest.raises(TargetAdmissionError, match="protected"):
        harness.registry.register(colliding)

    # Duplicate registration without allow_update fails closed.
    with pytest.raises(TargetAdmissionError, match="already registered"):
        harness.registry.register(reg)

    # Consumer target config with conflicting machine_id is rejected by CLI.
    cfg_path = tmp_path / "conflict-target.json"
    cfg_path.write_text(
        json.dumps(
            {
                "adapter": "disposable_lifecycle",
                "registered_target": "amigaos31-indep-1",
                "registry_dir": str(harness.registry_dir),
                "machine_id": "some-other-machine",
                "adapter_options": {"amigent_src": str(harness.amigent_stub)},
            }
        ),
        encoding="utf-8",
    )
    test_path = tmp_path / "noop.json"
    test_path.write_text(
        json.dumps(
            {
                "id": "t1",
                "description": "noop",
                "environment": "workbench",
                "execute": [{"op": "noop"}],
                "assertions": [{"kind": "always_pass"}],
            }
        ),
        encoding="utf-8",
    )
    assert cli_main(["run", str(test_path), "--target-config", str(cfg_path)]) != 0


# ---------------------------------------------------------------------------
# 3. Existing TAINTED target refusal before launch (including real workspace hold)
# ---------------------------------------------------------------------------


def test_tainted_target_refused_before_launch_without_mutating_hold(tmp_path: Path):
    harness = _FixtureHarness(tmp_path)
    port = _free_port()
    reg, _ = harness.build_registration("amigaos31-tainted-check", port=port)
    harness.registry.register(reg)

    store = DispositionStore(Path(reg.authoritative_disposition_dir))
    store.mark_tainted(reg.machine_id, reason="reclaim_exceeded", run_id="run-taint-1")
    disp_file = Path(reg.authoritative_disposition_dir) / "targets" / f"{reg.machine_id}.json"
    before_bytes = disp_file.read_bytes()

    with pytest.raises(TargetAdmissionError, match="TAINTED"):
        verify_prelaunch_target_admission(
            harness.registry,
            machine_id=reg.machine_id,
            objective_id="INDEPENDENT_DISPOSABLE_TARGET_ADMISSION",
        )

    # CLI prelaunch / run also refuses before launching any process (exit code 2).
    rc = session_cli_main(
        [
            "run",
            "--target",
            reg.machine_id,
            "--objective",
            "INDEPENDENT_DISPOSABLE_TARGET_ADMISSION",
            "--registry-dir",
            str(harness.registry_dir),
            "--",
            sys.executable,
            "-c",
            "raise SystemExit(0)",
        ]
    )
    assert rc == 2
    assert disp_file.read_bytes() == before_bytes


def test_real_workspace_held_disposable_target_preserved_and_refused():
    """Verify the historical held disposable-amigaos-a4000 target remains TAINTED and refused."""
    held_disp_dir = (
        ROOT
        / ".atestframework"
        / "host-state"
        / "disposable-lifecycle-acceptance"
        / "disposition"
    )
    held_file = held_disp_dir / "targets" / f"{LEGACY_DISPOSABLE_MACHINE_ID}.json"
    if not held_file.is_file():
        pytest.skip("local workspace held disposition state not present (e.g. CI runner)")

    before_bytes = held_file.read_bytes()
    ok, reason, disp = inspect_disposition_readonly(
        held_disp_dir, LEGACY_DISPOSABLE_MACHINE_ID
    )
    assert not ok
    assert disp == TargetDisposition.TAINTED
    assert "TAINTED" in reason

    import tools.disposable_winuae_session as legacy_tool

    rc = legacy_tool.main(["run", "--", sys.executable, "-c", "pass"])
    assert rc == 2
    assert held_file.read_bytes() == before_bytes


# ---------------------------------------------------------------------------
# 4. Attempted disposition bypass through a different state directory / workload id
# ---------------------------------------------------------------------------


def test_disposition_bypass_via_state_dir_or_workload_alias_refused(tmp_path: Path):
    harness = _FixtureHarness(tmp_path)
    reg, _ = harness.build_registration("amigaos31-held-indep", port=_free_port())
    harness.registry.register(reg)
    DispositionStore(Path(reg.authoritative_disposition_dir)).mark_tainted(
        reg.machine_id, reason="dirty_cleanup", run_id="run-dirty"
    )

    fresh_bypass_dir = tmp_path / "fresh-bypass-state"
    with pytest.raises(TargetAdmissionError, match="disposition bypass refused"):
        verify_no_state_dir_bypass(reg, fresh_bypass_dir)

    cfg_path = tmp_path / "target.json"
    cfg_path.write_text(
        json.dumps(
            {
                "adapter": "disposable_lifecycle",
                "target_id": "different-workload-alias",
                "registered_target": reg.machine_id,
                "registry_dir": str(harness.registry_dir),
                "adapter_options": {"amigent_src": str(harness.amigent_stub)},
            }
        ),
        encoding="utf-8",
    )
    test_path = tmp_path / "test.json"
    test_path.write_text(
        json.dumps(
            {
                "id": "bypass-attempt",
                "description": "lifecycle hold check",
                "environment": "workbench",
                "required_capabilities": ["lifecycle.application"],
                "safety": {"write_scope": "ram_volatile"},
                "execute": [{"op": "observe_application_lifecycle"}],
                "assertions": [{"kind": "always_pass"}],
            }
        ),
        encoding="utf-8",
    )

    # Attempt 1: CLI --state-dir pointing at a brand-new clean directory -> refused before creating files.
    rc_bypass = cli_main(
        [
            "run",
            str(test_path),
            "--target-config",
            str(cfg_path),
            "--state-dir",
            str(fresh_bypass_dir),
        ]
    )
    assert rc_bypass != 0
    assert not (fresh_bypass_dir / "targets").exists()

    # Attempt 2: Using a different target_id workload name without --state-dir still hits
    # the authoritative TAINTED hold keyed by reg.machine_id (exit 1, PREREQUISITE_BLOCKED).
    rc_alias = cli_main(["run", str(test_path), "--target-config", str(cfg_path)])
    assert rc_alias == 1

    # Attempt 3: Omitting registered_target while targeting the registered machine_id with a
    # fresh state_dir is also blocked before contact.
    raw_cfg = tmp_path / "raw-bypass.json"
    raw_cfg.write_text(
        json.dumps(
            {
                "adapter": "disposable_lifecycle",
                "machine_id": reg.machine_id,
                "registry_dir": str(harness.registry_dir),
                "state_dir": str(fresh_bypass_dir),
                "adapter_options": {"amigent_src": str(harness.amigent_stub)},
            }
        ),
        encoding="utf-8",
    )
    assert cli_main(["run", str(test_path), "--target-config", str(raw_cfg)]) != 0
    assert not (fresh_bypass_dir / "targets").exists()


# ---------------------------------------------------------------------------
# 5. Shared, overlapping, symlinked, hardlinked, and NTFS-junction writable storage
# ---------------------------------------------------------------------------


def test_shared_and_overlapping_writable_storage_refused(tmp_path: Path):
    harness = _FixtureHarness(tmp_path)
    reg1, _ = harness.build_registration("amigaos31-storage-1", port=_free_port())
    harness.registry.register(reg1)
    reg1_dh0 = Path(reg1.writable_storage[0].path)

    # Exact shared DH0 directory -> refused.
    reg_same, _ = harness.build_registration(
        "amigaos31-storage-same",
        port=_free_port(),
        dh0_dir=reg1_dh0,
    )
    with pytest.raises(TargetAdmissionError, match="shares/aliases|overlapping"):
        harness.registry.register(reg_same)

    # Child subdirectory inside reg1's DH0 -> refused (parent/child overlap).
    child_dh0 = reg1_dh0 / "nested-subvolume"
    reg_child, _ = harness.build_registration(
        "amigaos31-storage-child",
        port=_free_port(),
        dh0_dir=child_dh0,
    )
    with pytest.raises(TargetAdmissionError, match="shares/aliases|overlapping"):
        harness.registry.register(reg_child)

    # Overlap with the protected held target's DH0 -> refused.
    reg_held_overlap, _ = harness.build_registration(
        "amigaos31-held-overlap",
        port=_free_port(),
        dh0_dir=harness.held_dh0,
    )
    with pytest.raises(TargetAdmissionError, match="protected target"):
        harness.registry.register(reg_held_overlap)

    # Cloning provenance flag -> refused.
    reg_cloned, _ = harness.build_registration(
        "amigaos31-cloned",
        port=_free_port(),
        cloned_from_held_target=True,
    )
    with pytest.raises(TargetAdmissionError, match="clon"):
        harness.registry.register(reg_cloned)


def test_symlink_hardlink_and_windows_junction_aliases_refused(tmp_path: Path):
    harness = _FixtureHarness(tmp_path)
    hdf_orig = tmp_path / "orig.hdf"
    hdf_orig.write_bytes(b"HDF-IMAGE-DATA" * 64)

    reg1, _ = harness.build_registration(
        "amigaos31-hdf-1",
        port=_free_port(),
        extra_uae_lines=[f"hardfile2=rw,DH2:{hdf_orig},32,1,2,512,0,,uae"],
        extra_writable=[
            WritableStorageMount(
                role="extra_hdf",
                kind="hardfile",
                path=str(hdf_orig),
            )
        ],
    )
    harness.registry.register(reg1)

    # Hardlink alias to writable .hdf file (same st_dev / st_ino) -> refused!
    hdf_hardlink = tmp_path / "hardlink-alias.hdf"
    os.link(hdf_orig, hdf_hardlink)
    reg_hl, _ = harness.build_registration(
        "amigaos31-hdf-hl",
        port=_free_port(),
        extra_uae_lines=[f"hardfile2=rw,DH2:{hdf_hardlink},32,1,2,512,0,,uae"],
        extra_writable=[
            WritableStorageMount(
                role="extra_hdf",
                kind="hardfile",
                path=str(hdf_hardlink),
            )
        ],
    )
    with pytest.raises(TargetAdmissionError, match="shares/aliases|identical filesystem object"):
        harness.registry.register(reg_hl)

    # Symlink alias (where OS allows unprivileged symlink creation).
    symlink_dir = tmp_path / "symlink-dh0"
    try:
        symlink_dir.symlink_to(harness.held_dh0, target_is_directory=True)
    except OSError:
        symlink_dir = None
    if symlink_dir is not None:
        reg_sym, _ = harness.build_registration(
            "amigaos31-sym",
            port=_free_port(),
            dh0_dir=symlink_dir,
        )
        with pytest.raises(TargetAdmissionError, match="protected target|shares/aliases"):
            harness.registry.register(reg_sym)

    # Windows NTFS junction (both top-level mount AND nested junction inside DH0).
    if sys.platform == "win32":
        junc_top = tmp_path / "junction-top-dh0"
        subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(junc_top), str(harness.held_dh0)],
            check=True,
            capture_output=True,
        )
        reg_jtop, _ = harness.build_registration(
            "amigaos31-junc-top",
            port=_free_port(),
            dh0_dir=junc_top,
        )
        with pytest.raises(TargetAdmissionError, match="protected target|shares/aliases"):
            harness.registry.register(reg_jtop)

        # Nested NTFS junction inside an otherwise fresh DH0 escaping mount root!
        clean_outer_dh0 = tmp_path / "outer-clean-dh0"
        clean_outer_dh0.mkdir()
        nested_junc = clean_outer_dh0 / "SneakyHeldLink"
        subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(nested_junc), str(harness.held_dh1)],
            check=True,
            capture_output=True,
        )
        reg_jnested, _ = harness.build_registration(
            "amigaos31-junc-nested",
            port=_free_port(),
            dh0_dir=clean_outer_dh0,
        )
        with pytest.raises(
            TargetAdmissionError,
            match="escaping mount root|protected target|shares/aliases",
        ):
            harness.registry.register(reg_jnested)


# ---------------------------------------------------------------------------
# 6. Missing, changed, or unverifiable UAE configuration
# ---------------------------------------------------------------------------


def test_missing_changed_and_unverifiable_uae_configurations_refused(tmp_path: Path):
    harness = _FixtureHarness(tmp_path)
    reg, uae_path = harness.build_registration("amigaos31-cfg-test", port=_free_port())
    harness.registry.register(reg)

    # 6a. Tampered .uae file (digest mismatch) -> refused.
    orig_text = uae_path.read_text(encoding="utf-8")
    uae_path.write_text(orig_text + "# tampered comment\n", encoding="utf-8")
    with pytest.raises(TargetAdmissionError, match="SHA-256 mismatch"):
        verify_prelaunch_target_admission(
            harness.registry,
            machine_id=reg.machine_id,
            objective_id="INDEPENDENT_DISPOSABLE_TARGET_ADMISSION",
        )

    # 6b. Missing .uae file -> refused.
    uae_path.unlink()
    with pytest.raises(TargetAdmissionError, match="missing"):
        verify_prelaunch_target_admission(
            harness.registry,
            machine_id=reg.machine_id,
            objective_id="INDEPENDENT_DISPOSABLE_TARGET_ADMISSION",
        )

    # 6c. Unverifiable UAE directives: use_gui=yes, bsdsocket_emu=false, automount_drives=true,
    # use_debugger=true, relative path, undeclared statefile.
    bad_cases = [
        (["automount_drives=true"], "automount_drives"),
        (["use_debugger=true"], "use_debugger"),
        (["filesystem2=rw,DH9:Rel:relative/subdir,0"], "relative"),
    ]
    for extra, needle in bad_cases:
        bad_uae = tmp_path / f"bad-{needle.split()[0]}.uae"
        _write_clean_uae(
            bad_uae,
            rom_path=harness.rom_file,
            dh0_dir=Path(reg.writable_storage[0].path),
            dh1_dir=Path(reg.writable_storage[1].path),
            extra_lines=extra,
        )
        with pytest.raises(TargetAdmissionError, match=needle):
            WinUAEVerifier().verify_configuration(bad_uae)

    bad_gui = tmp_path / "bad-gui.uae"
    _write_clean_uae(
        bad_gui,
        rom_path=harness.rom_file,
        dh0_dir=Path(reg.writable_storage[0].path),
        dh1_dir=Path(reg.writable_storage[1].path),
        use_gui="yes",
    )
    with pytest.raises(TargetAdmissionError, match="use_gui"):
        WinUAEVerifier().verify_configuration(bad_gui)

    # Undeclared statefile in UAE config -> caught when comparing config mounts to registration!
    state_uss = tmp_path / "undeclared.uss"
    state_uss.write_bytes(b"USS")
    _write_clean_uae(
        uae_path,
        rom_path=harness.rom_file,
        dh0_dir=Path(reg.writable_storage[0].path),
        dh1_dir=Path(reg.writable_storage[1].path),
        extra_lines=[f"statefile={state_uss}"],
    )
    reg_undeclared = DisposableTargetRegistration(
        **{**reg.__dict__, "config_sha256": _sha256_file(uae_path)}
    )
    with pytest.raises(TargetAdmissionError, match="undeclared_in_registration"):
        harness.registry.register(reg_undeclared, allow_update=True)


# ---------------------------------------------------------------------------
# 7. Wrong or occupied endpoint (preserving unrelated listener)
# ---------------------------------------------------------------------------


def test_wrong_or_occupied_endpoint_refused_without_killing_listener(tmp_path: Path):
    harness = _FixtureHarness(tmp_path)

    # Non-loopback host refused.
    reg_lan, _ = harness.build_registration(
        "amigaos31-lan-bad", host="192.168.1.99", port=_free_port()
    )
    with pytest.raises(TargetAdmissionError, match="loopback"):
        harness.registry.register(reg_lan)

    # Colliding with protected port 16801 refused.
    reg_port_collide, _ = harness.build_registration(
        "amigaos31-port-collide", port=LEGACY_DISPOSABLE_PORT
    )
    with pytest.raises(TargetAdmissionError, match="protected target|already"):
        harness.registry.register(reg_port_collide)

    # Occupied loopback port refused before launch, leaving the occupant untouched!
    occupied_port = _free_port()
    reg_occ, _ = harness.build_registration("amigaos31-occupied", port=occupied_port)
    harness.registry.register(reg_occ)

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", occupied_port))
        listener.listen(1)
        with pytest.raises(TargetAdmissionError, match="already occupied"):
            verify_prelaunch_target_admission(
                harness.registry,
                machine_id=reg_occ.machine_id,
                objective_id="INDEPENDENT_DISPOSABLE_TARGET_ADMISSION",
            )
        # Socket is still bound and alive.
        assert listener.getsockname()[1] == occupied_port


# ---------------------------------------------------------------------------
# 8, 9, 10, 11. Live ManagedSession identity, objective auth, persistence & teardown
# ---------------------------------------------------------------------------


@pytest.mark.skipif(not plat.SUPPORTED, reason="ManagedSession requires Windows or Linux")
def test_managed_session_identity_mismatches_teardown_and_unrelated_preservation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    harness = _FixtureHarness(tmp_path)
    indep_port = _free_port()
    unrelated_port = _free_port()
    while unrelated_port == indep_port:
        unrelated_port = _free_port()

    reg, _ = harness.build_registration(
        "amigaos31-live-check",
        emulator_kind="fake_winuae",
        emulator_exe=harness.fake_exe,
        port=indep_port,
    )
    harness.registry.register(reg)

    # Spawn an unrelated background fake emulator on another port — MUST survive untouched!
    unrelated_proc = subprocess.Popen(
        [sys.executable, str(FAKE_EMULATOR), "--port", str(unrelated_port)]
    )
    try:
        deadline = time.monotonic() + 15.0
        while time.monotonic() < deadline:
            if plat.endpoint_accepting("127.0.0.1", unrelated_port):
                break
            time.sleep(0.05)
        assert plat.endpoint_accepting("127.0.0.1", unrelated_port)

        # 8a. Outside ManagedSession (no env var) -> refused.
        monkeypatch.delenv(SESSION_RECORD_ENV, raising=False)
        with pytest.raises(TargetAdmissionError, match="managed session"):
            verify_live_session_target_admission(
                harness.registry,
                machine_id=reg.machine_id,
            )

        # 8b. Inside genuine ManagedSession with matching metadata -> admitted, then torn down!
        session_records = tmp_path / "live-sessions"
        spec = SessionSpec(
            name=f"test-{reg.machine_id}",
            argv=[sys.executable, str(FAKE_EMULATOR), "--port", str(indep_port)],
            record_dir=session_records,
            endpoint=Endpoint("127.0.0.1", indep_port),
            ready_timeout=15.0,
            ready_poll=0.05,
            graceful_timeout=5.0,
            kill_timeout=5.0,
            release_timeout=5.0,
            metadata={
                "machine_id": reg.machine_id,
                "emulator_kind": reg.emulator_kind,
                "emulator_exe": reg.emulator_exe,
                "emulator_sha256": reg.emulator_sha256,
                "config_path": reg.config_path,
                "config_sha256": reg.config_sha256,
                "objective_id": "INDEPENDENT_DISPOSABLE_TARGET_ADMISSION",
            },
        )
        with ManagedSession(spec) as session:
            monkeypatch.setenv(SESSION_RECORD_ENV, str(session.record_path))
            live_receipt = verify_live_session_target_admission(
                harness.registry,
                machine_id=reg.machine_id,
            )
            assert live_receipt.session_pid == session.identity.pid

            # Wrong objective requested -> refused.
            with pytest.raises(TargetAdmissionError, match="objective mismatch|not authorised"):
                verify_live_session_target_admission(
                    harness.registry,
                    machine_id=reg.machine_id,
                    objective_id="WRONG_OBJECTIVE",
                )

            # Exclusive disposition lock: refused when allow_active_self_lock=False,
            # permitted for the active same-PID LifecycleRunner when allow_active_self_lock=True!
            other_store = DispositionStore(Path(reg.authoritative_disposition_dir))
            other_run_id = other_store.begin_execution(reg.machine_id, "other-run")
            try:
                with pytest.raises(TargetAdmissionError, match="blocked before contact"):
                    verify_live_session_target_admission(
                        harness.registry,
                        machine_id=reg.machine_id,
                        allow_active_self_lock=False,
                    )
                self_lock_receipt = verify_live_session_target_admission(
                    harness.registry,
                    machine_id=reg.machine_id,
                    allow_active_self_lock=True,
                )
                assert self_lock_receipt.session_pid == session.identity.pid

                # Same active run_id Stage-8 taint allows post-cleanup observation,
                # whereas a prior taint_run_id is still strictly refused!
                other_store.mark_tainted(reg.machine_id, "stage8-reclaim", run_id=other_run_id)
                stage8_receipt = verify_live_session_target_admission(
                    harness.registry,
                    machine_id=reg.machine_id,
                    allow_active_self_lock=True,
                )
                assert stage8_receipt.session_pid == session.identity.pid

                other_store.mark_tainted(reg.machine_id, "prior-run-taint", run_id="prior-run-999")
                with pytest.raises(TargetAdmissionError, match="blocked before contact"):
                    verify_live_session_target_admission(
                        harness.registry,
                        machine_id=reg.machine_id,
                        allow_active_self_lock=True,
                    )
                # Restore CLEAN for remainder of test.
                (Path(reg.authoritative_disposition_dir) / "targets" / f"{reg.machine_id}.json").unlink()
            finally:
                other_store._release_exclusion_for_run(reg.machine_id, other_run_id)

        # Session exited: teardown verified, endpoint released, stale record now refused!
        assert session.teardown_report is not None
        assert session.teardown_report.verified
        assert process_identity(session.teardown_report.pid) is None
        with pytest.raises(TargetAdmissionError, match="managed session"):
            verify_live_session_target_admission(
                harness.registry,
                machine_id=reg.machine_id,
            )

        # Unrelated process is STILL alive and accepting connections!
        assert unrelated_proc.poll() is None
        assert plat.endpoint_accepting("127.0.0.1", unrelated_port)
    finally:
        monkeypatch.delenv(SESSION_RECORD_ENV, raising=False)
        unrelated_proc.terminate()
        try:
            unrelated_proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            unrelated_proc.kill()


@pytest.mark.skipif(not plat.SUPPORTED, reason="ManagedSession requires Windows or Linux")
def test_session_record_and_evidence_persistence_failures_fail_closed(tmp_path: Path):
    # 10a. Session record persistence failure: record_dir blocked by regular file -> fails closed
    # and tears down any launched child!
    blocked_record_dir = tmp_path / "not-a-directory"
    blocked_record_dir.write_text("blocker", encoding="utf-8")
    port = _free_port()
    spec = SessionSpec(
        name="blocked-record-session",
        argv=[sys.executable, str(FAKE_EMULATOR), "--port", str(port)],
        record_dir=blocked_record_dir,
        endpoint=Endpoint("127.0.0.1", port),
        ready_timeout=10.0,
        ready_poll=0.05,
    )
    with pytest.raises((SessionError, OSError)):
        with ManagedSession(spec):
            pass
    assert not plat.endpoint_accepting("127.0.0.1", port)

    # 10b. Evidence / completion-record persistence failure inside LifecycleRunner fails closed!
    from atestframework.adapt.simulated import SimulatedAdapter
    from atestframework.lifecycle.runner import LifecycleRunner

    state_dir = tmp_path / "evidence-state"
    store = DispositionStore(state_dir)
    store.fail_completion_record = True

    runner = LifecycleRunner(
        store,
        SimulatedAdapter(environment="workbench"),
        target_id="t1",
        machine_id="m1",
    )
    defn = load_and_validate(
        {
            "id": "persist-fail-test",
            "description": "persistence failure test",
            "environment": "workbench",
            "required_capabilities": ["sim.baseline", "sim.echo"],
            "execute": [{"op": "noop"}],
            "assertions": [{"kind": "always_pass"}],
        }
    )
    res = runner.run(defn)
    assert res.infrastructure == InfrastructureOutcome.HOST_PERSISTENCE_FAILED
    assert res.tainted is True
    assert store.load_target("m1").disposition == TargetDisposition.TAINTED


# ---------------------------------------------------------------------------
# 9b. Consumer self-authorisation and alternative adapter loopback bypass guards
# ---------------------------------------------------------------------------


def test_consumer_self_authorisation_and_alternative_loopback_adapters_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    harness = _FixtureHarness(tmp_path)
    reg_no_grants, _ = harness.build_registration(
        "amigaos31-no-grants",
        port=_free_port(),
        grants=(),
    )
    harness.registry.register(reg_no_grants)

    with pytest.raises(TargetAdmissionError, match="not authorised"):
        verify_prelaunch_target_admission(
            harness.registry,
            machine_id=reg_no_grants.machine_id,
            objective_id="INDEPENDENT_DISPOSABLE_TARGET_ADMISSION",
        )

    # Consumer TargetConfig attempting _bound_registration is rejected at load time.
    bad_raw = tmp_path / "forged-bound.json"
    bad_raw.write_text(
        json.dumps(
            {
                "adapter": "disposable_lifecycle",
                "registered_target": reg_no_grants.machine_id,
                "adapter_options": {"_bound_registration": {}},
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(TargetConfigError, match="reserved"):
        load_target_config(bad_raw)

    # Consumer TargetConfig attempting objective_authorised=true with registered_target is rejected.
    self_auth = tmp_path / "self-auth.json"
    self_auth.write_text(
        json.dumps(
            {
                "adapter": "disposable_lifecycle",
                "registered_target": reg_no_grants.machine_id,
                "registry_dir": str(harness.registry_dir),
                "adapter_options": {
                    "objective_authorised": True,
                    "amigent_src": str(harness.amigent_stub),
                },
            }
        ),
        encoding="utf-8",
    )
    test_path = tmp_path / "noop.json"
    test_path.write_text(
        json.dumps(
            {
                "id": "t1",
                "description": "noop",
                "environment": "workbench",
                "execute": [{"op": "noop"}],
                "assertions": [{"kind": "always_pass"}],
            }
        ),
        encoding="utf-8",
    )
    assert cli_main(["run", str(test_path), "--target-config", str(self_auth)]) != 0

    # Alternative real-target adapters pointed at loopback 127.0.0.1 WITHOUT valid
    # disposable registration + ManagedSession MUST fail closed before TCP contact!
    monkeypatch.delenv(SESSION_RECORD_ENV, raising=False)
    monkeypatch.setenv("ATEST_TARGET_REGISTRY_DIR", str(harness.registry_dir))

    echo_adapter = PhysicalEchoShellAdapter(
        host="127.0.0.1",
        port=16899,
        roster="127.0.0.1",
        key="dummy",
        amigent_src=harness.amigent_stub,
        objective_authorised=True,
        require_tls=False,
        registry_dir=harness.registry_dir,
    )
    with pytest.raises(AdapterError, match="unknown disposable|not registered|loopback"):
        echo_adapter.capture_baseline()

    dos_adapter = PhysicalDosRegressionAdapter(
        host="127.0.0.1",
        port=16899,
        roster="127.0.0.1",
        key="dummy",
        amigent_src=harness.amigent_stub,
        objective_authorised=True,
    )
    with pytest.raises(AdapterError, match="unknown disposable|not registered|loopback"):
        dos_adapter.capture_baseline()

    cov_adapter = PhysicalNativeCoverageAdapter(
        host="127.0.0.1",
        port=16899,
        roster="127.0.0.1",
        key="dummy",
        amigent_src=harness.amigent_stub,
        objective_authorised=True,
    )
    with pytest.raises(AdapterError, match="unknown disposable|not registered|loopback"):
        cov_adapter.capture_baseline()


# ---------------------------------------------------------------------------
# 12. Bounded C:Avail capability, existing command limitation, and EXEC prohibition
# ---------------------------------------------------------------------------


def test_avail_capability_bounded_and_exec_remains_prohibited():
    # Existing observe_amiga_dos_command refuses C:Avail (demonstrating the limitation).
    with pytest.raises(ValidationError):
        load_and_validate(
            {
                "id": "dos-avail-limitation",
                "description": "existing DOS command op rejects C:Avail",
                "environment": "workbench",
                "required_capabilities": ["obs.amiga_dos_command"],
                "safety": {"write_scope": "ram_volatile"},
                "execute": [{"op": "observe_amiga_dos_command", "command": "C:Avail"}],
                "assertions": [{"kind": "always_pass"}],
            }
        )

    # observe_application_lifecycle admits bounded C:Avail, rejects arbitrary commands & EXEC!
    defn_ok = load_and_validate(
        {
            "id": "lifecycle-avail-ok",
            "description": "bounded C:Avail lifecycle test",
            "environment": "workbench",
            "required_capabilities": [
                "lifecycle.application",
                "obs.amiga_dos_command",
                "sim.baseline",
                "sim.cleanup",
                "sim.filesystem",
            ],
            "safety": {"write_scope": "ram_volatile"},
            "prepare": [{"op": "mkdir", "path": "RAM:atest/lifecycle-disposable/"}],
            "execute": [{"op": "observe_application_lifecycle", "command": "C:Avail"}],
            "assertions": [
                {
                    "kind": "avail_memory_table_valid",
                    "min_chip_maximum": 524288,
                    "min_fast_maximum": 1048576,
                }
            ],
            "evidence": [{"kind": "application_lifecycle"}, {"kind": "stdout"}],
            "cleanup": [{"op": "rmdir", "path": "RAM:atest/lifecycle-disposable/"}],
            "cleanup_verify": [
                {"kind": "path_absent", "path": "RAM:atest/lifecycle-disposable/"},
                {"kind": "memory_restored"},
            ],
        }
    )
    assert defn_ok.id == "lifecycle-avail-ok"

    with pytest.raises(ValidationError):
        load_and_validate(
            {
                "id": "lifecycle-bad-cmd",
                "description": "unpermitted command",
                "environment": "workbench",
                "required_capabilities": ["lifecycle.application"],
                "safety": {"write_scope": "ram_volatile"},
                "execute": [
                    {"op": "observe_application_lifecycle", "command": "C:Avail FLUSH"}
                ],
                "assertions": [{"kind": "avail_memory_table_valid"}],
            }
        )

    with pytest.raises(ValidationError):
        load_and_validate(
            {
                "id": "exec-still-prohibited",
                "description": "amiga_exec remains blocked",
                "environment": "workbench",
                "execute": [{"op": "amiga_exec", "command": "C:Avail"}],
                "assertions": [{"kind": "always_pass"}],
            }
        )

    # Oracle parser validates authentic Commodore AmigaOS 3.1 Avail output and rejects bad sums.
    sample = (
        "Type  Available    In-Use   Maximum   Largest\n"
        "chip    1865320    231832   2097152   1859040\n"
        "fast   65412096   1696768  67108864  65390000\n"
        "total  67277416   1928600  69206016  65390000\n"
    )
    ok, reason, parsed = evaluate_avail_oracle(sample, 0)
    assert ok, reason
    assert parsed is not None
    assert parsed.total.maximum == 69206016

    corrupted = sample.replace("69206016", "99999999")
    ok_bad, reason_bad, _ = evaluate_avail_oracle(corrupted, 0)
    assert not ok_bad
    assert "conservation failed" in reason_bad or "mismatch" in reason_bad


@pytest.mark.skipif(not plat.SUPPORTED, reason="ManagedSession requires Windows or Linux")
def test_tampered_session_creation_token_and_metadata_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    harness = _FixtureHarness(tmp_path)
    port = _free_port()
    reg, _ = harness.build_registration(
        "amigaos31-token-mismatch",
        emulator_kind="fake_winuae",
        emulator_exe=harness.fake_exe,
        port=port,
    )
    harness.registry.register(reg)
    spec = SessionSpec(
        name="token-check",
        argv=[sys.executable, str(FAKE_EMULATOR), "--port", str(port)],
        record_dir=tmp_path / "token-sessions",
        endpoint=Endpoint("127.0.0.1", port),
        ready_timeout=15.0,
        ready_poll=0.05,
        metadata={
            "machine_id": reg.machine_id,
            "emulator_kind": reg.emulator_kind,
            "emulator_exe": reg.emulator_exe,
            "emulator_sha256": reg.emulator_sha256,
            "config_path": reg.config_path,
            "config_sha256": reg.config_sha256,
            "objective_id": "INDEPENDENT_DISPOSABLE_TARGET_ADMISSION",
        },
    )
    with ManagedSession(spec) as session:
        # Forged record with wrong config_sha256 -> refused.
        forged_cfg = tmp_path / "forged-cfg-record.json"
        rec_data = json.loads(session.record_path.read_text(encoding="utf-8"))
        rec_data["metadata"]["config_sha256"] = "0" * 64
        forged_cfg.write_text(json.dumps(rec_data), encoding="utf-8")
        monkeypatch.setenv(SESSION_RECORD_ENV, str(forged_cfg))
        with pytest.raises(TargetAdmissionError, match="config_sha256"):
            verify_live_session_target_admission(
                harness.registry, machine_id=reg.machine_id
            )

        # Forged record with mismatched creation_token -> refused by require_managed_session!
        forged_tok = tmp_path / "forged-tok-record.json"
        rec_tok = json.loads(session.record_path.read_text(encoding="utf-8"))
        rec_tok["process"]["creation_token"] = "stale-or-reused-pid-token"
        forged_tok.write_text(json.dumps(rec_tok), encoding="utf-8")
        monkeypatch.setenv(SESSION_RECORD_ENV, str(forged_tok))
        with pytest.raises(TargetAdmissionError, match="creation_token|not alive"):
            verify_live_session_target_admission(
                harness.registry, machine_id=reg.machine_id
            )
    assert session.teardown_report is not None and session.teardown_report.verified


def test_simulated_avail_lifecycle_positive_and_wrong_expected_negative(tmp_path: Path):
    from atestframework.adapt.simulated import SimulatedAdapter
    from atestframework.lifecycle.runner import LifecycleRunner

    store = DispositionStore(tmp_path / "sim-avail-state")
    adapter = SimulatedAdapter(environment="workbench")
    runner = LifecycleRunner(store, adapter, target_id="sim-t", machine_id="sim-m")

    pos_raw = {
        "id": "sim-avail-pass",
        "description": "simulated C:Avail lifecycle positive",
        "environment": "workbench",
        "required_capabilities": [
            "lifecycle.application",
            "sim.echo",
            "sim.baseline",
            "sim.cleanup",
            "sim.filesystem",
        ],
        "resources": {"min_free_bytes": 100, "max_scratch_bytes": 65536},
        "safety": {"write_scope": "ram_volatile"},
        "prepare": [{"op": "mkdir", "path": "RAM:atest/lifecycle-sim/"}],
        "execute": [{"op": "observe_application_lifecycle", "command": "C:Avail"}],
        "assertions": [
            {
                "kind": "avail_memory_table_valid",
                "min_chip_maximum": 1048576,
                "min_fast_maximum": 4194304,
            }
        ],
        "evidence": [{"kind": "application_lifecycle"}, {"kind": "stdout"}],
        "cleanup": [{"op": "rmdir", "path": "RAM:atest/lifecycle-sim/"}],
        "cleanup_verify": [
            {"kind": "path_absent", "path": "RAM:atest/lifecycle-sim/"},
            {"kind": "memory_restored"},
        ],
    }
    pos_defn = load_and_validate(pos_raw)
    res_pos = runner.run(pos_defn)
    assert res_pos.functional == FunctionalVerdict.PASS, res_pos.messages
    assert res_pos.infrastructure == InfrastructureOutcome.COMPLETED

    # Wrong expected Fast RAM bound -> clean FunctionalVerdict.FAIL!
    neg_raw = {
        **pos_raw,
        "id": "sim-avail-wrong-bound",
        "assertions": [
            {
                "kind": "avail_memory_table_valid",
                "min_fast_maximum": 536870912,
            }
        ],
    }
    neg_defn = load_and_validate(neg_raw)
    res_neg = runner.run(neg_defn)
    assert res_neg.functional == FunctionalVerdict.FAIL
    assert res_neg.infrastructure == InfrastructureOutcome.COMPLETED
