"""Focused regressions for real issuance gate and single-use launch ownership."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from atestframework.adapt.amigent.physical_authorisation import (
    SessionAuthorisation,
    associate_claim_with_run,
    build_operator_approval_attestation,
    claim_authorisation_durably,
    issue_real_session_approval,
    issue_simulated_session_approval,
    mark_provider_launch_consumed,
    mint_simulated_physical_path_authorisation,
    registration_contract_digest,
    require_issued_approval_for_nonfictional,
    seal_admitted_execution_ownership,
)
from atestframework.adapt.amigent.physical_binding import PhysicalTargetBinding
from atestframework.adapt.amigent.physical_preflight import (
    VOLATILE_PREFLIGHT_FIELDS,
    build_operator_preflight_from_console_package,
    fictional_complete_preflight,
)
from atestframework.adapt.amigent.physical_network import tls_fingerprint
from atestframework.disposition.store import DispositionStore

PIN_MATERIAL = b"-----BEGIN CERTIFICATE-----\nTEST\n-----END CERTIFICATE-----\n"


def _runtime_identity(tmp_path: Path) -> dict:
    exe = tmp_path / "python"
    exe.write_text("", encoding="utf-8")
    pkg = tmp_path / "pkg" / "amigent" / "__init__.py"
    pkg.parent.mkdir(parents=True)
    pkg.write_text("", encoding="utf-8")
    return {
        "executable": str(exe),
        "candidate_python": str(exe),
        "package_file": str(pkg),
        "package_version": "1.5.0",
        "mcp_version": "1.30.0",
        "src_content_digest": "digest-test-1",
        "has_amiga_baseline": True,
    }


def _nonfictional_auth(tmp_path: Path):
    from atestframework.adapt.amigent.physical_authorisation import (
        registration_contract_digest as reg_digest,
    )

    binding = PhysicalTargetBinding(
        framework_target_id="apollo-v4-sa-phys-test",
        amigent_roster_id="amiga-test-1",
        machine_selector="V4SA-test",
        network_endpoint="192.0.2.10:6801",
        tls_peer_identity=tls_fingerprint(PIN_MATERIAL),
        operator_hardware_identity="particular-instance:test-board-1",
        status="operator_confirmed",
    )
    pre = build_operator_preflight_from_console_package(
        framework_target_id=binding.framework_target_id,
        record_id="preflight-real-test-1",
        o1_session_header="operator-assisted Stage 2; target V4SA-test",
        o2_environment="Workbench",
        o3_os_identity="ApolloOS release 9.5; Kickstart 51.51; Workbench 40.0",
        o6_host_runtime="dedicated f3990b6 / amigent 1.5.0 / mcp 1.30.0",
        o7_memory_and_reserve=(
            "chip_free=12036376 B; fast_free=962306760 B; total_free=974343136 B; "
            "operator_reserve=adequate_for_single_baseline"
        ),
        o8_responsiveness_and_ram="responsive=yes; ram_usable=yes",
        o9_physical_recovery="recovery_available=yes; console+power",
        o10_binding=binding.framework_target_id,
        o11_package_seal="manifest sealed; O4/O5 unavailable baseline-only",
        no_concurrent_amigents_confirmed=True,
    )
    identity = _runtime_identity(tmp_path)
    auth = SessionAuthorisation(
        authorisation_id="auth-real-test-1",
        contact_mode="physical",
        framework_target_id=binding.framework_target_id,
        amigent_roster_id=binding.amigent_roster_id,
        machine_selector=binding.machine_selector,
        network_endpoint=binding.network_endpoint,
        tls_certificate_fingerprint=binding.tls_peer_identity,
        operator_hardware_identity=binding.operator_hardware_identity,
        runtime_identity_digest=str(identity["src_content_digest"]),
        runtime_package_file=str(identity["package_file"]),
        runtime_package_version=str(identity["package_version"]),
        runtime_mcp_version=str(identity["mcp_version"]),
        authoritative_root=str(Path(tmp_path).resolve()),
        preflight_contract_digest=pre.contract_digest(),
        registration_contract_digest=reg_digest(binding),
        session_id="sess-real-test-1",
        fictional=False,
        operator_supervision_confirmed=True,
        residual_host_egress_acknowledged=True,
    )
    return auth, pre, binding, identity


def test_missing_separate_approval_refused(tmp_path: Path) -> None:
    auth, _pre, _binding, _identity = _nonfictional_auth(tmp_path)
    with pytest.raises(PermissionError, match="no durable issued approval"):
        require_issued_approval_for_nonfictional(
            authoritative_root=tmp_path, authorisation=auth
        )


def test_simulated_approval_refused_as_real(tmp_path: Path) -> None:
    import os
    from datetime import datetime, timezone

    from atestframework.adapt.amigent.physical_authorisation import (
        IssuedSessionApproval,
        approval_path,
    )

    auth, _, _, identity = _nonfictional_auth(tmp_path)
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    path = approval_path(tmp_path, auth.authorisation_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    planted = IssuedSessionApproval(
        authorisation_id=auth.authorisation_id,
        session_id=auth.session_id,
        contract_digest=auth.contract_digest(),
        framework_target_id=auth.framework_target_id,
        contact_mode=auth.contact_mode,
        fictional=False,
        path_verification=False,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=str(xdg.resolve()),
        runtime_identity_digest=auth.runtime_identity_digest,
        simulated_issuance=True,
        issued_at=datetime.now(timezone.utc).isoformat(),
        status="issued",
    )
    fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        os.write(fd, (json.dumps(planted.to_dict(), sort_keys=True) + "\n").encode())
    finally:
        os.close(fd)
    with pytest.raises(PermissionError, match="simulated issuance"):
        require_issued_approval_for_nonfictional(
            authoritative_root=tmp_path, authorisation=auth
        )


def test_real_issuance_and_altered_contract_refused(tmp_path: Path) -> None:
    auth, _pre, _binding, identity = _nonfictional_auth(tmp_path)
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    attestation = build_operator_approval_attestation(authorisation=auth, approved=True)
    issued = issue_real_session_approval(
        authoritative_root=tmp_path,
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
        operator_approval_attestation=attestation,
    )
    assert issued.simulated_issuance is False
    assert issued.unit_test_nominal_only is False
    loaded = require_issued_approval_for_nonfictional(
        authoritative_root=tmp_path, authorisation=auth
    )
    assert loaded.contract_digest == auth.contract_digest()

    altered = SessionAuthorisation(
        authorisation_id=auth.authorisation_id,
        contact_mode=auth.contact_mode,
        framework_target_id=auth.framework_target_id,
        amigent_roster_id=auth.amigent_roster_id,
        machine_selector=auth.machine_selector,
        network_endpoint="192.0.2.99:6801",
        tls_certificate_fingerprint=auth.tls_certificate_fingerprint,
        operator_hardware_identity=auth.operator_hardware_identity,
        runtime_identity_digest=auth.runtime_identity_digest,
        runtime_package_file=auth.runtime_package_file,
        runtime_package_version=auth.runtime_package_version,
        runtime_mcp_version=auth.runtime_mcp_version,
        authoritative_root=auth.authoritative_root,
        preflight_contract_digest=auth.preflight_contract_digest,
        registration_contract_digest=auth.registration_contract_digest,
        session_id=auth.session_id,
        fictional=False,
        operator_supervision_confirmed=True,
        residual_host_egress_acknowledged=True,
        secret=auth.secret,
    )
    with pytest.raises(PermissionError, match="contract_digest mismatch"):
        require_issued_approval_for_nonfictional(
            authoritative_root=tmp_path, authorisation=altered
        )


def test_repeated_real_issuance_refused(tmp_path: Path) -> None:
    auth, _pre, _binding, identity = _nonfictional_auth(tmp_path)
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    attestation = build_operator_approval_attestation(authorisation=auth, approved=True)
    issue_real_session_approval(
        authoritative_root=tmp_path,
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
        operator_approval_attestation=attestation,
    )
    with pytest.raises(PermissionError, match="already issued"):
        issue_real_session_approval(
            authoritative_root=tmp_path,
            authorisation=auth,
            runtime_interpreter=identity["executable"],
            dedicated_xdg_config_home=xdg,
            operator_approval_attestation=attestation,
        )


def test_incorrect_runtime_xdg_binding_refused_on_seal(tmp_path: Path) -> None:
    auth, _pre, _binding, identity = _nonfictional_auth(tmp_path)
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    attestation = build_operator_approval_attestation(authorisation=auth, approved=True)
    issued = issue_real_session_approval(
        authoritative_root=tmp_path,
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
        operator_approval_attestation=attestation,
    )
    claim = claim_authorisation_durably(
        authoritative_root=tmp_path,
        authorisation=auth,
        issued_approval=issued,
    )
    store = DispositionStore(tmp_path)
    run_id = store.begin_execution(auth.framework_target_id, "physical:test")
    associate_claim_with_run(claim_path=claim, authorisation=auth, run_id=run_id)
    with pytest.raises(PermissionError, match="XDG_CONFIG_HOME must match"):
        seal_admitted_execution_ownership(
            authorisation=auth,
            run_id=run_id,
            claim_path=claim,
            approval=issued,
            runtime_interpreter=identity["executable"],
            dedicated_xdg_config_home=tmp_path / "other-xdg",
        )


def test_single_use_provider_launch_consumed(tmp_path: Path) -> None:
    binding = PhysicalTargetBinding(
        framework_target_id="fictional-v4-1",
        amigent_roster_id="amiga-1",
        machine_selector="sim",
        network_endpoint="127.0.0.1:6801",
        tls_peer_identity=tls_fingerprint(PIN_MATERIAL),
        operator_hardware_identity="sim-hw-launch",
    )
    pre = fictional_complete_preflight(framework_target_id=binding.framework_target_id)
    identity = _runtime_identity(tmp_path)
    auth = mint_simulated_physical_path_authorisation(
        binding=binding,
        preflight=pre,
        runtime_identity=identity,
        authoritative_root=tmp_path,
        session_id="sess-launch-1",
        authorisation_id="auth-launch-1",
        tls_pin_material=PIN_MATERIAL,
    )
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    issued = issue_simulated_session_approval(
        authoritative_root=tmp_path,
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
    )
    claim = claim_authorisation_durably(
        authoritative_root=tmp_path,
        authorisation=auth,
        issued_approval=issued,
    )
    store = DispositionStore(tmp_path)
    run_id = store.begin_execution(auth.framework_target_id, "physical:path")
    associate_claim_with_run(claim_path=claim, authorisation=auth, run_id=run_id)
    mark_provider_launch_consumed(
        claim_path=claim, authorisation=auth, run_id=run_id
    )
    with pytest.raises(PermissionError, match="already consumed|repeated provider"):
        mark_provider_launch_consumed(
            claim_path=claim, authorisation=auth, run_id=run_id
        )


def test_operator_preflight_volatile_fields_named() -> None:
    assert "O7_memory_and_reserve" in VOLATILE_PREFLIGHT_FIELDS
    assert "O8_responsiveness_and_ram" in VOLATILE_PREFLIGHT_FIELDS


def test_build_operator_preflight_rejects_bad_memory_units() -> None:
    with pytest.raises(PermissionError, match="O7_memory_and_reserve"):
        build_operator_preflight_from_console_package(
            framework_target_id="apollo-v4-sa-phys-1",
            record_id="bad-units",
            o1_session_header="header ok",
            o2_environment="Workbench",
            o3_os_identity="ApolloOS 9.5",
            o6_host_runtime="dedicated runtime",
            o7_memory_and_reserve="chip=12036376; operator_reserve=adequate",
            o8_responsiveness_and_ram="responsive=yes; ram_usable=yes",
            o9_physical_recovery="recovery_available=yes; console",
            o10_binding="apollo-v4-sa-phys-1",
            o11_package_seal="manifest sealed locally",
            no_concurrent_amigents_confirmed=True,
        )
