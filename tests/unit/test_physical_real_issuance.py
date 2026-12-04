"""Focused regressions for real issuance gate, approval provenance, and consume."""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

import pytest

from atestframework.adapt.amigent.physical_authorisation import (
    IssuedSessionApproval,
    SessionAuthorisation,
    approval_path,
    associate_claim_with_run,
    claim_authorisation_durably,
    issue_real_session_approval,
    issue_simulated_session_approval,
    mark_provider_launch_consumed,
    mint_simulated_physical_path_authorisation,
    provider_launch_consume_path,
    require_issued_approval_for_nonfictional,
    seal_admitted_execution_ownership,
)
from atestframework.adapt.amigent.physical_binding import PhysicalTargetBinding
from atestframework.adapt.amigent.physical_network import tls_fingerprint
from atestframework.adapt.amigent.physical_operator_approval import (
    build_session_approval_proposal,
    persist_session_approval_proposal,
    record_operator_approval_response,
)
from atestframework.adapt.amigent.physical_preflight import (
    VOLATILE_PREFLIGHT_FIELDS,
    SessionVolatileRefresh,
    build_operator_preflight_from_console_package,
    fictional_complete_preflight,
    persist_session_volatile_refresh,
)
from atestframework.disposition.store import DispositionStore

PIN_MATERIAL = b"-----BEGIN CERTIFICATE-----\nTEST\n-----END CERTIFICATE-----\n"

# Explicitly fictional Avail figures for fixtures (not physical target measurements).
FICTIONAL_O7 = (
    "chip_free=2097152 B; fast_free=16777216 B; total_free=18874368 B; "
    "operator_reserve=adequate_for_single_baseline"
)


def _runtime_identity(tmp_path: Path) -> dict:
    exe = tmp_path / "python"
    exe.write_text("", encoding="utf-8")
    pkg = tmp_path / "pkg" / "amigent" / "__init__.py"
    pkg.parent.mkdir(parents=True, exist_ok=True)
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


def _refresh() -> SessionVolatileRefresh:
    return SessionVolatileRefresh(
        o7_memory_and_reserve=FICTIONAL_O7,
        o8_responsiveness_and_ram="responsive=yes; ram_usable=yes",
        continued_supervision=True,
        no_competing_clients=True,
        stable_conditions_unchanged=True,
        o5_daemon_tls_uncertainty_accepted=True,
        recorded_at_utc="2026-12-04T05:00:00Z",
    )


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
        o7_memory_and_reserve=FICTIONAL_O7,
        o8_responsiveness_and_ram="responsive=yes; ram_usable=yes",
        o9_physical_recovery="recovery_available=yes; console+power",
        o10_binding=binding.framework_target_id,
        o11_package_seal="manifest sealed; O4/O5 unavailable baseline-only",
        no_concurrent_amigents_confirmed=True,
    )
    identity = _runtime_identity(tmp_path)
    refresh = _refresh()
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
        volatile_session_refresh_digest=refresh.contract_digest(),
        o5_daemon_tls_uncertainty_accepted=True,
    )
    return auth, pre, binding, identity, refresh


def _approve(auth, identity, xdg: Path, *, refresh: SessionVolatileRefresh | None = None) -> dict:
    root = Path(auth.authoritative_root)
    if refresh is not None:
        persist_session_volatile_refresh(
            authoritative_root=root,
            session_id=auth.session_id,
            refresh=refresh,
        )
    else:
        persist_session_volatile_refresh(
            authoritative_root=root,
            session_id=auth.session_id,
            refresh=_refresh(),
        )
    proposal = build_session_approval_proposal(
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
    )
    persist_session_approval_proposal(authoritative_root=root, proposal=proposal)
    return record_operator_approval_response(
        proposal=proposal,
        operator_response_text=(
            f"I approve session contract {proposal.proposal_digest}"
        ),
    )


def test_missing_separate_approval_refused(tmp_path: Path) -> None:
    auth, *_rest = _nonfictional_auth(tmp_path)
    with pytest.raises(PermissionError, match="no durable issued approval"):
        require_issued_approval_for_nonfictional(
            authoritative_root=tmp_path, authorisation=auth
        )


def test_caller_approved_true_not_operator_approval(tmp_path: Path) -> None:
    auth, _pre, _binding, identity, _refresh = _nonfictional_auth(tmp_path)
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    with pytest.raises(PermissionError, match="cursor_presented|independently obtained"):
        issue_real_session_approval(
            authoritative_root=tmp_path,
            authorisation=auth,
            runtime_interpreter=identity["executable"],
            dedicated_xdg_config_home=xdg,
            operator_approval_attestation={
                "approved": True,
                "contract_digest": auth.contract_digest(),
                "authorisation_id": auth.authorisation_id,
                "session_id": auth.session_id,
                "operator_supervision_confirmed": True,
                "residual_host_egress_acknowledged": True,
                "o5_daemon_tls_uncertainty_accepted": True,
                "runtime_interpreter": identity["executable"],
                "dedicated_xdg_config_home": str(xdg.resolve()),
                "tls_certificate_fingerprint": auth.tls_certificate_fingerprint,
                "volatile_session_refresh_digest": auth.volatile_session_refresh_digest,
            },
        )


def test_truthiness_coercion_refused_for_approved(tmp_path: Path) -> None:
    auth, _pre, _binding, identity, refresh = _nonfictional_auth(tmp_path)
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    att = _approve(auth, identity, xdg, refresh=refresh)
    att["approved"] = 1  # truthy but not True
    with pytest.raises(PermissionError, match="Boolean True|strict"):
        issue_real_session_approval(
            authoritative_root=tmp_path,
            authorisation=auth,
            runtime_interpreter=identity["executable"],
            dedicated_xdg_config_home=xdg,
            operator_approval_attestation=att,
        )


def test_missing_persisted_proposal_refused(tmp_path: Path) -> None:
    auth, _pre, _binding, identity, refresh = _nonfictional_auth(tmp_path)
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    persist_session_volatile_refresh(
        authoritative_root=tmp_path, session_id=auth.session_id, refresh=refresh
    )
    proposal = build_session_approval_proposal(
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
    )
    # Response recorded but proposal not persisted — issuance must refuse.
    att = record_operator_approval_response(
        proposal=proposal,
        operator_response_text=f"I approve session contract {proposal.proposal_digest}",
    )
    with pytest.raises(PermissionError, match="no durable session approval proposal"):
        issue_real_session_approval(
            authoritative_root=tmp_path,
            authorisation=auth,
            runtime_interpreter=identity["executable"],
            dedicated_xdg_config_home=xdg,
            operator_approval_attestation=att,
        )


def test_missing_volatile_refresh_record_refused(tmp_path: Path) -> None:
    auth, _pre, _binding, identity, _refresh = _nonfictional_auth(tmp_path)
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    proposal = build_session_approval_proposal(
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
    )
    persist_session_approval_proposal(authoritative_root=tmp_path, proposal=proposal)
    att = record_operator_approval_response(
        proposal=proposal,
        operator_response_text=f"I approve session contract {proposal.proposal_digest}",
    )
    with pytest.raises(PermissionError, match="SessionVolatileRefresh|volatile refresh"):
        issue_real_session_approval(
            authoritative_root=tmp_path,
            authorisation=auth,
            runtime_interpreter=identity["executable"],
            dedicated_xdg_config_home=xdg,
            operator_approval_attestation=att,
        )


def test_exact_approval_binding_and_provenance_retained(tmp_path: Path) -> None:
    auth, _pre, _binding, identity, _refresh = _nonfictional_auth(tmp_path)
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    attestation = _approve(auth, identity, xdg)
    issued = issue_real_session_approval(
        authoritative_root=tmp_path,
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
        operator_approval_attestation=attestation,
    )
    assert issued.simulated_issuance is False
    raw = json.loads(
        approval_path(tmp_path, auth.authorisation_id).read_text(encoding="utf-8")
    )
    assert raw["operator_approval_attestation"]["provenance"] == (
        "cursor_presented_operator_response"
    )
    assert raw["proposal_digest"] == attestation["proposal_digest"]
    claim = claim_authorisation_durably(
        authoritative_root=tmp_path,
        authorisation=auth,
        issued_approval=issued,
    )
    after = json.loads(
        approval_path(tmp_path, auth.authorisation_id).read_text(encoding="utf-8")
    )
    assert after["status"] == "claimed"
    assert after["operator_approval_attestation"]["proposal_digest"] == (
        attestation["proposal_digest"]
    )
    assert claim.is_file()


def test_fictional_preflight_refused_for_nonfictional(tmp_path: Path) -> None:
    auth, _pre, binding, identity, _refresh = _nonfictional_auth(tmp_path)
    # Replace with matching fictional preflight digest would fail digest match;
    # assert_matches_preflight refuses fictional when requires_issued_approval.
    fictional = fictional_complete_preflight(
        framework_target_id=binding.framework_target_id
    )
    with pytest.raises(PermissionError, match="fictional preflight"):
        auth.assert_matches_preflight(fictional)


def test_volatile_refresh_required_on_nonfictional_auth(tmp_path: Path) -> None:
    with pytest.raises(PermissionError, match="volatile_session_refresh_digest"):
        SessionAuthorisation(
            authorisation_id="auth-missing-refresh",
            contact_mode="physical",
            framework_target_id="apollo-v4-sa-phys-test",
            amigent_roster_id="amiga-test-1",
            machine_selector="V4SA-test",
            network_endpoint="192.0.2.10:6801",
            tls_certificate_fingerprint=tls_fingerprint(PIN_MATERIAL),
            operator_hardware_identity="particular-instance:test-board-1",
            runtime_identity_digest="d",
            runtime_package_file=str(tmp_path / "p"),
            runtime_package_version="1.5.0",
            runtime_mcp_version="1.30.0",
            authoritative_root=str(tmp_path.resolve()),
            preflight_contract_digest="p" * 64,
            registration_contract_digest="r" * 64,
            session_id="sess-missing-refresh",
            fictional=False,
            operator_supervision_confirmed=True,
            residual_host_egress_acknowledged=True,
            o5_daemon_tls_uncertainty_accepted=True,
            volatile_session_refresh_digest="",
        )


def test_simulated_approval_refused_as_real(tmp_path: Path) -> None:
    auth, _pre, _binding, identity, _refresh = _nonfictional_auth(tmp_path)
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


def test_atomic_concurrent_launch_consume(tmp_path: Path) -> None:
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

    errors: list[BaseException] = []

    def consume() -> None:
        try:
            mark_provider_launch_consumed(
                claim_path=claim, authorisation=auth, run_id=run_id
            )
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    t1 = threading.Thread(target=consume)
    t2 = threading.Thread(target=consume)
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    assert provider_launch_consume_path(claim).is_file()
    assert sum(1 for e in errors if isinstance(e, PermissionError)) == 1
    assert len(errors) == 1
    with pytest.raises(PermissionError, match="already consumed|concurrent"):
        mark_provider_launch_consumed(
            claim_path=claim, authorisation=auth, run_id=run_id
        )


def test_incorrect_post_session_association_refused(tmp_path: Path) -> None:
    from atestframework.adapt.amigent.physical_admission import (
        POST_SESSION_OBSERVATION_NAMES,
        finalize_physical_session_confirmation,
    )
    from atestframework.disposition.store import TargetDisposition

    auth, _pre, binding, _identity, _refresh = _nonfictional_auth(tmp_path)
    store = DispositionStore(tmp_path)
    run_id = store.begin_execution(binding.framework_target_id, "physical:test")
    # Minimal durable result so pending transition can proceed.
    (store.runs / run_id / "result.json").write_text(
        json.dumps({"run_id": run_id, "ok": True}), encoding="utf-8"
    )
    store.complete_execution_pending_operator_confirmation(
        binding.framework_target_id,
        run_id,
        session_id=auth.session_id,
        authorisation_id=auth.authorisation_id,
    )
    assert (
        store.load_target(binding.framework_target_id).disposition
        is TargetDisposition.PENDING_OPERATOR_CONFIRMATION
    )
    session_dir = tmp_path / "sessions" / auth.session_id
    session_dir.mkdir(parents=True)
    (session_dir / "authorisation.json").write_text(
        json.dumps(auth.to_dict()), encoding="utf-8"
    )
    evidence = session_dir / "evidence"
    evidence.mkdir()
    observations = {
        name: {
            "availability": "confirmed",
            "assessment": "adequate",
            "value": f"operator recorded {name} detail for session",
        }
        for name in POST_SESSION_OBSERVATION_NAMES
    }
    with pytest.raises(PermissionError, match="session_id mismatch"):
        finalize_physical_session_confirmation(
            store=store,
            framework_target_id=binding.framework_target_id,
            session_id="wrong-session",
            run_id=run_id,
            observations=observations,
            evidence_dir=evidence,
        )


def test_operator_preflight_volatile_fields_named() -> None:
    assert "O7_memory_and_reserve" in VOLATILE_PREFLIGHT_FIELDS
    assert "O8_responsiveness_and_ram" in VOLATILE_PREFLIGHT_FIELDS
