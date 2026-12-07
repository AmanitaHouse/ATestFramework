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
import re
import shutil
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
from atestframework.admit import host_authority
from atestframework.admit.disposable_registry import (
    ACTIVE_OBJECTIVE_ENV,
    LEGACY_DISPOSABLE_MACHINE_ID,
    LEGACY_DISPOSABLE_PORT,
    TARGET_REGISTRY_ENV,
    DisposableTargetRegistration,
    DisposableTargetRegistry,
    EmulatorConfigVerification,
    ObjectiveAuthorisationGrant,
    ProvisioningProvenance,
    ReadOnlyMediaRef,
    TargetAdmissionError,
    WritableStorageMount,
    canonicalise_host_path,
    get_emulator_verifier,
    inspect_disposition_readonly,
    inspect_registered_disposition,
    register_emulator_verifier,
    verify_live_session_target_admission,
    verify_no_state_dir_bypass,
    verify_prelaunch_target_admission,
)
from atestframework.admit.host_authority import (
    ProtectedTargetDeclaration,
    establish_host_authority,
)
from atestframework.admit.registered_binding import (
    RegisteredLoopbackBinding,
    attach_binding_to_run,
    bind_registered_loopback_run,
    is_genuine_binding,
    require_bound_loopback_contact,
    revoke_binding,
)
from atestframework.admit.gates import AdmissionError
from atestframework.amiga_dos_oracle import (
    AVAIL_COMMAND_ABSOLUTE,
    ORACLE_COMMAND_ABSOLUTE,
    ORACLE_STDOUT,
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

# The real platform probes, captured before the isolation fixture replaces them.
_REAL_AUTHORITY_FILE_PATH = host_authority.authority_file_path
_REAL_PACKAGE_FAMILY = host_authority._interpreter_package_family
_STORE_PACKAGE = "PythonSoftwareFoundation.Python.3.13_qbz5n2kfra8p0"


@pytest.fixture
def tmp_path(tmp_path: Path) -> Path:
    # Registered paths must be canonical; CI temp dirs may use 8.3 short names.
    return tmp_path.resolve()


@pytest.fixture(autouse=True)
def _isolated_host_authority(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the per-user host authority anchor at a per-test location.

    The interpreter is treated as unpackaged and outside WSL, and package-private
    copies are looked for under the test directory, whatever runs the tests.
    """
    anchor = tmp_path / "host-authority" / host_authority.AUTHORITY_FILENAME
    monkeypatch.setattr(host_authority, "authority_file_path", lambda: anchor)
    monkeypatch.setattr(host_authority, "_interpreter_package_family", lambda: None)
    monkeypatch.setattr(
        host_authority, "_package_private_root", lambda: tmp_path / "isolated-packages"
    )
    monkeypatch.setattr(host_authority, "_running_under_wsl", lambda: False)
    monkeypatch.delenv(TARGET_REGISTRY_ENV, raising=False)
    monkeypatch.delenv(ACTIVE_OBJECTIVE_ENV, raising=False)
    return anchor


class _FixtureHarness:
    """Reusable synthetic target-registry builder for isolated unit tests.

    Establishes the host authority with a held legacy target declared from a
    WinUAE configuration mounting its DH0/DH1, exactly as on a real host.
    """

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
        (self.amigent_stub / "amigent").mkdir(parents=True, exist_ok=True)
        (self.amigent_stub / "amigent" / "__init__.py").write_text("", encoding="utf-8")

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
        self.held_uae = _write_clean_uae(
            self.held_root / "held-legacy.uae",
            rom_path=self.rom_file,
            dh0_dir=self.held_dh0,
            dh1_dir=self.held_dh1,
        )
        self.held_declaration = ProtectedTargetDeclaration(
            machine_id=LEGACY_DISPOSABLE_MACHINE_ID,
            endpoint_port=LEGACY_DISPOSABLE_PORT,
            authoritative_disposition_dir=str(self.held_disp_dir),
            config_paths=(str(self.held_uae),),
            writable_paths=(str(self.held_dh0), str(self.held_dh1)),
        )
        establish_host_authority(
            self.registry_dir,
            protected_targets=(self.held_declaration,),
            completeness_scan_roots=(str(tmp_path),),
        )
        self.registry = DisposableTargetRegistry()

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
        uae_dir: Path | None = None,
        adapters: tuple[str, ...] = ("disposable_lifecycle",),
        caps: tuple[str, ...] = DEFAULT_CAPS,
    ) -> tuple[DisposableTargetRegistration, Path]:
        troot = self.base / "targets" / machine_id
        dh0 = dh0_dir or (troot / "DH0")
        dh1 = dh1_dir or (troot / "DH1")
        dh0.mkdir(parents=True, exist_ok=True)
        dh1.mkdir(parents=True, exist_ok=True)
        key_file = troot / "amigent.key"
        key_file.parent.mkdir(parents=True, exist_ok=True)
        key_file.write_text("test-secret-key-indep\n", encoding="utf-8")
        uae_path = (uae_dir or troot) / f"{machine_id}.uae"
        uae_path.parent.mkdir(parents=True, exist_ok=True)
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
                permitted_execute_ops=("observe_application_lifecycle",),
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
            permitted_capabilities=caps,
            permitted_adapters=adapters,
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
    with pytest.raises(TargetAdmissionError, match="hard link"):
        harness.registry.register(reg_hl)
    # The second name also invalidates the original registration's boundary.
    with pytest.raises(TargetAdmissionError, match="hard link"):
        verify_prelaunch_target_admission(
            harness.registry,
            machine_id=reg1.machine_id,
            objective_id="INDEPENDENT_DISPOSABLE_TARGET_ADMISSION",
        )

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
        with pytest.raises(TargetAdmissionError, match="alias"):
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
        with pytest.raises(TargetAdmissionError, match="alias"):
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
            record_file = (
                Path(reg.authoritative_disposition_dir) / "targets" / f"{reg.machine_id}.json"
            )
            clean_bytes = record_file.read_bytes()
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
                # A missing record is lost state, even for the active run's own lock.
                record_file.unlink()
                with pytest.raises(TargetAdmissionError, match="missing"):
                    verify_live_session_target_admission(
                        harness.registry,
                        machine_id=reg.machine_id,
                        allow_active_self_lock=True,
                    )
                # Restore the initialised CLEAN record for the remainder of the test.
                record_file.write_bytes(clean_bytes)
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
    )
    with pytest.raises(AdapterError, match="not bound"):
        echo_adapter.capture_baseline()

    dos_adapter = PhysicalDosRegressionAdapter(
        host="127.0.0.1",
        port=16899,
        roster="127.0.0.1",
        key="dummy",
        amigent_src=harness.amigent_stub,
        objective_authorised=True,
    )
    with pytest.raises(AdapterError, match="not bound"):
        dos_adapter.capture_baseline()

    cov_adapter = PhysicalNativeCoverageAdapter(
        host="127.0.0.1",
        port=16899,
        roster="127.0.0.1",
        key="dummy",
        amigent_src=harness.amigent_stub,
        objective_authorised=True,
    )
    with pytest.raises(AdapterError, match="not bound"):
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


# ---------------------------------------------------------------------------
# Correction pass regressions (PR #42 hold): authority, initialisation,
# fail-closed protection, adapter binding.
# ---------------------------------------------------------------------------

_OBJECTIVE = "INDEPENDENT_DISPOSABLE_TARGET_ADMISSION"


def _write_json(path: Path, data: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _lifecycle_test(tmp_path: Path) -> Path:
    return _write_json(
        tmp_path / "lifecycle-test.json",
        {
            "id": "authority-check",
            "description": "lifecycle admission check",
            "environment": "workbench",
            "required_capabilities": ["lifecycle.application"],
            "safety": {"write_scope": "ram_volatile"},
            "execute": [{"op": "observe_application_lifecycle"}],
            "assertions": [{"kind": "always_pass"}],
        },
    )


def test_no_host_authority_refuses_admission(tmp_path: Path):
    with pytest.raises(TargetAdmissionError, match="no authoritative host registry"):
        DisposableTargetRegistry()
    with pytest.raises(TargetAdmissionError, match="no authoritative host registry"):
        DisposableTargetRegistry(tmp_path / "some-registry")


def test_consumer_registry_roots_cannot_establish_alternative_authority(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    harness = _FixtureHarness(tmp_path)
    reg, _ = harness.build_registration("amigaos31-root-a", port=_free_port())
    harness.registry.register(reg)
    DispositionStore(Path(reg.authoritative_disposition_dir)).mark_tainted(
        reg.machine_id, reason="held for cross-root test", run_id="run-held"
    )
    held_file = Path(reg.authoritative_disposition_dir) / "targets" / f"{reg.machine_id}.json"
    held_bytes = held_file.read_bytes()

    # A second root holding a duplicate registration of the same machine that
    # points at a fresh, CLEAN-looking disposition directory.
    other_root = tmp_path / "consumer-registry"
    fresh_disp = tmp_path / "fresh-disposition"
    dup = {**reg.to_dict(), "authoritative_disposition_dir": str(fresh_disp)}
    _write_json(other_root / "targets" / f"{reg.machine_id}.json", dup)

    with pytest.raises(TargetAdmissionError, match="not the authoritative host registry"):
        DisposableTargetRegistry(other_root)

    monkeypatch.setenv(TARGET_REGISTRY_ENV, str(other_root))
    with pytest.raises(TargetAdmissionError, match=TARGET_REGISTRY_ENV):
        DisposableTargetRegistry()
    monkeypatch.delenv(TARGET_REGISTRY_ENV)

    # Session CLI refuses the alternative root before launch.
    common = ["--target", reg.machine_id, "--objective", _OBJECTIVE, "--registry-dir", str(other_root)]
    assert session_cli_main(["verify-prelaunch", *common]) == 1
    assert session_cli_main(["run", *common, "--", sys.executable, "-c", "pass"]) == 2

    # Consumer target configuration naming the alternative root is refused.
    cfg = _write_json(
        tmp_path / "alt-root-target.json",
        {
            "adapter": "disposable_lifecycle",
            "registered_target": reg.machine_id,
            "registry_dir": str(other_root),
            "adapter_options": {"amigent_src": str(harness.amigent_stub)},
        },
    )
    assert cli_main(["run", str(_lifecycle_test(tmp_path)), "--target-config", str(cfg)]) == 1
    # registry_dir is refused even without registered_target.
    cfg_plain = _write_json(
        tmp_path / "alt-root-plain.json",
        {"adapter": "simulated", "registry_dir": str(other_root)},
    )
    assert cli_main(["run", str(_lifecycle_test(tmp_path)), "--target-config", str(cfg_plain)]) == 1

    # The authority cannot be re-anchored to the consumer root.
    with pytest.raises(TargetAdmissionError, match="re-anchoring"):
        establish_host_authority(other_root)

    # Nothing was created for the bypass, and the held record is unchanged.
    assert not fresh_disp.exists()
    assert held_file.read_bytes() == held_bytes


def test_duplicate_registration_within_authority_refused(tmp_path: Path):
    harness = _FixtureHarness(tmp_path)
    reg, uae = harness.build_registration("amigaos31-dup-a", port=_free_port())
    harness.registry.register(reg)

    # Same configuration under a new identity.
    same_cfg = DisposableTargetRegistration(
        **{**reg.__dict__, "machine_id": "amigaos31-dup-b", "endpoint_port": _free_port(),
           "authoritative_disposition_dir": str(tmp_path / "dup-b-disp")}
    )
    with pytest.raises(TargetAdmissionError, match="config_path aliases|shares/aliases"):
        harness.registry.register(same_cfg)

    # Same authoritative disposition under a new identity.
    other, _ = harness.build_registration(
        "amigaos31-dup-c",
        port=_free_port(),
        disp_dir=Path(reg.authoritative_disposition_dir),
    )
    with pytest.raises(TargetAdmissionError, match="authoritative_disposition_dir overlaps"):
        harness.registry.register(other)


def test_registration_initialises_disposition_durably(tmp_path: Path):
    harness = _FixtureHarness(tmp_path)
    reg, _ = harness.build_registration("amigaos31-init", port=_free_port())
    stored = harness.registry.register(reg)
    assert stored.disposition_initialised_at

    record = json.loads(
        (Path(reg.authoritative_disposition_dir) / "targets" / f"{reg.machine_id}.json").read_text(
            encoding="utf-8"
        )
    )
    assert record["disposition"] == "CLEAN"
    binding = record["registration_binding"]
    assert binding["machine_id"] == reg.machine_id
    assert binding["initialised_at"] == stored.disposition_initialised_at
    assert Path(binding["registry_root"]) == harness.registry.root
    ok, reason, disp = inspect_registered_disposition(
        harness.registry.load(reg.machine_id), registry_root=harness.registry.root
    )
    assert ok and disp == TargetDisposition.CLEAN, reason

    # Binding survives later transitions written through DispositionStore.
    DispositionStore(Path(reg.authoritative_disposition_dir)).mark_tainted(
        reg.machine_id, reason="later taint", run_id="r1"
    )
    again = json.loads(
        (Path(reg.authoritative_disposition_dir) / "targets" / f"{reg.machine_id}.json").read_text(
            encoding="utf-8"
        )
    )
    assert again["registration_binding"] == binding


def test_registration_refuses_existing_disposition_state(tmp_path: Path):
    harness = _FixtureHarness(tmp_path)
    disp = tmp_path / "pre-existing-disp"
    DispositionStore(disp).mark_tainted("amigaos31-preexist", reason="old", run_id="old-run")
    before = (disp / "targets" / "amigaos31-preexist.json").read_bytes()
    reg, _ = harness.build_registration("amigaos31-preexist", port=_free_port(), disp_dir=disp)
    with pytest.raises(TargetAdmissionError, match="already holds disposition state"):
        harness.registry.register(reg)
    assert (disp / "targets" / "amigaos31-preexist.json").read_bytes() == before
    assert not (harness.registry_dir / "targets" / "amigaos31-preexist.json").exists()


@pytest.mark.parametrize("damage", ["record_missing", "dir_missing", "corrupt", "unbound"])
def test_lost_or_corrupt_established_state_never_defaults_clean(tmp_path: Path, damage: str):
    harness = _FixtureHarness(tmp_path)
    reg, _ = harness.build_registration("amigaos31-lost", port=_free_port())
    harness.registry.register(reg)
    disp = Path(reg.authoritative_disposition_dir)
    record = disp / "targets" / f"{reg.machine_id}.json"
    if damage == "record_missing":
        record.unlink()
        needle = "missing"
    elif damage == "dir_missing":
        import shutil

        shutil.rmtree(disp)
        needle = "missing"
    elif damage == "corrupt":
        record.write_text("{not json", encoding="utf-8")
        needle = "corrupt"
    else:
        data = json.loads(record.read_text(encoding="utf-8"))
        data.pop("registration_binding")
        record.write_text(json.dumps(data), encoding="utf-8")
        needle = "registration binding"

    with pytest.raises(TargetAdmissionError, match=needle):
        verify_prelaunch_target_admission(
            harness.registry, machine_id=reg.machine_id, objective_id=_OBJECTIVE
        )
    rc = cli_main(
        [
            "run",
            str(_lifecycle_test(tmp_path)),
            "--target-config",
            str(
                _write_json(
                    tmp_path / "lost-target.json",
                    {
                        "adapter": "disposable_lifecycle",
                        "registered_target": reg.machine_id,
                        "adapter_options": {"amigent_src": str(harness.amigent_stub)},
                    },
                )
            ),
        ]
    )
    assert rc == 1
    # Refusal never recreates state.
    if damage in {"record_missing", "dir_missing"}:
        assert not record.exists()
    if damage == "dir_missing":
        assert not disp.exists()


def test_relocated_or_uninitialised_registration_refused(tmp_path: Path):
    import shutil

    harness = _FixtureHarness(tmp_path)
    reg, _ = harness.build_registration("amigaos31-moved", port=_free_port())
    harness.registry.register(reg)
    reg_file = harness.registry_dir / "targets" / f"{reg.machine_id}.json"

    # Copy established CLEAN state elsewhere and repoint the registration at it.
    moved = tmp_path / "moved-disposition"
    shutil.copytree(reg.authoritative_disposition_dir, moved)
    data = json.loads(reg_file.read_text(encoding="utf-8"))
    original = dict(data)
    data["authoritative_disposition_dir"] = str(moved)
    reg_file.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(TargetAdmissionError, match="relocated"):
        verify_prelaunch_target_admission(
            harness.registry, machine_id=reg.machine_id, objective_id=_OBJECTIVE
        )

    # Registration written before durable initialisation (pre-correction form).
    legacy = dict(original)
    legacy["disposition_initialised_at"] = ""
    reg_file.write_text(json.dumps(legacy), encoding="utf-8")
    with pytest.raises(TargetAdmissionError, match="without durable disposition initialisation"):
        verify_prelaunch_target_admission(
            harness.registry, machine_id=reg.machine_id, objective_id=_OBJECTIVE
        )


def test_protected_boundaries_fail_closed(tmp_path: Path, _isolated_host_authority: Path):
    held = tmp_path / "held"
    (held / "DH0").mkdir(parents=True)
    (held / "DH1").mkdir(parents=True)
    rom = tmp_path / "rom.bin"
    rom.write_bytes(b"ROM" * 100)
    cfg = _write_clean_uae(held / "held.uae", rom_path=rom, dh0_dir=held / "DH0", dh1_dir=held / "DH1")
    disp = held / "disposition"
    scan = (str(tmp_path),)
    decl = dict(
        machine_id=LEGACY_DISPOSABLE_MACHINE_ID,
        endpoint_port=LEGACY_DISPOSABLE_PORT,
        authoritative_disposition_dir=str(disp),
        config_paths=(str(cfg),),
        writable_paths=(str(held / "DH0"), str(held / "DH1")),
    )
    # Historical disposition record absent: boundary unverifiable.
    with pytest.raises(TargetAdmissionError, match="unverifiable protected storage boundary"):
        establish_host_authority(
            tmp_path / "reg",
            protected_targets=(ProtectedTargetDeclaration(**decl),),
            completeness_scan_roots=scan,
        )
    DispositionStore(disp).mark_tainted(LEGACY_DISPOSABLE_MACHINE_ID, reason="held", run_id="h1")

    # Declared writable storage that does not match what the configuration mounts.
    partial = ProtectedTargetDeclaration(**{**decl, "writable_paths": (str(held / "DH0"),)})
    with pytest.raises(TargetAdmissionError, match="does not match configuration-mounted"):
        establish_host_authority(
            tmp_path / "reg", protected_targets=(partial,), completeness_scan_roots=scan
        )

    # Configuration that includes another configuration file.
    inc = _write_clean_uae(
        held / "include.uae",
        rom_path=rom,
        dh0_dir=held / "DH0",
        dh1_dir=held / "DH1",
        extra_lines=[f"config_hardware_path={cfg}"],
    )
    with pytest.raises(TargetAdmissionError, match="config_include_refused"):
        establish_host_authority(
            tmp_path / "reg",
            protected_targets=(ProtectedTargetDeclaration(**{**decl, "config_paths": (str(inc),)}),),
            completeness_scan_roots=scan,
        )
    assert not _isolated_host_authority.exists()
    inc.unlink()

    # Once established, a later loss of the held record refuses all admission.
    establish_host_authority(
        tmp_path / "reg",
        protected_targets=(ProtectedTargetDeclaration(**decl),),
        completeness_scan_roots=scan,
    )
    DisposableTargetRegistry()
    record = disp / "targets" / f"{LEGACY_DISPOSABLE_MACHINE_ID}.json"
    saved = record.read_bytes()
    record.unlink()
    with pytest.raises(TargetAdmissionError, match="unverifiable protected storage boundary"):
        DisposableTargetRegistry()
    record.write_bytes(saved)


def test_nested_hard_links_and_writable_overlap_with_records_refused(tmp_path: Path):
    harness = _FixtureHarness(tmp_path)
    # Target A keeps its configuration outside its own writable storage.
    reg_a, _ = harness.build_registration(
        "amigaos31-rec-a", port=_free_port(), uae_dir=tmp_path / "configs" / "a"
    )
    harness.registry.register(reg_a)

    # Nested hard link inside a writable mount.
    outside = tmp_path / "outside.bin"
    outside.write_bytes(b"outside")
    dh0_hl = tmp_path / "hl-dh0"
    (dh0_hl / "C").mkdir(parents=True)
    os.link(outside, dh0_hl / "C" / "Sneaky")
    reg_hl, _ = harness.build_registration("amigaos31-rec-hl", port=_free_port(), dh0_dir=dh0_hl)
    with pytest.raises(TargetAdmissionError, match="hard-linked file"):
        harness.registry.register(reg_hl)

    cases = [
        ("amigaos31-rec-cfg", tmp_path / "configs" / "a", "'amigaos31-rec-a' configuration"),
        ("amigaos31-rec-disp", Path(reg_a.authoritative_disposition_dir), "disposition"),
        ("amigaos31-rec-reg", harness.registry_dir, "authoritative target registry"),
        ("amigaos31-rec-held", harness.held_root, "protected target"),
    ]
    for mid, dh1, needle in cases:
        reg_x, _ = harness.build_registration(mid, port=_free_port(), dh1_dir=dh1)
        with pytest.raises(TargetAdmissionError, match=needle):
            harness.registry.register(reg_x)

    # Own configuration inside own writable storage.
    own_dh1 = tmp_path / "own-dh1"
    reg_own, _ = harness.build_registration(
        "amigaos31-rec-own", port=_free_port(), dh1_dir=own_dh1, uae_dir=own_dh1
    )
    with pytest.raises(TargetAdmissionError, match="'amigaos31-rec-own' configuration"):
        harness.registry.register(reg_own)

    # Another target's writable storage containing the candidate's configuration.
    reg_in, _ = harness.build_registration(
        "amigaos31-rec-in", port=_free_port(), uae_dir=Path(reg_a.writable_storage[1].path) / "cfg"
    )
    with pytest.raises(TargetAdmissionError, match="lies within|shares/aliases|overlaps"):
        harness.registry.register(reg_in)


def test_configuration_aliases_refused(tmp_path: Path):
    harness = _FixtureHarness(tmp_path)
    reg, uae = harness.build_registration("amigaos31-cfg-alias", port=_free_port())

    hl_cfg = tmp_path / "hardlinked.uae"
    os.link(uae, hl_cfg)
    with pytest.raises(TargetAdmissionError, match="hard link"):
        harness.registry.register(DisposableTargetRegistration(**{**reg.__dict__, "config_path": str(hl_cfg)}))
    hl_cfg.unlink()

    link_dir = tmp_path / "cfg-link"
    if sys.platform == "win32":
        subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link_dir), str(uae.parent)],
            check=True,
            capture_output=True,
        )
    else:
        link_dir.symlink_to(uae.parent, target_is_directory=True)
    aliased = DisposableTargetRegistration(**{**reg.__dict__, "config_path": str(link_dir / uae.name)})
    with pytest.raises(TargetAdmissionError, match="alias"):
        harness.registry.register(aliased)


def _echo_runner(store_dir: Path, machine_id: str, port: int, stub: Path):
    from atestframework.lifecycle.runner import LifecycleRunner

    adapter = PhysicalEchoShellAdapter(
        host="127.0.0.1",
        port=port,
        roster="127.0.0.1",
        key="dummy",
        amigent_src=stub,
        objective_authorised=True,
        require_tls=False,
        expected_machine_id=machine_id,
        authorised_objective_id=_OBJECTIVE,
    )
    runner = LifecycleRunner(
        DispositionStore(store_dir), adapter, target_id=machine_id, machine_id=machine_id
    )
    return runner, adapter


def _echo_defn(caps=("obs.amiga_dos_command", "sim.baseline")):
    return load_and_validate(
        {
            "id": "echo-binding",
            "description": "loopback binding check",
            "environment": "workbench",
            "required_capabilities": list(caps),
            "resources": {"min_free_bytes": 0, "max_scratch_bytes": 4096},
            "safety": {"write_scope": "ram_volatile"},
            "execute": [{"op": "observe_amiga_dos_command", "command": ORACLE_COMMAND_ABSOLUTE}],
            "assertions": [
                {"kind": "output_equals", "value": ORACLE_STDOUT},
                {"kind": "return_code_equals", "value": 0},
            ],
            "evidence": [{"kind": "stdout"}, {"kind": "baseline"}],
        }
    )


def test_real_target_adapter_runs_bind_authoritative_disposition_and_grant(tmp_path: Path):
    harness = _FixtureHarness(tmp_path)
    port = _free_port()
    grant_echo = ObjectiveAuthorisationGrant(
        objective_id=_OBJECTIVE,
        authorised_under="ADR-0012",
        permitted_capabilities=DEFAULT_CAPS,
        allowed_commands=(ORACLE_COMMAND_ABSOLUTE,),
        permitted_execute_ops=("observe_amiga_dos_command",),
    )
    reg, _ = harness.build_registration(
        "amigaos31-bind",
        port=port,
        grants=(grant_echo,),
        adapters=("disposable_lifecycle", "confined_echo_shell"),
    )
    harness.registry.register(reg)
    auth_dir = Path(reg.authoritative_disposition_dir)

    def run(store_dir: Path, defn):
        runner, adapter = _echo_runner(store_dir, reg.machine_id, port, harness.amigent_stub)
        res = runner.run(defn)
        return res, adapter

    # Consumer-chosen store: refused before any contact.
    res, adapter = run(tmp_path / "consumer-state", _echo_defn())
    assert res.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert any("disposition bypass refused" in m for m in res.messages), res.messages
    assert adapter._contact_count == 0

    # Authoritative store but a capability outside the grant.
    res, adapter = run(
        auth_dir, _echo_defn(caps=("obs.amiga_dos_command", "sim.baseline", "sim.exec"))
    )
    assert res.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert any(re.search("not permitted|exceed", m) for m in res.messages), res.messages
    assert adapter._contact_count == 0

    # Within scope: binding succeeds, yet contact still needs a live ManagedSession.
    res, adapter = run(auth_dir, _echo_defn())
    assert res.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert any("managed session" in m for m in res.messages), res.messages
    assert adapter._contact_count == 0

    # Adapter not permitted for the registration.
    reg2, _ = harness.build_registration("amigaos31-bind-2", port=_free_port())
    harness.registry.register(reg2)
    runner, adapter = _echo_runner(
        Path(reg2.authoritative_disposition_dir), reg2.machine_id, reg2.endpoint_port, harness.amigent_stub
    )
    res = runner.run(_echo_defn())
    assert res.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert any("not permitted for target" in m for m in res.messages), res.messages


def test_outside_session_refusal_reaches_session_gate_only_with_objective(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """A consumer names no objective; only ``session.cli run`` sets it.

    Outside a session the objective gate refuses first, so the managed-session
    gate is reached only when the objective is named.
    """
    from atestframework.lifecycle.runner import LifecycleRunner

    harness = _FixtureHarness(tmp_path)
    port = _free_port()
    grant_echo = ObjectiveAuthorisationGrant(
        objective_id=_OBJECTIVE,
        authorised_under="ADR-0012",
        permitted_capabilities=DEFAULT_CAPS,
        allowed_commands=(ORACLE_COMMAND_ABSOLUTE,),
        permitted_execute_ops=("observe_amiga_dos_command",),
    )
    reg, _ = harness.build_registration(
        "amigaos31-gate-order",
        port=port,
        grants=(grant_echo,),
        adapters=("disposable_lifecycle", "confined_echo_shell"),
    )
    harness.registry.register(reg)

    def run():
        adapter = PhysicalEchoShellAdapter(
            host="127.0.0.1",
            port=port,
            roster="127.0.0.1",
            key="dummy",
            amigent_src=harness.amigent_stub,
            objective_authorised=True,
            require_tls=False,
            expected_machine_id=reg.machine_id,
        )
        runner = LifecycleRunner(
            DispositionStore(Path(reg.authoritative_disposition_dir)),
            adapter,
            target_id=reg.machine_id,
            machine_id=reg.machine_id,
        )
        return runner.run(_echo_defn()), adapter

    res, adapter = run()
    assert res.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert any("missing objective authorisation" in m for m in res.messages), res.messages
    assert not any("managed session verification failed" in m for m in res.messages)
    assert adapter._contact_count == 0

    monkeypatch.setenv(ACTIVE_OBJECTIVE_ENV, _OBJECTIVE)
    res, adapter = run()
    assert res.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert any("managed session verification failed" in m for m in res.messages), res.messages
    assert adapter._contact_count == 0


def test_reclamation_diagnostic_outside_session_reaches_session_gate_without_contact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """``diagnose_reclamation`` is admitted only through the grant and the session gate."""
    from atestframework.adapt.amigent.disposable_lifecycle_adapter import (
        DisposableLifecycleAdapter,
    )
    from atestframework.lifecycle.runner import LifecycleRunner

    spec = json.loads(
        (
            ROOT / "examples" / "amigaos31-independent-consumer" / "specs"
            / "reclamation_diagnosis.json"
        ).read_text(encoding="utf-8")
    )
    defn = load_and_validate(spec)
    harness = _FixtureHarness(tmp_path)

    def run(machine: str, grant: ObjectiveAuthorisationGrant):
        port = _free_port()
        reg, _ = harness.build_registration(
            machine,
            port=port,
            grants=(grant,),
            caps=(*DEFAULT_CAPS, "diag.reclamation"),
            adapters=("disposable_lifecycle", "confined_echo_shell"),
        )
        harness.registry.register(reg)
        adapter = DisposableLifecycleAdapter(
            host="127.0.0.1",
            port=port,
            roster="127.0.0.1",
            key="dummy",
            amigent_src=harness.amigent_stub,
            objective_authorised=True,
            registration=reg,
        )
        runner = LifecycleRunner(
            DispositionStore(Path(reg.authoritative_disposition_dir)),
            adapter,
            target_id=reg.machine_id,
            machine_id=reg.machine_id,
        )
        return runner.run(defn), adapter

    monkeypatch.setenv(ACTIVE_OBJECTIVE_ENV, _OBJECTIVE)
    lifecycle_only = ObjectiveAuthorisationGrant(
        objective_id=_OBJECTIVE,
        authorised_under="ADR-0012",
        permitted_capabilities=(*DEFAULT_CAPS, "diag.reclamation"),
        allowed_commands=(AVAIL_COMMAND_ABSOLUTE,),
        permitted_execute_ops=("observe_application_lifecycle",),
    )
    res, adapter = run("amigaos31-diag-ungranted", lifecycle_only)
    assert res.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert any("diagnose_reclamation" in m for m in res.messages), res.messages
    assert adapter._contact_count == 0

    granted = ObjectiveAuthorisationGrant(
        objective_id=_OBJECTIVE,
        authorised_under="ADR-0012",
        permitted_capabilities=(*DEFAULT_CAPS, "diag.reclamation"),
        allowed_commands=(AVAIL_COMMAND_ABSOLUTE,),
        permitted_execute_ops=("observe_application_lifecycle", "diagnose_reclamation"),
        max_reclaim_tolerance_bytes=64,
    )
    res, adapter = run("amigaos31-diag-granted", granted)
    assert res.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert any("managed session verification failed" in m for m in res.messages), res.messages
    assert adapter._contact_count == 0


def test_execute_operation_outside_grant_refused(tmp_path: Path):
    harness = _FixtureHarness(tmp_path)
    reg, _ = harness.build_registration(
        "amigaos31-ops", port=_free_port(), adapters=("disposable_lifecycle", "confined_echo_shell")
    )
    harness.registry.register(reg)
    with pytest.raises(TargetAdmissionError, match="execute operation 'observe_amiga_dos_command'"):
        bind_registered_loopback_run(
            adapter_name="confined_echo_shell",
            host="127.0.0.1",
            port=reg.endpoint_port,
            store=DispositionStore(Path(reg.authoritative_disposition_dir)),
            ownership_id=reg.machine_id,
            defn=_echo_defn(),
            objective_id=_OBJECTIVE,
        )


def test_command_outside_grant_refused(tmp_path: Path):
    harness = _FixtureHarness(tmp_path)
    grant = ObjectiveAuthorisationGrant(
        objective_id=_OBJECTIVE,
        authorised_under="ADR-0012",
        permitted_capabilities=DEFAULT_CAPS,
        allowed_commands=(AVAIL_COMMAND_ABSOLUTE,),
        permitted_execute_ops=("observe_amiga_dos_command",),
    )
    reg, _ = harness.build_registration(
        "amigaos31-cmd",
        port=_free_port(),
        grants=(grant,),
        adapters=("disposable_lifecycle", "confined_echo_shell"),
    )
    harness.registry.register(reg)
    with pytest.raises(TargetAdmissionError, match="command"):
        bind_registered_loopback_run(
            adapter_name="confined_echo_shell",
            host="127.0.0.1",
            port=reg.endpoint_port,
            store=DispositionStore(Path(reg.authoritative_disposition_dir)),
            ownership_id=reg.machine_id,
            defn=_echo_defn(),
            objective_id=_OBJECTIVE,
        )


def test_forged_binding_and_unbound_contact_refused(tmp_path: Path):
    harness = _FixtureHarness(tmp_path)
    reg, _ = harness.build_registration("amigaos31-forged", port=_free_port())
    harness.registry.register(reg)
    adapter = PhysicalEchoShellAdapter(
        host="127.0.0.1",
        port=reg.endpoint_port,
        roster="127.0.0.1",
        key="dummy",
        amigent_src=harness.amigent_stub,
        objective_authorised=True,
        require_tls=False,
    )
    adapter.registered_loopback_binding = RegisteredLoopbackBinding(
        machine_id=reg.machine_id,
        adapter_name="confined_echo_shell",
        objective_id=_OBJECTIVE,
        registry_root=str(harness.registry.root),
        authoritative_disposition_dir=reg.authoritative_disposition_dir,
        endpoint_host="127.0.0.1",
        endpoint_port=reg.endpoint_port,
    )
    with pytest.raises(AdapterError, match="not bound"):
        adapter.capture_baseline()
    assert adapter._contact_count == 0


# ---------------------------------------------------------------------------
# Run- and session-scoped admission: bindings are revoked when the run ends
# ---------------------------------------------------------------------------


class _ProbeStop(Exception):
    pass


class _ProbeCancel(BaseException):
    pass


class _GateProbeEchoAdapter(PhysicalEchoShellAdapter):
    """Echo adapter whose first measurement passes the real contact gate, then stops.

    No network contact occurs: the probe records the admitted gate and the
    binding it held, then ends the run by the configured path.
    """

    def __init__(self, *args, finish: str = "error", **kwargs):
        super().__init__(*args, **kwargs)
        self.finish = finish
        self.gate_admitted = 0
        self.retained_binding = None

    def validate_run_scope(self, defn):
        super().validate_run_scope(defn)
        self.retained_binding = self.registered_loopback_binding
        if self.finish == "refuse":
            raise AdmissionError("probe scope refusal", test_specific=True)

    def read_resources(self):
        self._enforce_loopback_admission()
        self.gate_admitted += 1
        if self.finish == "cancel":
            raise _ProbeCancel("probe cancellation")
        raise _ProbeStop("probe stops after an admitted contact gate")


def _bound_live_registration(harness: "_FixtureHarness", mid: str):
    grant = ObjectiveAuthorisationGrant(
        objective_id=_OBJECTIVE,
        authorised_under="ADR-0012",
        permitted_capabilities=DEFAULT_CAPS,
        allowed_commands=(ORACLE_COMMAND_ABSOLUTE,),
        permitted_execute_ops=("observe_amiga_dos_command",),
    )
    reg, _ = harness.build_registration(
        mid,
        emulator_kind="fake_winuae",
        emulator_exe=harness.fake_exe,
        port=_free_port(),
        grants=(grant,),
        adapters=("disposable_lifecycle", "confined_echo_shell"),
    )
    harness.registry.register(reg)
    return reg


def _live_session_spec(reg, record_dir: Path) -> SessionSpec:
    return SessionSpec(
        name=f"test-{reg.machine_id}",
        argv=[sys.executable, str(FAKE_EMULATOR), "--port", str(reg.endpoint_port)],
        record_dir=record_dir,
        endpoint=Endpoint("127.0.0.1", reg.endpoint_port),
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
            "objective_id": _OBJECTIVE,
        },
    )


def _probe_runner(reg, stub: Path, finish: str):
    from atestframework.lifecycle.runner import LifecycleRunner

    adapter = _GateProbeEchoAdapter(
        host="127.0.0.1",
        port=reg.endpoint_port,
        roster="127.0.0.1",
        key="dummy",
        amigent_src=stub,
        objective_authorised=True,
        require_tls=False,
        expected_machine_id=reg.machine_id,
        authorised_objective_id=_OBJECTIVE,
        finish=finish,
    )
    runner = LifecycleRunner(
        DispositionStore(Path(reg.authoritative_disposition_dir)),
        adapter,
        target_id=reg.machine_id,
        machine_id=reg.machine_id,
    )
    return runner, adapter


def _assert_post_run_contact_refused(adapter: _GateProbeEchoAdapter, reg) -> None:
    retained = adapter.retained_binding
    assert retained is not None
    assert adapter.registered_loopback_binding is None
    assert not is_genuine_binding(retained)
    # The adapter itself, and a retained reference re-installed on it, are refused.
    with pytest.raises(AdapterError, match="not bound"):
        adapter.capture_baseline()
    adapter.registered_loopback_binding = retained
    with pytest.raises(AdapterError, match="revoked"):
        adapter.capture_baseline()
    with pytest.raises(TargetAdmissionError, match="revoked"):
        require_bound_loopback_contact(
            host="127.0.0.1",
            port=reg.endpoint_port,
            adapter_name="confined_echo_shell",
            binding=retained,
            pre_run_admission=True,
        )
    assert adapter._contact_count == 0


@pytest.mark.skipif(not plat.SUPPORTED, reason="ManagedSession requires Windows or Linux")
def test_binding_revoked_on_every_run_exit_and_post_run_contact_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    harness = _FixtureHarness(tmp_path)
    for finish in ("error", "refuse", "cancel"):
        reg = _bound_live_registration(harness, f"amigaos31-revoke-{finish}")
        spec = _live_session_spec(reg, tmp_path / f"sessions-{finish}")
        with ManagedSession(spec) as session:
            monkeypatch.setenv(SESSION_RECORD_ENV, str(session.record_path))
            runner, adapter = _probe_runner(reg, harness.amigent_stub, finish)
            if finish == "cancel":
                with pytest.raises(_ProbeCancel):
                    runner.run(_echo_defn())
            else:
                res = runner.run(_echo_defn())
                if finish == "error":
                    assert res.infrastructure == InfrastructureOutcome.INTERRUPTED
                    assert any("probe stops" in m for m in res.messages), res.messages
                else:
                    assert res.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
            # The gate admitted contact only inside the run (never on refusal).
            assert adapter.gate_admitted == (0 if finish == "refuse" else 1)
            # Same live session, same registration: the run has ended, so the
            # previously authorised adapter can no longer contact the target.
            _assert_post_run_contact_refused(adapter, reg)
        monkeypatch.delenv(SESSION_RECORD_ENV, raising=False)
        assert session.teardown_report is not None and session.teardown_report.verified


@pytest.mark.skipif(not plat.SUPPORTED, reason="ManagedSession requires Windows or Linux")
def test_binding_scoped_to_active_run_and_bound_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    harness = _FixtureHarness(tmp_path)
    reg = _bound_live_registration(harness, "amigaos31-scope")
    store = DispositionStore(Path(reg.authoritative_disposition_dir))

    def bind():
        return bind_registered_loopback_run(
            adapter_name="confined_echo_shell",
            host="127.0.0.1",
            port=reg.endpoint_port,
            store=store,
            ownership_id=reg.machine_id,
            defn=_echo_defn(),
            objective_id=_OBJECTIVE,
        )

    def contact(binding, **kw):
        return require_bound_loopback_contact(
            host="127.0.0.1",
            port=reg.endpoint_port,
            adapter_name="confined_echo_shell",
            binding=binding,
            **kw,
        )

    # Outside any managed session, binding itself is refused.
    monkeypatch.delenv(SESSION_RECORD_ENV, raising=False)
    with pytest.raises(TargetAdmissionError, match="managed session"):
        bind()

    with ManagedSession(_live_session_spec(reg, tmp_path / "sessions-a")) as session_a:
        monkeypatch.setenv(SESSION_RECORD_ENV, str(session_a.record_path))
        binding = bind()
        assert binding.session_pid == session_a.identity.pid

        # Before attachment: scope validation only, never contact.
        assert contact(binding, pre_run_admission=True) is not None
        with pytest.raises(TargetAdmissionError, match="not attached to an active run"):
            contact(binding)

        run_id = store.begin_execution(reg.machine_id, "scope-check")
        attach_binding_to_run(binding, run_id)
        with pytest.raises(TargetAdmissionError, match="already attached"):
            attach_binding_to_run(binding, "another-run")
        assert contact(binding).session_pid == session_a.identity.pid

        # The run releases its exclusion: the still-unrevoked binding is now
        # outside its active run and refused.
        store._release_exclusion_for_run(reg.machine_id, run_id)
        with pytest.raises(TargetAdmissionError, match="not the active run"):
            contact(binding)

        # A different run holding the exclusion does not revive the binding.
        other_run = store.begin_execution(reg.machine_id, "other-run")
        try:
            with pytest.raises(TargetAdmissionError, match="not the active run"):
                contact(binding)
        finally:
            store._release_exclusion_for_run(reg.machine_id, other_run)

        # Fresh binding and run for the session-scope check below.
        session_bound = bind()
        session_run = store.begin_execution(reg.machine_id, "session-scope")
        attach_binding_to_run(session_bound, session_run)
        assert contact(session_bound) is not None
    assert session_a.teardown_report is not None and session_a.teardown_report.verified

    try:
        # A replacement session on the same endpoint is not the bound session.
        with ManagedSession(_live_session_spec(reg, tmp_path / "sessions-b")) as session_b:
            monkeypatch.setenv(SESSION_RECORD_ENV, str(session_b.record_path))
            assert session_b.identity.pid != session_bound.session_pid
            with pytest.raises(TargetAdmissionError, match="is not the session"):
                contact(session_bound)
            revoke_binding(session_bound)
            with pytest.raises(TargetAdmissionError, match="revoked"):
                contact(session_bound)
        assert session_b.teardown_report is not None and session_b.teardown_report.verified
    finally:
        monkeypatch.delenv(SESSION_RECORD_ENV, raising=False)
        store._release_exclusion_for_run(reg.machine_id, session_run)


# ---------------------------------------------------------------------------
# Prepared host authority: verify the exact anchor configuration, write nothing
# ---------------------------------------------------------------------------


def _load_establish_tool():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "establish_host_admission_authority_under_test",
        ROOT / "tools" / "establish_host_admission_authority.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _establish_tool(host_state: Path, legacy_store: Path):
    """The production establishment tool, with its framework host state isolated."""
    module = _load_establish_tool()
    module.FRAMEWORK_HOST_STATE = host_state
    module.LEGACY_AUTHORITATIVE_DISPOSITION = legacy_store
    return module


def _held_declaration(tmp_path: Path) -> tuple[dict, Path, Path]:
    held = tmp_path / "held"
    (held / "DH0").mkdir(parents=True)
    (held / "DH1").mkdir(parents=True)
    rom = tmp_path / "rom.bin"
    rom.write_bytes(b"ROM" * 100)
    configs = tmp_path / "configs"
    configs.mkdir()
    cfg = _write_clean_uae(
        configs / "held.uae", rom_path=rom, dh0_dir=held / "DH0", dh1_dir=held / "DH1"
    )
    disp = held / "disposition"
    DispositionStore(disp).mark_tainted(LEGACY_DISPOSABLE_MACHINE_ID, reason="held", run_id="h1")
    decl = dict(
        machine_id=LEGACY_DISPOSABLE_MACHINE_ID,
        endpoint_port=LEGACY_DISPOSABLE_PORT,
        authoritative_disposition_dir=str(disp),
        config_paths=[str(cfg)],
        writable_paths=[str(held / "DH0"), str(held / "DH1")],
    )
    return decl, configs, rom


def _write_prepared(path: Path, root: Path, decl: dict, scan_roots: list[Path]) -> Path:
    path.write_text(
        json.dumps(
            {
                "schema": host_authority.PREPARED_SCHEMA,
                "registry_root": str(root),
                "protected_targets": [decl],
                "completeness_scan_roots": [str(p) for p in scan_roots],
            }
        ),
        encoding="utf-8",
    )
    return path


def test_verify_only_checks_exact_configuration_and_writes_nothing(
    tmp_path: Path, _isolated_host_authority: Path, capsys: pytest.CaptureFixture
):
    tool = _establish_tool(tmp_path, tmp_path / "held" / "disposition")
    decl, configs, rom = _held_declaration(tmp_path)
    root = tmp_path / "registry"
    prepared = _write_prepared(tmp_path / "prepared.json", root, decl, [tmp_path])

    # A registry root that does not exist is refused, never created.
    assert tool.main(["--config", str(prepared), "--verify-only"]) == 2
    assert "required host path does not exist" in capsys.readouterr().out
    assert not root.exists()

    root.mkdir()
    before = sorted(p for p in tmp_path.rglob("*"))
    assert tool.main(["--config", str(prepared), "--verify-only"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "verified"
    assert report["anchor_written"] is False and report["anchor_present"] is False
    assert report["anchor_payload"]["registry_root"] == str(root)
    assert report["protected_targets"][0]["verified_writable_paths"] == sorted(
        decl["writable_paths"]
    )
    assert report["scanned_configurations"] == 1
    assert not _isolated_host_authority.exists()
    assert sorted(p for p in tmp_path.rglob("*")) == before

    # An undeclared configuration mounting protected storage makes the
    # declared boundary incomplete.
    (tmp_path / "unrelated-dh1").mkdir()
    _write_clean_uae(
        configs / "other.uae",
        rom_path=rom,
        dh0_dir=Path(decl["writable_paths"][0]),
        dh1_dir=tmp_path / "unrelated-dh1",
    )
    assert tool.main(["--config", str(prepared), "--verify-only"]) == 2
    assert "incomplete protected boundary" in capsys.readouterr().out
    # Establishment applies the same check and writes no anchor either.
    assert tool.main(["--config", str(prepared)]) == 2
    assert "incomplete protected boundary" in capsys.readouterr().out
    assert not _isolated_host_authority.exists()

    # A configuration whose storage cannot be determined is refused, not skipped.
    (configs / "other.uae").unlink()
    _write_clean_uae(
        configs / "opaque.uae",
        rom_path=rom,
        dh0_dir=tmp_path / "opaque-dh0",
        dh1_dir=tmp_path / "opaque-dh1",
        extra_lines=[f"config_hardware_path={configs / 'held.uae'}"],
    )
    with pytest.raises(TargetAdmissionError, match="cannot determine the storage"):
        host_authority.prepare_host_authority(
            root,
            protected_targets=(ProtectedTargetDeclaration.from_dict(decl),),
            completeness_scan_roots=(str(tmp_path),),
        )
    assert not _isolated_host_authority.exists()


def test_prepared_authority_rejects_colliding_declarations_and_registrations(
    tmp_path: Path, _isolated_host_authority: Path
):
    harness = _FixtureHarness(tmp_path)
    reg, _ = harness.build_registration("amigaos31-prepared", port=_free_port())
    harness.registry.register(reg)
    held = harness.held_declaration

    scan = (str(tmp_path),)
    prepared = host_authority.prepare_host_authority(
        harness.registry_dir, protected_targets=(held,), completeness_scan_roots=scan
    )
    assert prepared.registered_targets == (reg.machine_id,)

    # Duplicate protected identities or ports are refused.
    with pytest.raises(TargetAdmissionError, match="repeat an identity or port"):
        host_authority.prepare_host_authority(
            harness.registry_dir, protected_targets=(held, held), completeness_scan_roots=scan
        )
    # The legacy target must keep its historical port.
    moved = ProtectedTargetDeclaration(**{**held.__dict__, "endpoint_port": 16899})
    with pytest.raises(TargetAdmissionError, match="must be declared on port"):
        host_authority.prepare_host_authority(
            harness.registry_dir, protected_targets=(moved,), completeness_scan_roots=scan
        )
    # A registry root inside protected storage is refused.
    inside = harness.held_dh1 / "registry"
    inside.mkdir()
    with pytest.raises(TargetAdmissionError, match="registry root overlaps protected"):
        host_authority.prepare_host_authority(
            inside, protected_targets=(held,), completeness_scan_roots=scan
        )

    # A registered target that reuses the protected port is refused.
    record = harness.registry_dir / "targets" / f"{reg.machine_id}.json"
    data = json.loads(record.read_text(encoding="utf-8"))
    record.write_text(
        json.dumps({**data, "endpoint_port": LEGACY_DISPOSABLE_PORT}), encoding="utf-8"
    )
    with pytest.raises(TargetAdmissionError, match="reuses protected port"):
        host_authority.prepare_host_authority(
            harness.registry_dir, protected_targets=(held,), completeness_scan_roots=scan
        )


def _dir_link(link: Path, target: Path) -> None:
    if sys.platform == "win32":
        subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(target)],
            check=True,
            capture_output=True,
        )
    else:
        os.symlink(target, link, target_is_directory=True)


def test_incomplete_authority_establishment_refused_on_every_path(
    tmp_path: Path, _isolated_host_authority: Path, capsys: pytest.CaptureFixture
):
    # Library rules through the CLI, with no framework host state on this host.
    absent = tmp_path / "no-framework-host-state"
    tool = _establish_tool(absent, absent / "disposition")
    decl, configs, rom = _held_declaration(tmp_path)
    held = tmp_path / "held"
    root = tmp_path / "registry"
    declared = ProtectedTargetDeclaration.from_dict(decl)

    # Omitted or empty scan roots: API, CLI and prepared configuration.
    with pytest.raises(TargetAdmissionError, match="completeness scan roots are required"):
        establish_host_authority(root)
    with pytest.raises(TargetAdmissionError, match="completeness scan roots are required"):
        establish_host_authority(root, protected_targets=(declared,), completeness_scan_roots=())
    assert tool.main(["--registry-root", str(root)]) == 2
    assert "completeness scan roots are required" in capsys.readouterr().out
    omitted = tmp_path / "omitted.json"
    omitted.write_text(
        json.dumps({"schema": host_authority.PREPARED_SCHEMA, "registry_root": str(root)}),
        encoding="utf-8",
    )
    assert tool.main(["--config", str(omitted)]) == 2
    assert "completeness scan roots are required" in capsys.readouterr().out
    assert not root.exists()

    # Empty or omitted declarations while a held target exists under the scan roots.
    with pytest.raises(TargetAdmissionError, match="neither a declared protected target"):
        establish_host_authority(root, completeness_scan_roots=(str(tmp_path),))
    assert tool.main(["--registry-root", str(root), "--scan-root", str(tmp_path)]) == 2
    assert "neither a declared protected target" in capsys.readouterr().out
    omitted.write_text(
        json.dumps(
            {
                "schema": host_authority.PREPARED_SCHEMA,
                "registry_root": str(root),
                "completeness_scan_roots": [str(tmp_path)],
            }
        ),
        encoding="utf-8",
    )
    assert tool.main(["--config", str(omitted)]) == 2
    assert "neither a declared protected target" in capsys.readouterr().out

    # Scan roots that do not cover the registry's host state or the declared state.
    with pytest.raises(TargetAdmissionError, match="do not cover the registry host state"):
        establish_host_authority(
            root, protected_targets=(declared,), completeness_scan_roots=(str(configs),)
        )
    state = tmp_path / "state"
    state.mkdir()
    with pytest.raises(TargetAdmissionError, match="do not cover protected target"):
        establish_host_authority(
            state / "registry",
            protected_targets=(declared,),
            completeness_scan_roots=(str(state), str(configs)),
        )

    # Partial declaration: a second configuration mounts the held storage.
    second = _write_clean_uae(
        configs / "second.uae", rom_path=rom, dh0_dir=held / "DH0", dh1_dir=held / "DH1"
    )
    with pytest.raises(TargetAdmissionError, match="incomplete protected boundary"):
        establish_host_authority(
            root, protected_targets=(declared,), completeness_scan_roots=(str(tmp_path),)
        )
    second.unlink()

    # Declaring an identical copy of the held store leaves authority ambiguous.
    elsewhere = tmp_path / "elsewhere" / "disposition"
    shutil.copytree(held / "disposition", elsewhere)
    misdirected = ProtectedTargetDeclaration.from_dict(
        {**decl, "authoritative_disposition_dir": str(elsewhere)}
    )
    with pytest.raises(TargetAdmissionError, match="is ambiguous"):
        establish_host_authority(
            root, protected_targets=(misdirected,), completeness_scan_roots=(str(tmp_path),)
        )
    shutil.rmtree(elsewhere.parent)

    # Nothing was anchored, so admission stays refused.
    assert not _isolated_host_authority.exists()
    with pytest.raises(TargetAdmissionError, match="no authoritative host registry"):
        DisposableTargetRegistry()

    # An older preserved copy of the declared store is accounted for.
    shutil.copytree(held / "disposition", held / "preserved" / "20261206T000000Z" / "disposition")
    DispositionStore(held / "disposition").mark_tainted(
        LEGACY_DISPOSABLE_MACHINE_ID, reason="held after snapshot", run_id="h2"
    )
    authority = establish_host_authority(
        root, protected_targets=(declared,), completeness_scan_roots=(str(tmp_path),)
    )
    assert [p.machine_id for p in authority.protected_targets] == [LEGACY_DISPOSABLE_MACHINE_ID]


def test_completeness_scan_fails_closed_on_unreadable_locations(
    tmp_path: Path,
    tmp_path_factory: pytest.TempPathFactory,
    _isolated_host_authority: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    decl, configs, rom = _held_declaration(tmp_path)
    root = tmp_path / "registry"
    root.mkdir()
    declared = (ProtectedTargetDeclaration.from_dict(decl),)
    scan = (str(tmp_path),)

    def prepare():
        return host_authority.prepare_host_authority(
            root, protected_targets=declared, completeness_scan_roots=scan
        )

    assert prepare().scanned_configurations

    # An unreadable directory refuses rather than being skipped.
    blocked = tmp_path / "blocked"
    blocked.mkdir()
    real_scandir = os.scandir

    def scandir(path="."):
        if os.path.normcase(str(path)) == os.path.normcase(str(blocked)):
            raise PermissionError(13, "Access is denied", str(path))
        return real_scandir(path)

    monkeypatch.setattr(os, "scandir", scandir)
    with pytest.raises(TargetAdmissionError, match="cannot read directory"):
        prepare()
    monkeypatch.setattr(os, "scandir", real_scandir)

    # An unreadable configuration refuses.
    verifier_type = type(get_emulator_verifier("winuae"))
    real_extract = verifier_type.extract_storage_boundary

    def extract(self, config_path):
        if Path(config_path).name == "locked.uae":
            raise PermissionError(13, "Access is denied", str(config_path))
        return real_extract(self, config_path)

    monkeypatch.setattr(verifier_type, "extract_storage_boundary", extract)
    locked = blocked / "locked.uae"
    locked.write_text("use_gui=no\n", encoding="utf-8")
    with pytest.raises(TargetAdmissionError, match="cannot read configuration"):
        prepare()
    locked.unlink()

    # Unreadable or mislabelled disposition records refuse.
    stray = tmp_path / "stray" / "disposition"
    (stray / "in_progress").mkdir(parents=True)
    (stray / "targets").mkdir()
    record = stray / "targets" / "stray-target.json"
    record.write_text("{not json", encoding="utf-8")
    with pytest.raises(TargetAdmissionError, match="cannot read disposition record"):
        prepare()
    record.write_text(
        json.dumps({"target_id": "other-target", "disposition": "TAINTED"}), encoding="utf-8"
    )
    with pytest.raises(TargetAdmissionError, match="names a different target"):
        prepare()
    shutil.rmtree(stray.parent)

    # A link resolving outside the scan roots refuses; one inside is covered.
    outside = tmp_path_factory.mktemp("outside-scan-roots")
    _dir_link(tmp_path / "escape", outside)
    with pytest.raises(TargetAdmissionError, match="resolving outside the scan roots"):
        prepare()
    if sys.platform == "win32":
        os.rmdir(tmp_path / "escape")
    else:
        os.unlink(tmp_path / "escape")
    _dir_link(tmp_path / "inner", configs)
    assert prepare().scanned_configurations == (
        str(canonicalise_host_path(str(configs / "held.uae")).canonical_path),
    )
    assert not _isolated_host_authority.exists()


def _rewrite_record(store: Path, **changes) -> None:
    record = store / "targets" / f"{LEGACY_DISPOSABLE_MACHINE_ID}.json"
    data = json.loads(record.read_text(encoding="utf-8"))
    record.write_text(json.dumps({**data, **changes}), encoding="utf-8")


def test_store_proximity_never_confers_authority(
    tmp_path: Path, _isolated_host_authority: Path
):
    decl, _, _ = _held_declaration(tmp_path)
    held = tmp_path / "held"
    live = held / "disposition"
    sibling = held / "disposition-preserved"
    nested = held / "preserved" / "20261206T041750Z" / "disposition"
    shutil.copytree(live, sibling)
    shutil.copytree(live, nested)
    DispositionStore(live).mark_tainted(
        LEGACY_DISPOSABLE_MACHINE_ID, reason="held after snapshot", run_id="h2"
    )
    root = tmp_path / "registry"
    root.mkdir()
    scan = (str(tmp_path),)

    def prepare(store: Path):
        declaration = ProtectedTargetDeclaration.from_dict(
            {**decl, "authoritative_disposition_dir": str(store)}
        )
        return host_authority.prepare_host_authority(
            root, protected_targets=(declaration,), completeness_scan_roots=scan
        )

    # Exchanging the live store with either snapshot is refused, wherever it sits.
    for snapshot in (sibling, nested):
        with pytest.raises(TargetAdmissionError, match="not older than the declared"):
            prepare(snapshot)

    # A snapshot made to look newer is still refused when the live record cites
    # recovery evidence inside the live store.
    evidence = live / "recovery" / f"{LEGACY_DISPOSABLE_MACHINE_ID}-live.json"
    evidence.write_text("{}", encoding="utf-8")
    _rewrite_record(live, recovery_evidence_path=str(evidence))
    _rewrite_record(sibling, updated_at="2999-01-01T00:00:00+00:00")
    shutil.rmtree(nested.parent.parent)
    with pytest.raises(TargetAdmissionError, match="cites recovery evidence"):
        prepare(sibling)

    # The genuine store, with older snapshots citing its evidence, is accepted.
    _rewrite_record(sibling, updated_at="2000-01-01T00:00:00+00:00", recovery_evidence_path=str(evidence))
    prepared = prepare(live)
    assert prepared.sentinels[0].authoritative_disposition_dir == str(
        canonicalise_host_path(str(live)).canonical_path
    )
    assert len(prepared.held_records) == 2
    assert not _isolated_host_authority.exists()


def test_production_tool_cannot_exclude_framework_legacy_target(
    tmp_path: Path, _isolated_host_authority: Path, capsys: pytest.CaptureFixture
):
    host_state = tmp_path / "host-state"
    host_state.mkdir()
    decl, _, _ = _held_declaration(host_state)
    legacy_store = host_state / "held" / "disposition"
    tool = _establish_tool(host_state, legacy_store)
    alt = tmp_path / "alt"
    (alt / "registry").mkdir(parents=True)
    narrow = ["--registry-root", str(alt / "registry"), "--scan-root", str(alt)]

    # An alternative registry root with a narrow scan root omits nothing.
    for extra in (["--verify-only"], []):
        assert tool.main([*narrow, *extra]) == 2
        assert "it must be declared with that authoritative" in capsys.readouterr().out
    prepared = _write_prepared(tmp_path / "prepared.json", alt / "registry", decl, [alt])
    data = json.loads(prepared.read_text(encoding="utf-8"))
    prepared.write_text(json.dumps({**data, "protected_targets": []}), encoding="utf-8")
    assert tool.main(["--config", str(prepared)]) == 2
    assert "it must be declared with that authoritative" in capsys.readouterr().out

    # Declaring the legacy target with any other store is refused.
    snapshot = host_state / "snapshot" / "disposition"
    shutil.copytree(legacy_store, snapshot)
    swapped = tmp_path / "swapped.json"
    swapped.write_text(
        json.dumps([{**decl, "authoritative_disposition_dir": str(snapshot)}]), encoding="utf-8"
    )
    assert tool.main([*narrow, "--protected-declarations", str(swapped)]) == 2
    assert "it must be declared with that authoritative" in capsys.readouterr().out
    shutil.rmtree(snapshot.parent)
    assert not _isolated_host_authority.exists()

    # Correctly declared, the framework host state is scanned whatever the roots.
    declarations = tmp_path / "declarations.json"
    declarations.write_text(json.dumps([decl]), encoding="utf-8")
    assert tool.main([*narrow, "--protected-declarations", str(declarations), "--verify-only"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert str(host_state) in report["completeness_scan_roots"]
    assert [p["machine_id"] for p in report["protected_targets"]] == [LEGACY_DISPOSABLE_MACHINE_ID]
    assert not _isolated_host_authority.exists()

    # Production pins the same store the legacy tools write.
    production = _load_establish_tool()
    framework_state = ROOT / ".atestframework" / "host-state"
    assert production.FRAMEWORK_HOST_STATE == framework_state
    assert production.LEGACY_AUTHORITATIVE_DISPOSITION == (
        framework_state / "disposable-lifecycle-acceptance" / "disposition"
    )
    for tool_name in (
        "run_disposable_lifecycle_acceptance.py",
        "verify_disposable_target_recovery.py",
        "investigate_disposable_reclaim.py",
    ):
        text = (ROOT / "tools" / tool_name).read_text(encoding="utf-8")
        assert '"disposable-lifecycle-acceptance"' in text
        assert 'DISPOSITION_ROOT = EVIDENCE_ROOT / "disposition"' in text


# ---------------------------------------------------------------------------
# Host admission authority portability: one anchor for every interpreter
# ---------------------------------------------------------------------------


def _portability_setup(tmp_path: Path):
    absent = tmp_path / "no-framework-host-state"
    tool = _establish_tool(absent, absent / "disposition")
    decl, _, _ = _held_declaration(tmp_path)
    root = tmp_path / "registry"
    root.mkdir()
    prepared = _write_prepared(tmp_path / "prepared.json", root, decl, [tmp_path])
    return tool, prepared, root, ProtectedTargetDeclaration.from_dict(decl)


def _private_authority_dir(tmp_path: Path) -> Path:
    return (
        tmp_path
        / "isolated-packages"
        / _STORE_PACKAGE
        / "LocalCache"
        / "Local"
        / host_authority.AUTHORITY_DIRNAME
    )


def test_packaged_interpreter_reads_but_never_establishes_authority(
    tmp_path: Path,
    _isolated_host_authority: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
):
    tool, prepared, root, declared = _portability_setup(tmp_path)
    anchor = _isolated_host_authority

    # Verify-only reports the real location and what installation would do.
    assert tool.main(["--config", str(prepared), "--verify-only"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["anchor"] == str(anchor)
    assert report["interpreter_package_family"] is None
    assert report["installation"] == "anchor_would_be_written"
    assert report["anchor_present"] is False and report["anchor_written"] is False

    # A packaged interpreter is refused on every establishment path, writing nothing.
    monkeypatch.setattr(host_authority, "_interpreter_package_family", lambda: _STORE_PACKAGE)
    before = sorted(tmp_path.rglob("*"))
    for extra in (["--verify-only"], []):
        assert tool.main(["--config", str(prepared), *extra]) == 2
        assert "cannot be established from it" in capsys.readouterr().out
    with pytest.raises(TargetAdmissionError, match="app package"):
        establish_host_authority(
            root, protected_targets=(declared,), completeness_scan_roots=(str(tmp_path),)
        )
    assert sorted(tmp_path.rglob("*")) == before
    with pytest.raises(TargetAdmissionError, match="absent"):
        DisposableTargetRegistry()

    # A conventional interpreter establishes; the packaged one then admits through it.
    monkeypatch.setattr(host_authority, "_interpreter_package_family", lambda: None)
    assert tool.main(["--config", str(prepared)]) == 0
    capsys.readouterr()
    anchor_bytes = anchor.read_bytes()
    monkeypatch.setattr(host_authority, "_interpreter_package_family", lambda: _STORE_PACKAGE)
    assert DisposableTargetRegistry().root == root
    assert host_authority.load_host_authority().registry_root == str(root)
    assert tool.main(["--config", str(prepared), "--verify-only"]) == 2
    assert "cannot be established from it" in capsys.readouterr().out

    # Unpackaged verify-only reports that installation would retain the anchor.
    monkeypatch.setattr(host_authority, "_interpreter_package_family", lambda: None)
    assert tool.main(["--config", str(prepared), "--verify-only"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["installation"] == "existing_anchor_retained"
    assert report["anchor_present"] is True
    assert report["existing_anchor"]["registry_root"] == str(root)
    assert anchor.read_bytes() == anchor_bytes


def test_package_private_authority_copy_conflicts_on_every_path(
    tmp_path: Path,
    _isolated_host_authority: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
):
    tool, prepared, root, _ = _portability_setup(tmp_path)
    anchor = _isolated_host_authority
    private = _private_authority_dir(tmp_path)

    # The discovered state: a packaged write landed only in the package-private
    # copy. It is not an authority, and it blocks establishing another one.
    private.mkdir(parents=True)
    other_root = tmp_path / "other-registry"
    other_root.mkdir()
    (private / host_authority.AUTHORITY_FILENAME).write_text(
        json.dumps(
            {
                "schema": host_authority.AUTHORITY_SCHEMA,
                "registry_root": str(other_root),
                "established_at": "2026-12-07T02:24:57Z",
                "protected_targets": [],
            }
        ),
        encoding="utf-8",
    )
    for packaged in (None, _STORE_PACKAGE):
        monkeypatch.setattr(host_authority, "_interpreter_package_family", lambda p=packaged: p)
        with pytest.raises(TargetAdmissionError, match="package-private"):
            DisposableTargetRegistry()
        with pytest.raises(TargetAdmissionError, match="package-private"):
            host_authority.load_host_authority()
    monkeypatch.setattr(host_authority, "_interpreter_package_family", lambda: None)
    for extra in (["--verify-only"], []):
        assert tool.main(["--config", str(prepared), *extra]) == 2
        assert "package-private" in capsys.readouterr().out
    assert not anchor.exists()

    # A conflicting copy beside an established anchor refuses admission and
    # re-establishment until it is removed; the anchor itself is untouched.
    shutil.rmtree(private)
    assert tool.main(["--config", str(prepared)]) == 0
    capsys.readouterr()
    anchor_bytes = anchor.read_bytes()
    private.mkdir(parents=True)
    for packaged in (None, _STORE_PACKAGE):
        monkeypatch.setattr(host_authority, "_interpreter_package_family", lambda p=packaged: p)
        with pytest.raises(TargetAdmissionError, match="conflict with the per-user anchor"):
            DisposableTargetRegistry()
    monkeypatch.setattr(host_authority, "_interpreter_package_family", lambda: None)
    assert tool.main(["--config", str(prepared)]) == 2
    assert "package-private" in capsys.readouterr().out
    shutil.rmtree(private)
    assert DisposableTargetRegistry().root == root
    assert anchor.read_bytes() == anchor_bytes

    # A package-private area that cannot be listed cannot be shown clear.
    not_a_folder = tmp_path / "packages-not-a-folder"
    not_a_folder.write_text("x", encoding="utf-8")
    monkeypatch.setattr(host_authority, "_package_private_root", lambda: not_a_folder)
    with pytest.raises(TargetAdmissionError, match="cannot inspect package-private folders"):
        DisposableTargetRegistry()


def test_redirected_anchor_write_and_read_refused(
    tmp_path: Path,
    _isolated_host_authority: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
):
    tool, prepared, root, _ = _portability_setup(tmp_path)
    anchor = _isolated_host_authority
    redirected = str(_private_authority_dir(tmp_path) / host_authority.AUTHORITY_FILENAME)
    real_final_path = host_authority._opened_final_path

    # A write the system redirects elsewhere is removed and refused.
    monkeypatch.setattr(host_authority, "_opened_final_path", lambda handle: redirected)
    assert tool.main(["--config", str(prepared)]) == 2
    out = capsys.readouterr().out
    assert "redirected anchors are refused" in out
    assert "the file created by this attempt was removed" in out
    assert not anchor.exists()

    # A read the system redirects elsewhere is refused.
    monkeypatch.setattr(host_authority, "_opened_final_path", real_final_path)
    assert tool.main(["--config", str(prepared)]) == 0
    capsys.readouterr()
    monkeypatch.setattr(host_authority, "_opened_final_path", lambda handle: redirected)
    with pytest.raises(TargetAdmissionError, match="redirected anchors"):
        DisposableTargetRegistry()
    assert tool.main(["--config", str(prepared), "--verify-only"]) == 2
    assert "redirected anchors" in capsys.readouterr().out


def test_linked_anchor_location_refused_by_the_operating_system_path(
    tmp_path: Path, _isolated_host_authority: Path, capsys: pytest.CaptureFixture
):
    tool, prepared, root, _ = _portability_setup(tmp_path)
    anchor = _isolated_host_authority
    assert tool.main(["--config", str(prepared)]) == 0
    capsys.readouterr()
    assert DisposableTargetRegistry().root == root

    # The real final-path query sees through a directory link or junction.
    elsewhere = tmp_path / "elsewhere"
    anchor.parent.rename(elsewhere)
    _dir_link(anchor.parent, elsewhere)
    assert anchor.is_file()
    with pytest.raises(TargetAdmissionError, match="redirected anchors"):
        DisposableTargetRegistry()
    assert tool.main(["--config", str(prepared)]) == 2
    assert "redirected anchors" in capsys.readouterr().out


def test_linked_authority_folder_refused_before_any_establishment_write(
    tmp_path: Path,
    _isolated_host_authority: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
):
    tool, prepared, root, declared = _portability_setup(tmp_path)
    anchor = _isolated_host_authority
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    _dir_link(anchor.parent, elsewhere)
    assert not anchor.exists()
    created: list[str] = []
    real_final_path = host_authority._opened_final_path

    def record(handle):
        created.append(handle.name)
        return real_final_path(handle)

    monkeypatch.setattr(host_authority, "_opened_final_path", record)

    # Verify-only identifies the redirected location without writing.
    assert tool.main(["--config", str(prepared), "--verify-only"]) == 2
    assert "redirected anchors" in capsys.readouterr().out
    # Establishment refuses before creating anything through the link.
    assert tool.main(["--config", str(prepared)]) == 2
    assert "redirected anchors" in capsys.readouterr().out
    with pytest.raises(TargetAdmissionError, match="redirected anchors"):
        establish_host_authority(
            root, protected_targets=(declared,), completeness_scan_roots=(str(tmp_path),)
        )
    assert created == []
    assert list(elsewhere.iterdir()) == []
    with pytest.raises(TargetAdmissionError, match="redirected anchors"):
        DisposableTargetRegistry()


def test_incomplete_establishment_never_leaves_an_authoritative_anchor(
    tmp_path: Path,
    _isolated_host_authority: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
):
    tool, prepared, root, _ = _portability_setup(tmp_path)
    anchor = _isolated_host_authority
    real_final_path = host_authority._opened_final_path
    real_remove = os.remove

    def query_fails(handle):
        raise TargetAdmissionError("simulated final-path query failure (error 6)")

    def query_raises_oserror(handle):
        raise OSError(6, "simulated invalid handle")

    # The final-path query fails after exclusive creation: the attempt's own
    # file is removed, so no anchor remains to become authoritative later.
    for failure in (query_fails, query_raises_oserror):
        monkeypatch.setattr(host_authority, "_opened_final_path", failure)
        assert tool.main(["--config", str(prepared)]) == 2
        assert "simulated" in capsys.readouterr().out
        assert not anchor.exists()
        monkeypatch.setattr(host_authority, "_opened_final_path", real_final_path)
        with pytest.raises(TargetAdmissionError, match="absent"):
            DisposableTargetRegistry()

    # If that file cannot be removed, it holds no content and is refused as
    # corrupt on every path until it is removed.
    def remove_fails(path):
        raise PermissionError(13, "simulated removal failure", str(path))

    monkeypatch.setattr(host_authority, "_opened_final_path", query_fails)
    monkeypatch.setattr(os, "remove", remove_fails)
    assert tool.main(["--config", str(prepared)]) == 2
    assert "could not be removed" in capsys.readouterr().out
    monkeypatch.setattr(os, "remove", real_remove)
    monkeypatch.setattr(host_authority, "_opened_final_path", real_final_path)
    assert anchor.read_bytes() == b""
    with pytest.raises(TargetAdmissionError, match="corrupt"):
        DisposableTargetRegistry()
    for extra in (["--verify-only"], []):
        assert tool.main(["--config", str(prepared), *extra]) == 2
        assert "corrupt" in capsys.readouterr().out
    anchor.unlink()

    # Completed establishment still works, and a pre-existing anchor is never
    # removed by a failed attempt, even one that reaches exclusive creation.
    assert tool.main(["--config", str(prepared)]) == 0
    capsys.readouterr()
    anchor_bytes = anchor.read_bytes()
    monkeypatch.setattr(host_authority, "_existing_authority", lambda *args: None)
    monkeypatch.setattr(host_authority, "_opened_final_path", query_fails)
    assert tool.main(["--config", str(prepared)]) == 2
    assert "created concurrently" in capsys.readouterr().out
    assert anchor.read_bytes() == anchor_bytes


def test_wsl_interpreters_cannot_establish_or_admit(
    tmp_path: Path,
    _isolated_host_authority: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
):
    tool, prepared, root, _ = _portability_setup(tmp_path)
    assert tool.main(["--config", str(prepared)]) == 0
    capsys.readouterr()
    monkeypatch.setattr(host_authority, "_running_under_wsl", lambda: True)
    with pytest.raises(TargetAdmissionError, match="not supported from WSL"):
        DisposableTargetRegistry()
    for extra in (["--verify-only"], []):
        assert tool.main(["--config", str(prepared), *extra]) == 2
        assert "not supported from WSL" in capsys.readouterr().out


def test_authority_location_is_independent_of_interpreter_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Genuine platform calls on the interpreter running the tests."""
    resolved = _REAL_AUTHORITY_FILE_PATH()
    for name in ("LOCALAPPDATA", "APPDATA", "USERPROFILE", "HOME", "XDG_STATE_HOME"):
        monkeypatch.setenv(name, str(tmp_path / "redirected"))
    assert _REAL_AUTHORITY_FILE_PATH() == resolved
    assert resolved.name == host_authority.AUTHORITY_FILENAME

    package = _REAL_PACKAGE_FAMILY()
    if sys.platform == "win32":
        assert resolved.parent.name == host_authority.AUTHORITY_DIRNAME
        base = str(getattr(sys, "_base_executable", sys.executable))
        assert (package is not None) == ("WindowsApps" in base or "WindowsApps" in sys.executable)
    else:
        assert package is None

    probe = tmp_path / "probe" / "final-path.json"
    probe.parent.mkdir()
    probe.write_text("{}", encoding="utf-8")
    with open(probe, "rb") as handle:
        opened = host_authority._opened_final_path(handle)
    if opened is not None:
        assert host_authority._same_path(opened, host_authority._expected_anchor_path(probe))
