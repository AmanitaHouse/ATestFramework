"""ADR-0011 amended: bounded bootstrap discovery without supervision/manual O7."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from atestframework.adapt.amigent.physical_authorisation import (
    SessionAuthorisation,
    issue_real_session_approval,
    registration_contract_digest,
    require_issued_approval_for_nonfictional,
)
from atestframework.adapt.amigent.physical_binding import PhysicalTargetBinding
from atestframework.adapt.amigent.physical_network import tls_fingerprint
from atestframework.adapt.amigent.physical_operator_approval import (
    build_session_approval_proposal,
    persist_session_approval_proposal,
    record_operator_approval_response,
)
from atestframework.adapt.amigent.physical_preflight import (
    BootstrapPreTelemetryRecord,
    build_operator_preflight_from_console_package,
    persist_bootstrap_pre_telemetry,
)
from atestframework.disposition.store import DispositionStore, TargetDisposition

PIN_MATERIAL = b"-----BEGIN CERTIFICATE-----\nBOOTSTRAP\n-----END CERTIFICATE-----\n"
HIST_O7 = (
    "chip_free=12036376 B; fast_free=962306760 B; total_free=974343136 B; "
    "operator_reserve=adequate_for_single_baseline"
)


def _identity(tmp_path: Path) -> dict:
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
        "src_content_digest": "digest-bootstrap-1",
        "has_amiga_baseline": True,
    }


def _bootstrap_bundle(tmp_path: Path):
    binding = PhysicalTargetBinding(
        framework_target_id="apollo-v4-sa-phys-boot",
        amigent_roster_id="amiga-boot-1",
        machine_selector="V4SA",
        network_endpoint="192.0.2.80:6801",
        tls_peer_identity=tls_fingerprint(PIN_MATERIAL),
        operator_hardware_identity="particular-instance:bootstrap-board",
        status="operator_confirmed",
    )
    # Historical preflight retained; not claimed current by bootstrap record.
    pre = build_operator_preflight_from_console_package(
        framework_target_id=binding.framework_target_id,
        record_id="console-preflight-historical",
        o1_session_header="historical package retained",
        o2_environment="Workbench",
        o3_os_identity="ApolloOS release 9.5; Kickstart 51.51; Workbench 40.0",
        o6_host_runtime="dedicated candidate / amigent 1.5.0 / mcp 1.30.0",
        o7_memory_and_reserve=HIST_O7,
        o8_responsiveness_and_ram="responsive=yes; ram_usable=yes",
        o9_physical_recovery="recovery_available=yes; console+power",
        o10_binding=binding.framework_target_id,
        o11_package_seal="historical sealed",
        no_concurrent_amigents_confirmed=True,
    )
    boot = BootstrapPreTelemetryRecord(
        historical_preflight_record_id="console-preflight-historical",
        historical_o7_observed_at_utc="2026-12-04T04:10:26Z",
        historical_o8_observed_at_utc="2026-12-04T04:10:47Z",
        unattended_bootstrap_accepted=True,
        no_competing_clients_policy=True,
        residual_host_egress_accepted_for_bootstrap=True,
        o5_daemon_tls_uncertainty_accepted=True,
        limited_resource_effects_acknowledged=True,
        physical_recovery_known_available=True,
        recorded_at_utc="2026-12-04T05:15:00Z",
    )
    identity = _identity(tmp_path)
    auth = SessionAuthorisation(
        authorisation_id="auth-boot-1",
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
        authoritative_root=str(tmp_path.resolve()),
        preflight_contract_digest=pre.contract_digest(),
        registration_contract_digest=registration_contract_digest(binding),
        session_id="sess-boot-1",
        fictional=False,
        operation_class="bootstrap_discovery",
        operator_supervision_confirmed=False,
        residual_host_egress_acknowledged=True,
        volatile_session_refresh_digest=boot.contract_digest(),
        o5_daemon_tls_uncertainty_accepted=True,
    )
    return auth, pre, binding, identity, boot


def test_bootstrap_refuses_supervision_claim(tmp_path: Path) -> None:
    auth, pre, binding, identity, boot = _bootstrap_bundle(tmp_path)
    with pytest.raises(PermissionError, match="must not claim continuous"):
        SessionAuthorisation(
            authorisation_id="auth-boot-bad",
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
            authoritative_root=str(tmp_path.resolve()),
            preflight_contract_digest=pre.contract_digest(),
            registration_contract_digest=registration_contract_digest(binding),
            session_id="sess-boot-bad",
            fictional=False,
            operation_class="bootstrap_discovery",
            operator_supervision_confirmed=True,
            residual_host_egress_acknowledged=True,
            volatile_session_refresh_digest=boot.contract_digest(),
            o5_daemon_tls_uncertainty_accepted=True,
        )


def test_bootstrap_issuance_without_current_memory_or_supervision(
    tmp_path: Path,
) -> None:
    auth, _pre, _binding, identity, boot = _bootstrap_bundle(tmp_path)
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    persist_bootstrap_pre_telemetry(
        authoritative_root=tmp_path, session_id=auth.session_id, record=boot
    )
    proposal = build_session_approval_proposal(
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
    )
    assert proposal.operation_class == "bootstrap_discovery"
    assert proposal.operator_supervision_confirmed is False
    persist_session_approval_proposal(authoritative_root=tmp_path, proposal=proposal)
    att = record_operator_approval_response(
        proposal=proposal,
        operator_response_text=f"I approve session contract {proposal.proposal_digest}",
    )
    issued = issue_real_session_approval(
        authoritative_root=tmp_path,
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
        operator_approval_attestation=att,
    )
    assert issued.simulated_issuance is False
    loaded = require_issued_approval_for_nonfictional(
        authoritative_root=tmp_path,
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
    )
    assert loaded is not None


def test_bootstrap_success_completes_without_pending_confirmation(
    tmp_path: Path,
) -> None:
    from atestframework.adapt.amigent.physical_admission import PhysicalAdmissionSession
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

    auth, _pre, binding, identity, _boot = _bootstrap_bundle(tmp_path)
    assert auth.is_bootstrap_discovery() is True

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
        def __init__(self, store: DispositionStore, run_id: str, target: str, ev: Path):
            self._result = RunResult(
                run_id=run_id,
                test_id="physical:restricted_admission",
                target_id=target,
                functional=FunctionalVerdict.NOT_EXECUTED,
                infrastructure=InfrastructureOutcome.COMPLETED,
                evidence_completeness=EvidenceCompleteness.COMPLETE,
                messages=["bootstrap"],
            )
            (store.runs / run_id).mkdir(parents=True, exist_ok=True)
            (store.runs / run_id / "result.json").write_text(
                json.dumps(self._result.to_dict()), encoding="utf-8"
            )
            self._ev = ev / "evidence-0001.json"
            self._ev.write_text(
                json.dumps({"run_id": run_id, "kind": "bootstrap"}), encoding="utf-8"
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

    session_dir = tmp_path / "sessions" / auth.session_id
    evidence = session_dir / "evidence"
    evidence.mkdir(parents=True)
    (session_dir / "authorisation.json").write_text(
        json.dumps(auth.to_dict()), encoding="utf-8"
    )
    store = DispositionStore(tmp_path)
    run_id = store.begin_execution(
        binding.framework_target_id, "physical:restricted_admission"
    )
    (evidence / "baseline_result.json").write_text(
        json.dumps(
            {
                "run_id": run_id,
                "session_id": auth.session_id,
                "framework_target_id": auth.framework_target_id,
                "baseline": {"ok": True},
                "epistemic_label": "bootstrap-discovery-telemetry",
            }
        ),
        encoding="utf-8",
    )
    session = PhysicalAdmissionSession(
        authorisation=auth,
        binding=binding,
        store=store,
        evidence_dir=evidence,
        network=NetworkAdmissionContract(
            contact_mode="physical",
            authorised_endpoint=auth.network_endpoint,
            tls_certificate_fingerprint=auth.tls_certificate_fingerprint,
        ),
        deadline=SessionDeadline(wall_seconds=30.0),
        run_id=run_id,
        pin_selection={"tls_certificate_fingerprint": auth.tls_certificate_fingerprint},
        runtime_identity=identity,
        _exchange=_FakeExchange(),
        _adapter=_Adapter(store, run_id, binding.framework_target_id, evidence),
        _lifetime=ProviderLifetimeGuard(wall_seconds=30.0, force_terminate=lambda: None),
    )
    session._lifetime.start()
    session._baseline_used = True
    term = session.close()
    fd = term["final_disposition"]
    assert fd["bootstrap_discovery"] is True
    assert fd["awaiting_physical_confirmation"] is False
    assert fd["fully_complete"] is True
    assert fd["is_verified_operational_baseline"] is False
    assert (
        store.load_target(binding.framework_target_id).disposition
        is TargetDisposition.CLEAN
    )


def test_bootstrap_failure_retains_hold_without_operator(tmp_path: Path) -> None:
    from atestframework.adapt.amigent.physical_admission import PhysicalAdmissionSession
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

    auth, _pre, binding, identity, _boot = _bootstrap_bundle(tmp_path)

    class _FakeExchange:
        def close(self) -> None:
            return None

        @property
        def transport(self):
            return self

        def verify_terminated(self, *, wait_s=None):
            return {"verified_exited": True, "returncode": 1}

        def force_terminate(self) -> None:
            return None

    class _Adapter:
        def __init__(self, store: DispositionStore, run_id: str, target: str, ev: Path):
            self._result = RunResult(
                run_id=run_id,
                test_id="physical:restricted_admission",
                target_id=target,
                functional=FunctionalVerdict.NOT_EXECUTED,
                infrastructure=InfrastructureOutcome.COMMUNICATIONS_LOST,
                evidence_completeness=EvidenceCompleteness.PARTIAL,
                messages=["abnormal"],
                tainted=True,
            )
            (store.runs / run_id).mkdir(parents=True, exist_ok=True)
            (store.runs / run_id / "result.json").write_text(
                json.dumps(self._result.to_dict()), encoding="utf-8"
            )
            self._ev = ev / "evidence-0001.json"
            self._ev.write_text(
                json.dumps({"run_id": run_id, "kind": "fail"}), encoding="utf-8"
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

    session_dir = tmp_path / "sessions" / auth.session_id
    evidence = session_dir / "evidence"
    evidence.mkdir(parents=True)
    (session_dir / "authorisation.json").write_text(
        json.dumps(auth.to_dict()), encoding="utf-8"
    )
    store = DispositionStore(tmp_path)
    run_id = store.begin_execution(
        binding.framework_target_id, "physical:restricted_admission"
    )
    session = PhysicalAdmissionSession(
        authorisation=auth,
        binding=binding,
        store=store,
        evidence_dir=evidence,
        network=NetworkAdmissionContract(
            contact_mode="physical",
            authorised_endpoint=auth.network_endpoint,
            tls_certificate_fingerprint=auth.tls_certificate_fingerprint,
        ),
        deadline=SessionDeadline(wall_seconds=30.0),
        run_id=run_id,
        pin_selection={"tls_certificate_fingerprint": auth.tls_certificate_fingerprint},
        runtime_identity=identity,
        _exchange=_FakeExchange(),
        _adapter=_Adapter(store, run_id, binding.framework_target_id, evidence),
        _lifetime=ProviderLifetimeGuard(wall_seconds=30.0, force_terminate=lambda: None),
    )
    session._lifetime.start()
    session.interrupt_reason = "communications_loss"
    term = session.close()
    fd = term["final_disposition"]
    assert fd["exclusion_retained"] is True
    assert fd["fully_complete"] is not True
    assert store.marker_holder_state(binding.framework_target_id) == "active"
    ok, _reason = store.is_admissible(binding.framework_target_id)
    assert ok is False


def test_fakeamiga_bootstrap_without_current_memory_or_supervision(
    tmp_path: Path,
) -> None:
    """Isolated TLS FakeAmiga path-verification for unattended bootstrap."""
    from atestframework.adapt.amigent.physical_admission import PhysicalAdmissionSession
    from atestframework.adapt.amigent.physical_authorisation import (
        associate_claim_with_run,
        claim_authorisation_durably,
        issue_simulated_session_approval,
        mark_provider_launch_consumed,
        seal_admitted_execution_ownership,
        verify_admitted_execution_ownership,
    )
    from atestframework.adapt.amigent.physical_limits import (
        ProviderLifetimeGuard,
        SessionDeadline,
    )
    from atestframework.adapt.amigent.physical_network import NetworkAdmissionContract
    from atestframework.adapt.amigent.physical_preflight import (
        fictional_complete_preflight,
    )
    from atestframework.results.types import (
        EvidenceCompleteness,
        FunctionalVerdict,
        InfrastructureOutcome,
        RunResult,
    )

    binding = PhysicalTargetBinding(
        framework_target_id="fictional-phys-boot-1",
        amigent_roster_id="amiga-fakeamiga-boot",
        machine_selector="FakeAmigaBoot",
        network_endpoint="127.0.0.1:6801",
        tls_peer_identity=tls_fingerprint(PIN_MATERIAL),
        operator_hardware_identity="sim-hw:fakeamiga-boot",
        status="host_verified",
        notes=("path_verification FakeAmiga bootstrap only",),
    )
    pre = fictional_complete_preflight(framework_target_id=binding.framework_target_id)
    identity = _identity(tmp_path)
    boot = BootstrapPreTelemetryRecord(
        historical_preflight_record_id="fictional-preflight-retained",
        historical_o7_observed_at_utc="2026-12-04T04:10:26Z",
        historical_o8_observed_at_utc="2026-12-04T04:10:47Z",
        unattended_bootstrap_accepted=True,
        no_competing_clients_policy=True,
        residual_host_egress_accepted_for_bootstrap=True,
        o5_daemon_tls_uncertainty_accepted=True,
        limited_resource_effects_acknowledged=True,
        physical_recovery_known_available=True,
        recorded_at_utc="2026-12-04T05:20:00Z",
    )
    auth = SessionAuthorisation(
        authorisation_id="auth-fakeamiga-boot-1",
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
        authoritative_root=str(tmp_path.resolve()),
        preflight_contract_digest=pre.contract_digest(),
        registration_contract_digest=registration_contract_digest(binding),
        session_id="sess-fakeamiga-boot-1",
        fictional=True,
        path_verification=True,
        operation_class="bootstrap_discovery",
        operator_supervision_confirmed=False,
        residual_host_egress_acknowledged=True,
        volatile_session_refresh_digest=boot.contract_digest(),
        o5_daemon_tls_uncertainty_accepted=True,
    )
    xdg = tmp_path / "xdg-boot"
    xdg.mkdir()
    persist_bootstrap_pre_telemetry(
        authoritative_root=tmp_path, session_id=auth.session_id, record=boot
    )
    proposal = build_session_approval_proposal(
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
    )
    assert proposal.operation_class == "bootstrap_discovery"
    assert proposal.operator_supervision_confirmed is False
    persist_session_approval_proposal(authoritative_root=tmp_path, proposal=proposal)
    attestation = record_operator_approval_response(
        proposal=proposal,
        operator_response_text=f"I approve session contract {proposal.proposal_digest}",
    )
    attestation["epistemic_label"] = "explicitly-simulated-bootstrap-approval"
    issued = issue_simulated_session_approval(
        authoritative_root=tmp_path,
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
        operator_approval_attestation=attestation,
    )
    assert issued.simulated_issuance is True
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
    mark_provider_launch_consumed(
        claim_path=claim, authorisation=auth, run_id=run_id, approval=issued
    )

    evidence = tmp_path / "sessions" / auth.session_id / "evidence"
    evidence.mkdir(parents=True, exist_ok=True)
    (evidence / "baseline_result.json").write_text(
        json.dumps(
            {
                "run_id": run_id,
                "session_id": auth.session_id,
                "framework_target_id": auth.framework_target_id,
                "epistemic_label": "explicitly-simulated-fakeamiga-bootstrap",
                "baseline": {
                    "identity": "FakeAmigaBoot",
                    "os": "simulated",
                    "memory": "obtained_by_baseline",
                    "volumes": ["SYS:"],
                    "daemons": "unavailable_or_reported",
                    "responsive": True,
                },
                "amiga_baseline_requests": 1,
                "tls_protected": True,
                "loopback_only": True,
            }
        ),
        encoding="utf-8",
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
                messages=["simulated fakeamiga bootstrap"],
            )
            (store.runs / run_id / "result.json").write_text(
                json.dumps(self._result.to_dict()), encoding="utf-8"
            )
            self._ev = evidence / "evidence-0001.json"
            self._ev.write_text(
                json.dumps(
                    {
                        "run_id": run_id,
                        "kind": "simulated_fakeamiga_bootstrap",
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
    fd = term["final_disposition"]
    assert fd["bootstrap_discovery"] is True
    assert fd["awaiting_physical_confirmation"] is False
    assert fd["fully_complete"] is True
    assert fd["is_verified_operational_baseline"] is False
    assert (
        store.load_target(binding.framework_target_id).disposition
        is TargetDisposition.CLEAN
    )
