"""Offline PORTABLE_COMPATIBILITY_READINESS regressions."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from atestframework.adapt.amigent.physical_echo_shell_adapter import (
    PhysicalEchoShellAdapter,
)
from atestframework.adapt.protocol import BaselineSnapshot
from atestframework.amiga_dos_oracle import ORACLE_COMMAND_ABSOLUTE, ORACLE_STDOUT
from atestframework.disposition.store import DispositionStore
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.portable_echo_compatibility import (
    PORTABLE_COMPATIBILITY_READINESS,
    assess_portable_echo_functional,
    assess_portable_echo_lifecycle,
    assess_portable_echo_physical_admission,
    assess_unrelated_operation,
    load_shared_echo_definition,
    refuse_legacy_demo_self_authorisation,
    seal_offline_echo_lease,
    seal_portable_echo_physical_binding,
)

ROOT = Path(__file__).resolve().parents[2]


def _binding(
    tmp_path: Path,
    *,
    target_id: str = "apollo-v4-sa-phys-1",
    disposition: str = "CLEAN",
    enabled: bool = False,
    session_id: str = "sess-1",
    session_kind: str = "offline_assessment_helper",
    offline: bool = True,
):
    return seal_portable_echo_physical_binding(
        target_id=target_id,
        disposition_root=tmp_path / "disp",
        disposition=disposition,
        physical_admission_enabled=enabled,
        session_authority_id=session_id,
        session_authority_kind=session_kind,
        offline_helper=offline,
    )


def test_refuse_disabled_admission(tmp_path: Path):
    b = _binding(tmp_path, enabled=False, session_kind="issued_session_approval", offline=False)
    d = assess_portable_echo_physical_admission(
        binding=b,
        expected_target_id="apollo-v4-sa-phys-1",
        authoritative_disposition_root=tmp_path / "disp",
        command=ORACLE_COMMAND_ABSOLUTE,
    )
    assert d.allowed is False
    assert "disabled" in d.reason


def test_refuse_held_disposition(tmp_path: Path):
    b = _binding(
        tmp_path,
        disposition="TAINTED",
        enabled=True,
        session_kind="issued_session_approval",
        offline=False,
    )
    d = assess_portable_echo_physical_admission(
        binding=b,
        expected_target_id="apollo-v4-sa-phys-1",
        authoritative_disposition_root=tmp_path / "disp",
        command=ORACLE_COMMAND_ABSOLUTE,
    )
    assert d.allowed is False
    assert "held" in d.reason


def test_refuse_missing_and_foreign_session_authority(tmp_path: Path):
    missing = _binding(
        tmp_path,
        enabled=True,
        session_id="missing",
        session_kind="issued_session_approval",
        offline=False,
    )
    d1 = assess_portable_echo_physical_admission(
        binding=missing,
        expected_target_id="apollo-v4-sa-phys-1",
        authoritative_disposition_root=tmp_path / "disp",
        command=ORACLE_COMMAND_ABSOLUTE,
    )
    assert d1.allowed is False
    foreign = _binding(
        tmp_path,
        enabled=True,
        session_id="foreign",
        session_kind="issued_session_approval",
        offline=False,
    )
    d2 = assess_portable_echo_physical_admission(
        binding=foreign,
        expected_target_id="apollo-v4-sa-phys-1",
        authoritative_disposition_root=tmp_path / "disp",
        command=ORACLE_COMMAND_ABSOLUTE,
    )
    assert d2.allowed is False


def test_refuse_mismatched_target_and_unauthorised_command(tmp_path: Path):
    b = _binding(
        tmp_path,
        enabled=True,
        session_kind="issued_session_approval",
        offline=False,
    )
    d1 = assess_portable_echo_physical_admission(
        binding=b,
        expected_target_id="other-target",
        authoritative_disposition_root=tmp_path / "disp",
        command=ORACLE_COMMAND_ABSOLUTE,
    )
    assert d1.allowed is False
    assert "mismatched" in d1.reason
    d2 = assess_portable_echo_physical_admission(
        binding=b,
        expected_target_id="apollo-v4-sa-phys-1",
        authoritative_disposition_root=tmp_path / "disp",
        command="C:Sort FROM x TO y",
    )
    assert d2.allowed is False
    assert "unauthorised command" in d2.reason


def test_refuse_unrelated_operations_and_legacy_demo():
    assert assess_unrelated_operation("amiga_baseline").allowed is False
    assert assess_unrelated_operation("observe_amiga_dos_command").allowed is True
    legacy = refuse_legacy_demo_self_authorisation()
    assert legacy.allowed is False


def test_offline_helper_binding_never_allows_live_contact(tmp_path: Path):
    b = _binding(
        tmp_path,
        enabled=True,
        session_kind="issued_session_approval",
        offline=True,
    )
    d = assess_portable_echo_physical_admission(
        binding=b,
        expected_target_id="apollo-v4-sa-phys-1",
        authoritative_disposition_root=tmp_path / "disp",
        command=ORACLE_COMMAND_ABSOLUTE,
    )
    assert d.allowed is False
    assert "offline helper" in d.reason


def test_non_loopback_adapter_refuses_bare_objective_authorisation(tmp_path: Path):
    ami = tmp_path / "ami"
    ami.mkdir()
    adapter = PhysicalEchoShellAdapter(
        host="10.20.20.199",
        port=6801,
        roster="amiga-roster",
        key="k",
        amigent_src=ami,
        objective_authorised=True,
        require_tls=True,
    )
    assert adapter.physical_contact_allowed() is False
    ok, reasons = adapter.verify_cleanup(
        BaselineSnapshot(free_bytes=0, paths=(), owned_paths=(), environment="workbench")
    )
    assert ok is False
    assert any("independent cleanup" in r for r in reasons)


def test_functional_vs_lifecycle_assessment_distinction():
    functional = assess_portable_echo_functional(stdout=ORACLE_STDOUT, return_code=0)
    assert functional.functional_success is True
    life = assess_portable_echo_lifecycle(
        functional=functional,
        cleanup_independently_verified=False,
        reclaim_delta_bytes=0,
        baseline_explicitly_measured=True,
    )
    assert life.lifecycle_accepted is False
    assert "independent cleanup" in life.reason
    life_ok = assess_portable_echo_lifecycle(
        functional=functional,
        cleanup_independently_verified=True,
        reclaim_delta_bytes=0,
        dedicated_shell_residency_bytes=0,
        baseline_explicitly_measured=True,
    )
    assert life_ok.lifecycle_accepted is True


def test_shared_echo_definition_dual_path_offline(tmp_path: Path):
    """Runner → evidence → assessment on simulated + confined offline helper."""
    from atestframework.adapt.simulated import SimulatedAdapter

    defn = load_shared_echo_definition(ROOT)
    assert defn.execute[0].args["command"] == ORACLE_COMMAND_ABSOLUTE
    lease = seal_offline_echo_lease(
        run_id="offline-echo-lease-1",
        target_id="sim-echo-portable",
        defn=defn,
    )
    assert lease.objective == PORTABLE_COMPATIBILITY_READINESS

    # Path A: simulated adapter (controlled offline helper).
    sim_store = DispositionStore(tmp_path / "sim")
    sim = SimulatedAdapter(environment="workbench")
    sim_result = LifecycleRunner(
        sim_store, sim, target_id="sim-echo-portable", machine_id="sim-echo-portable"
    ).run(defn)
    assert sim_result.functional.value == "PASS"
    functional_sim = assess_portable_echo_functional(
        stdout=sim.last_output, return_code=sim.last_rc
    )
    assert functional_sim.functional_success is True
    # Simulated cleanup may pass runner CLEAN; lifecycle acceptance still requires
    # explicit portable criteria (measured baseline + independent cleanup flag).
    life_sim = assess_portable_echo_lifecycle(
        functional=functional_sim,
        cleanup_independently_verified=sim_result.cleanup.value == "CLEAN",
        reclaim_delta_bytes=0,
        baseline_explicitly_measured=True,
    )
    assert life_sim.functional_success is True

    # Path B: confined Echo adapter offline helper (no network contact).
    ami = tmp_path / "ami"
    ami.mkdir()
    binding = _binding(tmp_path / "phys-disp", offline=True)
    confined = PhysicalEchoShellAdapter(
        host="10.20.20.199",
        port=6801,
        roster="amiga-roster",
        key="k",
        amigent_src=ami,
        objective_authorised=True,
        require_tls=True,
        expected_machine_id="apollo-v4-sa-phys-1",
        portable_echo_binding=binding,
    )
    assert confined.physical_contact_allowed() is False
    # Controlled offline helper injects oracle capture without AmiGent contact.
    confined.last_output = ORACLE_STDOUT
    confined.last_rc = 0
    functional_phys = assess_portable_echo_functional(
        stdout=confined.last_output, return_code=confined.last_rc
    )
    assert functional_phys.functional_success is True
    life_phys = assess_portable_echo_lifecycle(
        functional=functional_phys,
        cleanup_independently_verified=False,
        reclaim_delta_bytes=0,
        dedicated_shell_residency_bytes=0,
        baseline_explicitly_measured=False,
    )
    assert life_phys.lifecycle_accepted is False
    assert life_phys.functional_success is True

    evidence = {
        "objective_id": PORTABLE_COMPATIBILITY_READINESS,
        "definition_id": defn.id,
        "routes": {
            "simulated": {
                "run_id": sim_result.run_id,
                "target_id": "sim-echo-portable",
                "functional": functional_sim.functional_success,
                "lifecycle_accepted": life_sim.lifecycle_accepted,
            },
            "confined_echo_offline_helper": {
                "target_id": "apollo-v4-sa-phys-1",
                "session_authority": binding.session_authority_id,
                "contact_allowed": False,
                "functional": functional_phys.functional_success,
                "lifecycle_accepted": life_phys.lifecycle_accepted,
            },
        },
        "note": "Simulated observations do not claim equivalent live platform behaviour",
    }
    out = tmp_path / "portable-echo-offline-evidence.json"
    out.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    assert out.is_file()


def test_cli_confined_echo_requires_registered_target(tmp_path: Path):
    from atestframework.cli import CliInputError, _prepare_runtime
    from atestframework.target_config import TargetConfig

    cfg = TargetConfig(
        adapter="confined_echo_shell",
        target_id="apollo-v4-sa-phys-1",
        state_dir=str(tmp_path / "state"),
        adapter_options={
            "host": "10.20.20.199",
            "port": 6801,
            "roster": "amiga",
            "key": "k",
            "amigent_src": str(tmp_path),
            "objective_authorised": True,
        },
    )
    with pytest.raises(CliInputError, match="registered_target"):
        _prepare_runtime(cfg)


def test_forged_binding_construction_refused(tmp_path: Path):
    from atestframework.portable_echo_compatibility import PortableEchoPhysicalBinding

    with pytest.raises(PermissionError):
        PortableEchoPhysicalBinding(
            objective_id=PORTABLE_COMPATIBILITY_READINESS,
            target_id="x",
            disposition_root=str(tmp_path),
            disposition="CLEAN",
            physical_admission_enabled=True,
            session_authority_id="s",
            session_authority_kind="issued_session_approval",
            command=ORACLE_COMMAND_ABSOLUTE,
            reclaim_tolerance_bytes=64,
            offline_helper=False,
            _seal=object(),
        )
