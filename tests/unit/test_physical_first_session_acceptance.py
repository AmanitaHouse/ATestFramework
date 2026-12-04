"""Integrated first-session acceptance: contract enforcement + simulated FakeAmiga path.

Uses explicitly simulated evidence and loopback path-verification shape only.
Does not mint a live-target authorisation or enable non-loopback contact.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from atestframework.adapt.amigent.physical_authorisation import (
    SessionAuthorisation,
    associate_claim_with_run,
    claim_authorisation_durably,
    issue_real_session_approval,
    issue_simulated_session_approval,
    mark_provider_launch_consumed,
    provider_launch_consume_path,
    registration_contract_digest,
    require_issued_approval_for_nonfictional,
    seal_admitted_execution_ownership,
    verify_admitted_execution_ownership,
)
from atestframework.adapt.amigent.physical_binding import PhysicalTargetBinding
from atestframework.adapt.amigent.physical_network import tls_fingerprint
from atestframework.adapt.amigent.physical_operator_approval import (
    build_session_approval_proposal,
    persist_session_approval_proposal,
    record_operator_approval_response,
)
from atestframework.adapt.amigent.physical_preflight import (
    SessionVolatileRefresh,
    build_operator_preflight_from_console_package,
    fictional_complete_preflight,
    persist_session_volatile_refresh,
)
from atestframework.adapt.amigent.physical_registration import PhysicalRegistrationStore
from atestframework.capability.classification import CapabilityTier
from atestframework.disposition.store import DispositionStore, TargetDisposition

PIN_MATERIAL = b"-----BEGIN CERTIFICATE-----\nFAKEAMIGA-SIM\n-----END CERTIFICATE-----\n"
FICTIONAL_O7 = (
    "chip_free=2097152 B; fast_free=16777216 B; total_free=18874368 B; "
    "operator_reserve=adequate_for_single_baseline"
)


def _runtime_identity(tmp_path: Path) -> dict:
    exe = tmp_path / "python-sim"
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
        "src_content_digest": "digest-acceptance-sim-1",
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
        recorded_at_utc="2026-12-04T06:00:00Z",
    )


def _nonfictional_bundle(tmp_path: Path):
    binding = PhysicalTargetBinding(
        framework_target_id="apollo-v4-sa-phys-accept",
        amigent_roster_id="amiga-accept-1",
        machine_selector="V4SA-accept",
        network_endpoint="192.0.2.55:6801",
        tls_peer_identity=tls_fingerprint(PIN_MATERIAL),
        operator_hardware_identity="particular-instance:accept-board",
        status="operator_confirmed",
    )
    pre = build_operator_preflight_from_console_package(
        framework_target_id=binding.framework_target_id,
        record_id="preflight-accept-1",
        o1_session_header="operator-assisted Stage 2 acceptance; simulated",
        o2_environment="Workbench",
        o3_os_identity="ApolloOS release 9.5; Kickstart 51.51; Workbench 40.0",
        o6_host_runtime="dedicated simulated / amigent 1.5.0 / mcp 1.30.0",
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
        authorisation_id="auth-accept-real-1",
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
        registration_contract_digest=registration_contract_digest(binding),
        session_id="sess-accept-real-1",
        fictional=False,
        operator_supervision_confirmed=True,
        residual_host_egress_acknowledged=True,
        volatile_session_refresh_digest=refresh.contract_digest(),
        o5_daemon_tls_uncertainty_accepted=True,
    )
    return auth, pre, binding, identity, refresh


def _path_verification_bundle(tmp_path: Path):
    binding = PhysicalTargetBinding(
        framework_target_id="fictional-phys-accept-1",
        amigent_roster_id="amiga-fakeamiga-1",
        machine_selector="FakeAmigaAccept",
        network_endpoint="127.0.0.1:6801",
        tls_peer_identity=tls_fingerprint(PIN_MATERIAL),
        operator_hardware_identity="sim-hw:fakeamiga-accept",
        status="host_verified",
        notes=("path_verification FakeAmiga acceptance only",),
    )
    pre = fictional_complete_preflight(framework_target_id=binding.framework_target_id)
    identity = _runtime_identity(tmp_path)
    refresh = _refresh()
    auth = SessionAuthorisation(
        authorisation_id="auth-fakeamiga-accept-1",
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
        registration_contract_digest=registration_contract_digest(binding),
        session_id="sess-fakeamiga-accept-1",
        fictional=True,
        path_verification=True,
        operator_supervision_confirmed=True,
        residual_host_egress_acknowledged=True,
        volatile_session_refresh_digest=refresh.contract_digest(),
        o5_daemon_tls_uncertainty_accepted=True,
    )
    return auth, pre, binding, identity, refresh


def _prepare_operator_attestation(auth, identity, xdg: Path, refresh: SessionVolatileRefresh):
    root = Path(auth.authoritative_root)
    persist_session_volatile_refresh(
        authoritative_root=root, session_id=auth.session_id, refresh=refresh
    )
    proposal = build_session_approval_proposal(
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
    )
    persist_session_approval_proposal(authoritative_root=root, proposal=proposal)
    # Explicitly simulated operator response (not a live physical mint).
    attestation = record_operator_approval_response(
        proposal=proposal,
        operator_response_text=(
            f"I approve session contract {proposal.proposal_digest}"
        ),
    )
    attestation["epistemic_label"] = "explicitly-simulated-operator-response"
    return proposal, attestation


def test_integrated_fakeamiga_acceptance_sequence(tmp_path: Path) -> None:
    """Full intended sequence with simulated evidence on path-verification shape."""
    from atestframework.adapt.amigent.physical_admission import (
        POST_SESSION_OBSERVATION_NAMES,
        PhysicalAdmissionSession,
        finalize_physical_session_confirmation,
    )
    from atestframework.adapt.amigent.physical_limits import (
        ProviderLifetimeGuard,
        SessionDeadline,
    )
    from atestframework.adapt.amigent.physical_network import NetworkAdmissionContract
    from atestframework.results.types import (
        EvidenceCompleteness,
        FunctionalVerdict,
        InfrastructureOutcome,
        RunResult,
    )

    auth, _pre, binding, identity, refresh = _path_verification_bundle(tmp_path)
    xdg = tmp_path / "xdg-dedicated"
    xdg.mkdir()
    proposal, attestation = _prepare_operator_attestation(
        auth, identity, xdg, refresh
    )

    issued = issue_simulated_session_approval(
        authoritative_root=tmp_path,
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
        operator_approval_attestation=attestation,
    )
    assert issued.simulated_issuance is True
    raw = json.loads(
        (tmp_path / "auth_approvals" / f"{auth.authorisation_id}.issued").read_text(
            encoding="utf-8"
        )
    )
    assert raw["operator_approval_attestation"]["proposal_digest"] == (
        proposal.proposal_digest
    )
    assert raw["simulated_operator_approval"] is True

    claim = claim_authorisation_durably(
        authoritative_root=tmp_path,
        authorisation=auth,
        issued_approval=issued,
    )
    store = DispositionStore(tmp_path)
    run_id = store.begin_execution(
        binding.framework_target_id, "physical:restricted_admission"
    )
    associate_claim_with_run(claim_path=claim, authorisation=auth, run_id=run_id)
    ownership = seal_admitted_execution_ownership(
        authorisation=auth,
        run_id=run_id,
        claim_path=claim,
        approval=issued,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
    )
    verify_admitted_execution_ownership(
        authorisation=auth,
        admission_ownership=ownership,
        identity=identity,
        expected_xdg_config_home=xdg,
    )
    consume = mark_provider_launch_consumed(
        claim_path=claim, authorisation=auth, run_id=run_id, approval=issued
    )
    assert consume["provider_launch_consumed"] is True
    assert provider_launch_consume_path(claim).is_file()
    with pytest.raises(PermissionError, match="already consumed|concurrent"):
        mark_provider_launch_consumed(
            claim_path=claim, authorisation=auth, run_id=run_id, approval=issued
        )

    # Explicitly simulated TLS FakeAmiga baseline evidence (no live provider).
    evidence = tmp_path / "sessions" / auth.session_id / "evidence"
    evidence.mkdir(parents=True, exist_ok=True)
    baseline_payload = {
        "run_id": run_id,
        "session_id": auth.session_id,
        "framework_target_id": auth.framework_target_id,
        "epistemic_label": "explicitly-simulated-fakeamiga-baseline",
        "provenance_tier": "simulated_verification",
        "baseline": {"ok": True, "amiga_baseline_requests": 1},
        "provider_launch_count": 1,
        "tls_protected": True,
        "loopback_only": True,
    }
    (evidence / "baseline_result.json").write_text(
        json.dumps(baseline_payload), encoding="utf-8"
    )

    class _FakeExchange:
        def close(self) -> None:
            return None

        @property
        def transport(self):
            return self

        def verify_terminated(self, *, wait_s=None):
            return {"verified_exited": True, "returncode": 0}

        def force_terminate(self) -> None:
            return None

    class _Adapter:
        def __init__(self) -> None:
            self._result = RunResult(
                run_id=run_id,
                test_id="physical:restricted_admission",
                target_id=binding.framework_target_id,
                functional=FunctionalVerdict.NOT_EXECUTED,
                infrastructure=InfrastructureOutcome.COMPLETED,
                evidence_completeness=EvidenceCompleteness.COMPLETE,
                messages=["simulated fakeamiga baseline"],
            )
            (store.runs / run_id / "result.json").write_text(
                json.dumps(self._result.to_dict()), encoding="utf-8"
            )
            self._ev = evidence / "evidence-0001.json"
            self._ev.write_text(
                json.dumps(
                    {
                        "run_id": run_id,
                        "kind": "simulated_fakeamiga_baseline",
                        "epistemic_label": "explicitly-simulated",
                    }
                ),
                encoding="utf-8",
            )

        def last_result(self):
            return self._result

        def durable_evidence_paths(self):
            return (str(self._ev),)

        def automatic_recovery_action_counts(self):
            return {
                "retries": 0,
                "reconnects": 0,
                "fallback_transports": 0,
                "post_loss_probes": 0,
                "ordinary_requests_after_hold": 0,
            }

    session = PhysicalAdmissionSession(
        authorisation=auth,
        binding=binding,
        store=store,
        evidence_dir=evidence,
        network=NetworkAdmissionContract(
            contact_mode="physical",
            authorised_endpoint=auth.network_endpoint,
            tls_certificate_fingerprint=auth.tls_certificate_fingerprint,
            path_verification=True,
        ),
        deadline=SessionDeadline(wall_seconds=30.0),
        run_id=run_id,
        pin_selection={"tls_certificate_fingerprint": auth.tls_certificate_fingerprint},
        runtime_identity=identity,
        _exchange=_FakeExchange(),
        _adapter=_Adapter(),
        _lifetime=ProviderLifetimeGuard(wall_seconds=30.0, force_terminate=lambda: None),
    )
    session._lifetime.start()
    session._baseline_used = True
    term = session.close()
    assert term["verified_exited"] is True
    fd = term["final_disposition"]
    # Path-verification FakeAmiga completes immediately (not live physical PENDING).
    assert fd["awaiting_physical_confirmation"] is False
    assert fd["fully_complete"] is True
    assert fd["successful_baseline_collection"] is True
    assert fd["is_verified_operational_baseline"] is False
    assert (
        store.load_target(binding.framework_target_id).disposition
        is TargetDisposition.CLEAN
    )
    assert baseline_payload["provider_launch_count"] == 1
    assert baseline_payload["baseline"]["amiga_baseline_requests"] == 1

    # Non-fictional shape: pending confirmation → associated finalize → CLEAN.
    # Evidence remains explicitly simulated (no live-target mint / contact).
    nf_root = tmp_path / "nonfictional-confirm"
    nf_root.mkdir()
    nf_auth, _nf_pre, nf_binding, nf_identity, nf_refresh = _nonfictional_bundle(
        nf_root
    )
    nf_xdg = nf_root / "xdg"
    nf_xdg.mkdir()
    _nf_proposal, nf_att = _prepare_operator_attestation(
        nf_auth, nf_identity, nf_xdg, nf_refresh
    )
    nf_issued = issue_real_session_approval(
        authoritative_root=nf_root,
        authorisation=nf_auth,
        runtime_interpreter=nf_identity["executable"],
        dedicated_xdg_config_home=nf_xdg,
        operator_approval_attestation=nf_att,
    )
    assert nf_issued.simulated_issuance is False
    nf_claim = claim_authorisation_durably(
        authoritative_root=nf_root,
        authorisation=nf_auth,
        issued_approval=nf_issued,
    )
    nf_store = DispositionStore(nf_root)
    nf_run = nf_store.begin_execution(
        nf_binding.framework_target_id, "physical:restricted_admission"
    )
    associate_claim_with_run(
        claim_path=nf_claim, authorisation=nf_auth, run_id=nf_run
    )
    mark_provider_launch_consumed(
        claim_path=nf_claim,
        authorisation=nf_auth,
        run_id=nf_run,
        approval=nf_issued,
    )
    nf_evidence = nf_root / "sessions" / nf_auth.session_id / "evidence"
    nf_evidence.mkdir(parents=True, exist_ok=True)
    (nf_evidence / "baseline_result.json").write_text(
        json.dumps(
            {
                "run_id": nf_run,
                "session_id": nf_auth.session_id,
                "framework_target_id": nf_auth.framework_target_id,
                "epistemic_label": "explicitly-simulated-baseline-evidence",
                "baseline": {"ok": True},
            }
        ),
        encoding="utf-8",
    )
    (nf_store.runs / nf_run / "result.json").write_text(
        json.dumps(
            RunResult(
                run_id=nf_run,
                test_id="physical:restricted_admission",
                target_id=nf_binding.framework_target_id,
                functional=FunctionalVerdict.NOT_EXECUTED,
                infrastructure=InfrastructureOutcome.COMPLETED,
                evidence_completeness=EvidenceCompleteness.COMPLETE,
                messages=["simulated"],
            ).to_dict()
        ),
        encoding="utf-8",
    )
    nf_store.complete_execution_pending_operator_confirmation(
        nf_binding.framework_target_id,
        nf_run,
        session_id=nf_auth.session_id,
        authorisation_id=nf_auth.authorisation_id,
    )
    assert (
        nf_store.load_target(nf_binding.framework_target_id).disposition
        is TargetDisposition.PENDING_OPERATOR_CONFIRMATION
    )
    observations = {
        name: {
            "availability": "confirmed",
            "assessment": "adequate",
            "value": (
                f"explicitly-simulated post-session observation of {name} "
                f"for {nf_auth.session_id}"
            ),
        }
        for name in POST_SESSION_OBSERVATION_NAMES
    }
    result = finalize_physical_session_confirmation(
        store=nf_store,
        framework_target_id=nf_binding.framework_target_id,
        session_id=nf_auth.session_id,
        run_id=nf_run,
        observations=observations,
        evidence_dir=nf_evidence,
    )
    assert result["disposition"] == TargetDisposition.CLEAN.value
    assert result["is_verified_operational_baseline"] is True
    assert (
        nf_store.load_target(nf_binding.framework_target_id).disposition
        is TargetDisposition.CLEAN
    )


def test_altered_proposal_prevents_admission_before_launch(tmp_path: Path) -> None:
    from atestframework.adapt.amigent.physical_admission import (
        open_restricted_physical_admission_session,
    )
    from atestframework.adapt.amigent.physical_operator_approval import proposal_path

    auth, pre, binding, identity, refresh = _nonfictional_bundle(tmp_path)
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    proposal, attestation = _prepare_operator_attestation(
        auth, identity, xdg, refresh
    )
    issue_real_session_approval(
        authoritative_root=tmp_path,
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
        operator_approval_attestation=attestation,
    )
    # Alter persisted proposal after issuance.
    path = proposal_path(tmp_path, proposal.proposal_id)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["network_endpoint"] = "192.0.2.99:6801"
    path.write_text(json.dumps(data), encoding="utf-8")

    reg = PhysicalRegistrationStore(tmp_path)
    reg.register(binding)
    identity_path = tmp_path / "identity.json"
    identity_path.write_text(json.dumps(identity), encoding="utf-8")
    with pytest.raises(
        PermissionError,
        match="proposal_digest mismatch|persisted proposal|altered",
    ):
        open_restricted_physical_admission_session(
            registration=reg,
            binding=binding,
            authorisation=auth,
            preflight=pre,
            identity_path=identity_path,
            xdg_config_home=xdg,
            key="unused",
            ctl_port=1,
            claim_tier=CapabilityTier.OBSERVED,
        )


def test_altered_volatile_refresh_prevents_admission(tmp_path: Path) -> None:
    from atestframework.adapt.amigent.physical_admission import (
        open_restricted_physical_admission_session,
    )
    from atestframework.adapt.amigent.physical_preflight import volatile_refresh_path

    auth, pre, binding, identity, refresh = _nonfictional_bundle(tmp_path)
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    _proposal, attestation = _prepare_operator_attestation(
        auth, identity, xdg, refresh
    )
    issue_real_session_approval(
        authoritative_root=tmp_path,
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
        operator_approval_attestation=attestation,
    )
    path = volatile_refresh_path(tmp_path, auth.session_id)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["o7_memory_and_reserve"] = (
        "chip_free=1 B; fast_free=1 B; total_free=2 B; "
        "operator_reserve=adequate_for_single_baseline"
    )
    # Keep stale digest so content/digest mismatch is detected.
    path.write_text(json.dumps(data), encoding="utf-8")

    reg = PhysicalRegistrationStore(tmp_path)
    reg.register(binding)
    identity_path = tmp_path / "identity.json"
    identity_path.write_text(json.dumps(identity), encoding="utf-8")
    with pytest.raises(
        PermissionError,
        match="volatile refresh|SessionVolatileRefresh|digest mismatch",
    ):
        open_restricted_physical_admission_session(
            registration=reg,
            binding=binding,
            authorisation=auth,
            preflight=pre,
            identity_path=identity_path,
            xdg_config_home=xdg,
            key="unused",
            ctl_port=1,
            claim_tier=CapabilityTier.OBSERVED,
        )


def test_missing_approval_prevents_admission(tmp_path: Path) -> None:
    from atestframework.adapt.amigent.physical_admission import (
        open_restricted_physical_admission_session,
    )

    auth, pre, binding, identity, _refresh = _nonfictional_bundle(tmp_path)
    reg = PhysicalRegistrationStore(tmp_path)
    reg.register(binding)
    identity_path = tmp_path / "identity.json"
    identity_path.write_text(json.dumps(identity), encoding="utf-8")
    with pytest.raises(PermissionError, match="no durable issued approval"):
        open_restricted_physical_admission_session(
            registration=reg,
            binding=binding,
            authorisation=auth,
            preflight=pre,
            identity_path=identity_path,
            xdg_config_home=tmp_path / "xdg",
            key="unused",
            ctl_port=1,
            claim_tier=CapabilityTier.OBSERVED,
        )


def test_real_issuance_revalidates_provenance_on_load(tmp_path: Path) -> None:
    auth, _pre, _binding, identity, refresh = _nonfictional_bundle(tmp_path)
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    _proposal, attestation = _prepare_operator_attestation(
        auth, identity, xdg, refresh
    )
    issue_real_session_approval(
        authoritative_root=tmp_path,
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
        operator_approval_attestation=attestation,
    )
    loaded = require_issued_approval_for_nonfictional(
        authoritative_root=tmp_path,
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
    )
    assert loaded is not None
    assert loaded.simulated_issuance is False
    assert loaded.runtime_interpreter == str(
        Path(identity["executable"]).expanduser().absolute()
    )
