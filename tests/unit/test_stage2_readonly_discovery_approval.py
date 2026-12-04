"""R71–R75: autonomous readonly_discovery approval lifecycle (no physical contact)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import MappingProxyType

import pytest

from atestframework.adapt.amigent.physical_authorisation import (
    SessionAuthorisation,
    issue_real_session_approval,
    registration_contract_digest,
    require_issued_approval_for_nonfictional,
    revalidate_issued_approval_associations,
)
from atestframework.adapt.amigent.physical_binding import PhysicalTargetBinding
from atestframework.adapt.amigent.physical_network import tls_fingerprint
from atestframework.adapt.amigent.physical_operator_approval import (
    build_session_approval_proposal,
    load_session_approval_proposal,
    persist_session_approval_proposal,
    proposal_path,
    record_operator_approval_response,
    validate_complete_approved_contract,
    validate_operator_approval_attestation,
)
from atestframework.adapt.amigent.physical_preflight import (
    ReadonlyDiscoveryPreEvidence,
    SessionVolatileRefresh,
    build_operator_preflight_from_console_package,
    persist_readonly_discovery_pre_evidence,
    persist_session_volatile_refresh,
    validate_readonly_discovery_pre_evidence_for_authorisation,
)
from atestframework.adapt.amigent.physical_registration import PhysicalRegistrationStore
from atestframework.results.types import (
    EvidenceCompleteness,
    FunctionalVerdict,
    InfrastructureOutcome,
    RunResult,
)

PIN_MATERIAL = b"-----BEGIN CERTIFICATE-----\nREADONLY\n-----END CERTIFICATE-----\n"
RETAINED_RUN = "44d9f78a-9d54-4207-80fe-9aabf564eee6"
RETAINED_SESSION = "sess-retained-baseline-1"
RETAINED_AT = "2026-12-04T06:00:00Z"
RETAINED_REF = f"sessions/{RETAINED_SESSION}/evidence/baseline_result.json"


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
        "src_content_digest": "digest-readonly-1",
        "has_amiga_baseline": True,
    }


def _plant_retained_observed_baseline(
    tmp_path: Path,
    *,
    binding: PhysicalTargetBinding,
    run_id: str = RETAINED_RUN,
    session_id: str = RETAINED_SESSION,
    observed_at: str = RETAINED_AT,
    provenance_tier: str = "observed",
    provenance_source: str = "restricted_physical_observation",
    successful: bool = True,
    infrastructure: str = InfrastructureOutcome.COMPLETED.value,
    tainted: bool = False,
    register: bool = True,
    include_observed_at: bool = True,
    marker_started_at: str | None = None,
) -> str:
    """Construct temporary underlying Observed baseline evidence under the store."""
    if register:
        PhysicalRegistrationStore(tmp_path).register(binding)
    evidence = tmp_path / "sessions" / session_id / "evidence"
    evidence.mkdir(parents=True, exist_ok=True)
    ref = f"sessions/{session_id}/evidence/baseline_result.json"
    baseline_payload: dict = {
        "run_id": run_id,
        "session_id": session_id,
        "framework_target_id": binding.framework_target_id,
        "baseline": {
            "ok": True,
            "provenance_tier": provenance_tier,
            "provenance_source": provenance_source,
        },
        "operation_timing": {
            "elapsed_operation_s": 1.5,
            "enforced_budget_s": 60.0,
        },
    }
    if include_observed_at:
        baseline_payload["observed_at_utc"] = observed_at
    (evidence / "baseline_result.json").write_text(
        json.dumps(baseline_payload, indent=2) + "\n",
        encoding="utf-8",
    )
    (evidence / "final_disposition.json").write_text(
        json.dumps(
            {
                "run_id": run_id,
                "session_id": session_id,
                "framework_target_id": binding.framework_target_id,
                "successful_baseline_collection": successful,
                "is_verified_operational_baseline": False,
                "fully_complete": True,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    runs = tmp_path / "runs" / run_id
    runs.mkdir(parents=True, exist_ok=True)
    result = RunResult(
        run_id=run_id,
        test_id="physical:restricted_admission",
        target_id=binding.framework_target_id,
        functional=FunctionalVerdict.NOT_EXECUTED,
        infrastructure=InfrastructureOutcome(infrastructure)
        if infrastructure in InfrastructureOutcome._value2member_map_
        else InfrastructureOutcome.COMPLETED,
        evidence_completeness=EvidenceCompleteness.COMPLETE,
        messages=["retained observed baseline"],
        tainted=tainted,
    )
    # Allow injecting arbitrary infrastructure strings for negative tests.
    result_payload = result.to_dict()
    result_payload["infrastructure"] = infrastructure
    (runs / "result.json").write_text(
        json.dumps(result_payload, indent=2) + "\n", encoding="utf-8"
    )
    if marker_started_at is not None or not include_observed_at:
        started = marker_started_at or observed_at
        (runs / "marker.json").write_text(
            json.dumps(
                {
                    "run_id": run_id,
                    "target_id": binding.framework_target_id,
                    "test_id": "physical:restricted_admission",
                    "started_at": started,
                    "status": "completed",
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    return ref


HISTORICAL_RUN_START = "2026-12-04T05:27:19.548215+00:00"
HISTORICAL_RECONCILED_AT = "2026-12-04T05:38:09.125565+00:00"


def _plant_historical_reconciled_observed_baseline(
    tmp_path: Path,
    *,
    binding: PhysicalTargetBinding,
    run_id: str = RETAINED_RUN,
    session_id: str = RETAINED_SESSION,
    observation_started_at: str = HISTORICAL_RUN_START,
    reconciled_at: str = HISTORICAL_RECONCILED_AT,
    register: bool = True,
) -> str:
    """Sanitised fixture matching retained physical schema for run 44d9f78a…"""
    if register:
        PhysicalRegistrationStore(tmp_path).register(binding)
    evidence = tmp_path / "sessions" / session_id / "evidence"
    evidence.mkdir(parents=True, exist_ok=True)
    ref = f"sessions/{session_id}/evidence/baseline_result.json"
    # Historical writer never produced baseline_result.json when mapping failed.
    (evidence / "final_disposition.json").write_text(
        json.dumps(
            {
                "run_id": run_id,
                "session_id": session_id,
                "framework_target_id": binding.framework_target_id,
                "successful_baseline_collection": False,
                "is_verified_operational_baseline": False,
                "fully_complete": False,
                "interrupt_reason": "baseline_failure",
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    runs = tmp_path / "runs" / run_id
    runs.mkdir(parents=True, exist_ok=True)
    (runs / "result.json").write_text(
        json.dumps(
            {
                "run_id": run_id,
                "test_id": "discovery:restricted_baseline_inspect",
                "target_id": binding.framework_target_id,
                "functional": "NOT_EXECUTED",
                "infrastructure": "SETUP_FAILED",
                "evidence_completeness": "PARTIAL",
                "messages": ["baseline mapping failed; identity uncertain"],
                "tainted": True,
                "taint_reason": "identity_uncertain",
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    corrections = (
        tmp_path
        / "corrections"
        / "host-mapping-fix-1"
    )
    recon_dir = corrections / "reconciliation"
    recon_dir.mkdir(parents=True, exist_ok=True)
    recon_path = recon_dir / "host_processing_reconciliation.json"
    recon_path.write_text(
        json.dumps(
            {
                "kind": "host_processing_reconciliation",
                "epistemic_label": "host_defect_reconciliation_not_physical_recovery",
                "physical_contact": False,
                "verified_operational_baseline": False,
                "linked_original_run_id": run_id,
                "linked_session_id": session_id,
                "original_observation_at_utc": observation_started_at,
                "approved_at_utc": reconciled_at,
                "sole_host_mapping_defect": True,
                "roster_validated": True,
                "original_result_preserved": True,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (corrections / "mapped_baseline.json").write_text(
        json.dumps(
            {
                "kind": "offline_mapped_baseline_correction",
                "not_a_new_physical_observation": True,
                "physical_contact": False,
                "linked_original_run_id": run_id,
                "linked_session_id": session_id,
                "original_observation_at_utc": observation_started_at,
                "corrected_at_utc": "2026-12-04T05:31:36.841408+00:00",
                "provenance_tier": "observed",
                "provenance_source": "restricted_physical_observation",
                "associations": {
                    "framework_target_matches": True,
                    "session_matches": True,
                    "raw_run_id_matches": True,
                    "result_run_id_matches": True,
                    "authorisation_matches": True,
                    "issued_not_simulated": True,
                },
                "baseline": {
                    "provenance_tier": "observed",
                    "provenance_source": "restricted_physical_observation",
                    "os": {"fields": {"os": "ApolloOS", "cpu": "68080"}},
                },
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (runs / "marker.json").write_text(
        json.dumps(
            {
                "run_id": run_id,
                "target_id": binding.framework_target_id,
                "test_id": "physical:restricted_admission",
                "started_at": observation_started_at,
                "status": "host_processing_reconciled",
                "historical_result_preserved": True,
                "host_processing_reconciliation_path": str(recon_path.resolve()),
                "reconciled_at_utc": reconciled_at,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    targets = tmp_path / "targets"
    targets.mkdir(parents=True, exist_ok=True)
    (targets / f"{binding.framework_target_id}.json").write_text(
        json.dumps(
            {
                "target_id": binding.framework_target_id,
                "disposition": "CLEAN",
                "operator_confirmed": True,
                "recovery_verified": False,
                "recovery_evidence_path": str(recon_path.resolve()),
                "incomplete_run_ids": [run_id],
                "updated_at": reconciled_at,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return ref


def _readonly_pre_evidence(*, evidence_ref: str = RETAINED_REF) -> ReadonlyDiscoveryPreEvidence:
    return ReadonlyDiscoveryPreEvidence(
        retained_observed_baseline_run_id=RETAINED_RUN,
        retained_baseline_observed_at_utc=RETAINED_AT,
        retained_baseline_provenance_tier="observed",
        retained_baseline_evidence_ref=evidence_ref,
        unattended_readonly_discovery_accepted=True,
        no_competing_clients_policy=True,
        residual_host_egress_accepted_for_readonly_discovery=True,
        o5_daemon_tls_uncertainty_accepted=True,
        limited_resource_effects_acknowledged=True,
        physical_recovery_known_available=True,
        no_fresh_console_telemetry_required=True,
        no_rebootstrap_required=True,
        recorded_at_utc="2026-12-04T08:00:00Z",
    )


def _readonly_bundle(tmp_path: Path, *, plant_evidence: bool = True):
    binding = PhysicalTargetBinding(
        framework_target_id="apollo-v4-sa-phys-list",
        amigent_roster_id="amiga-list-1",
        machine_selector="V4SA",
        network_endpoint="192.0.2.80:6801",
        tls_peer_identity=tls_fingerprint(PIN_MATERIAL),
        operator_hardware_identity="particular-instance:list-board",
        status="operator_confirmed",
    )
    pre = build_operator_preflight_from_console_package(
        framework_target_id=binding.framework_target_id,
        record_id="console-preflight-historical-list",
        o1_session_header="historical package retained",
        o2_environment="Workbench",
        o3_os_identity="ApolloOS release 9.5; Kickstart 51.51; Workbench 40.0",
        o6_host_runtime="dedicated candidate / amigent 1.5.0 / mcp 1.30.0",
        o7_memory_and_reserve=(
            "chip_free=12036376 B; fast_free=962306760 B; total_free=974343136 B; "
            "operator_reserve=adequate_for_single_baseline"
        ),
        o8_responsiveness_and_ram="responsive=yes; ram_usable=yes",
        o9_physical_recovery="recovery_available=yes; console+power",
        o10_binding=binding.framework_target_id,
        o11_package_seal="historical sealed",
        no_concurrent_amigents_confirmed=True,
    )
    evidence_ref = RETAINED_REF
    if plant_evidence:
        evidence_ref = _plant_retained_observed_baseline(tmp_path, binding=binding)
    evidence = _readonly_pre_evidence(evidence_ref=evidence_ref)
    identity = _identity(tmp_path)
    auth = SessionAuthorisation(
        authorisation_id="auth-list-ro-1",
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
        session_id="sess-list-ro-1",
        fictional=False,
        permitted_operation="amiga_list",
        permitted_arguments={"path": "RAM:", "recursive": False},
        operation_class="readonly_discovery",
        operator_supervision_confirmed=False,
        residual_host_egress_acknowledged=True,
        volatile_session_refresh_digest=evidence.contract_digest(),
        o5_daemon_tls_uncertainty_accepted=True,
    )
    return auth, pre, binding, identity, evidence


def _issue_readonly(tmp_path: Path, auth, identity, evidence) -> None:
    xdg = tmp_path / "xdg"
    xdg.mkdir(exist_ok=True)
    persist_readonly_discovery_pre_evidence(
        authoritative_root=tmp_path, session_id=auth.session_id, record=evidence
    )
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
    return issue_real_session_approval(
        authoritative_root=tmp_path,
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
        operator_approval_attestation=att,
    ), proposal, att, xdg


def test_readonly_args_immutable_and_strict(tmp_path: Path) -> None:
    auth, *_rest = _readonly_bundle(tmp_path)
    assert isinstance(auth.permitted_arguments, MappingProxyType)
    with pytest.raises(TypeError):
        auth.permitted_arguments["recursive"] = True  # type: ignore[index]
    for bad in (0, 0.0, None, "False"):
        with pytest.raises(PermissionError):
            SessionAuthorisation(
                authorisation_id="auth-bad-args",
                contact_mode="physical",
                framework_target_id=auth.framework_target_id,
                amigent_roster_id=auth.amigent_roster_id,
                machine_selector=auth.machine_selector,
                network_endpoint=auth.network_endpoint,
                tls_certificate_fingerprint=auth.tls_certificate_fingerprint,
                operator_hardware_identity=auth.operator_hardware_identity,
                runtime_identity_digest=auth.runtime_identity_digest,
                runtime_package_file=auth.runtime_package_file,
                runtime_package_version=auth.runtime_package_version,
                runtime_mcp_version=auth.runtime_mcp_version,
                authoritative_root=auth.authoritative_root,
                preflight_contract_digest=auth.preflight_contract_digest,
                registration_contract_digest=auth.registration_contract_digest,
                session_id="sess-bad-args",
                fictional=False,
                permitted_operation="amiga_list",
                permitted_arguments={"path": "RAM:", "recursive": bad},
                operation_class="readonly_discovery",
                operator_supervision_confirmed=False,
                residual_host_egress_acknowledged=True,
                volatile_session_refresh_digest=auth.volatile_session_refresh_digest,
                o5_daemon_tls_uncertainty_accepted=True,
            )


def test_list_refuses_bootstrap_relabel(tmp_path: Path) -> None:
    auth, *_rest = _readonly_bundle(tmp_path)
    with pytest.raises(PermissionError, match="readonly_discovery"):
        SessionAuthorisation(
            authorisation_id="auth-relabel",
            contact_mode="physical",
            framework_target_id=auth.framework_target_id,
            amigent_roster_id=auth.amigent_roster_id,
            machine_selector=auth.machine_selector,
            network_endpoint=auth.network_endpoint,
            tls_certificate_fingerprint=auth.tls_certificate_fingerprint,
            operator_hardware_identity=auth.operator_hardware_identity,
            runtime_identity_digest=auth.runtime_identity_digest,
            runtime_package_file=auth.runtime_package_file,
            runtime_package_version=auth.runtime_package_version,
            runtime_mcp_version=auth.runtime_mcp_version,
            authoritative_root=auth.authoritative_root,
            preflight_contract_digest=auth.preflight_contract_digest,
            registration_contract_digest=auth.registration_contract_digest,
            session_id="sess-relabel",
            fictional=False,
            permitted_operation="amiga_list",
            permitted_arguments={"path": "RAM:", "recursive": False},
            operation_class="bootstrap_discovery",
            operator_supervision_confirmed=False,
            residual_host_egress_acknowledged=True,
            volatile_session_refresh_digest=auth.volatile_session_refresh_digest,
            o5_daemon_tls_uncertainty_accepted=True,
        )


def test_readonly_issuance_without_supervision_or_manual_telemetry(
    tmp_path: Path,
) -> None:
    auth, _pre, _binding, identity, evidence = _readonly_bundle(tmp_path)
    issued, proposal, _att, xdg = _issue_readonly(tmp_path, auth, identity, evidence)
    assert issued.simulated_issuance is False
    assert proposal.operation_class == "readonly_discovery"
    assert proposal.operator_supervision_confirmed is False
    loaded = require_issued_approval_for_nonfictional(
        authoritative_root=tmp_path,
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
    )
    assert loaded is not None
    revalidated = revalidate_issued_approval_associations(
        authoritative_root=tmp_path,
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
    )
    assert revalidated.authorisation_id == auth.authorisation_id


def test_readonly_refuses_supervision_claim(tmp_path: Path) -> None:
    auth, *_rest = _readonly_bundle(tmp_path)
    with pytest.raises(PermissionError, match="must not claim continuous"):
        SessionAuthorisation(
            authorisation_id="auth-sup",
            contact_mode="physical",
            framework_target_id=auth.framework_target_id,
            amigent_roster_id=auth.amigent_roster_id,
            machine_selector=auth.machine_selector,
            network_endpoint=auth.network_endpoint,
            tls_certificate_fingerprint=auth.tls_certificate_fingerprint,
            operator_hardware_identity=auth.operator_hardware_identity,
            runtime_identity_digest=auth.runtime_identity_digest,
            runtime_package_file=auth.runtime_package_file,
            runtime_package_version=auth.runtime_package_version,
            runtime_mcp_version=auth.runtime_mcp_version,
            authoritative_root=auth.authoritative_root,
            preflight_contract_digest=auth.preflight_contract_digest,
            registration_contract_digest=auth.registration_contract_digest,
            session_id="sess-sup",
            fictional=False,
            permitted_operation="amiga_list",
            permitted_arguments={"path": "RAM:", "recursive": False},
            operation_class="readonly_discovery",
            operator_supervision_confirmed=True,
            residual_host_egress_acknowledged=True,
            volatile_session_refresh_digest=auth.volatile_session_refresh_digest,
            o5_daemon_tls_uncertainty_accepted=True,
        )


def test_readonly_issuance_refuses_missing_retained_evidence(tmp_path: Path) -> None:
    auth, _pre, binding, identity, evidence = _readonly_bundle(
        tmp_path, plant_evidence=False
    )
    PhysicalRegistrationStore(tmp_path).register(binding)
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    persist_readonly_discovery_pre_evidence(
        authoritative_root=tmp_path, session_id=auth.session_id, record=evidence
    )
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
    with pytest.raises(PermissionError, match="baseline evidence missing"):
        issue_real_session_approval(
            authoritative_root=tmp_path,
            authorisation=auth,
            runtime_interpreter=identity["executable"],
            dedicated_xdg_config_home=xdg,
            operator_approval_attestation=att,
        )


@pytest.mark.parametrize(
    "mutator,match",
    [
        (
            lambda p, b: _plant_retained_observed_baseline(
                p, binding=b, provenance_tier="simulated_verification",
                provenance_source="isolated_amigent_fakeamiga",
            ),
            "observed",
        ),
        (
            lambda p, b: _plant_retained_observed_baseline(
                p, binding=b, successful=False
            ),
            "successful",
        ),
        (
            lambda p, b: _plant_retained_observed_baseline(
                p, binding=b, infrastructure="COMMUNICATIONS_LOST"
            ),
            "COMPLETED",
        ),
        (
            lambda p, b: _plant_retained_observed_baseline(
                p, binding=b, observed_at="2099-01-01T00:00:00Z"
            ),
            "observed_at_utc",
        ),
    ],
)
def test_readonly_issuance_refuses_bad_underlying_baseline(
    tmp_path: Path, mutator, match: str
) -> None:
    binding = PhysicalTargetBinding(
        framework_target_id="apollo-v4-sa-phys-list",
        amigent_roster_id="amiga-list-1",
        machine_selector="V4SA",
        network_endpoint="192.0.2.80:6801",
        tls_peer_identity=tls_fingerprint(PIN_MATERIAL),
        operator_hardware_identity="particular-instance:list-board",
        status="operator_confirmed",
    )
    ref = mutator(tmp_path, binding)
    auth, _pre, _binding, identity, evidence = _readonly_bundle(
        tmp_path, plant_evidence=False
    )
    # Rebuild evidence/auth against the mutated planted ref.
    evidence = _readonly_pre_evidence(evidence_ref=ref)
    auth = SessionAuthorisation(
        authorisation_id=auth.authorisation_id,
        contact_mode="physical",
        framework_target_id=binding.framework_target_id,
        amigent_roster_id=binding.amigent_roster_id,
        machine_selector=binding.machine_selector,
        network_endpoint=binding.network_endpoint,
        tls_certificate_fingerprint=binding.tls_peer_identity,
        operator_hardware_identity=binding.operator_hardware_identity,
        runtime_identity_digest=auth.runtime_identity_digest,
        runtime_package_file=auth.runtime_package_file,
        runtime_package_version=auth.runtime_package_version,
        runtime_mcp_version=auth.runtime_mcp_version,
        authoritative_root=str(tmp_path.resolve()),
        preflight_contract_digest=auth.preflight_contract_digest,
        registration_contract_digest=registration_contract_digest(binding),
        session_id=auth.session_id,
        fictional=False,
        permitted_operation="amiga_list",
        permitted_arguments={"path": "RAM:", "recursive": False},
        operation_class="readonly_discovery",
        operator_supervision_confirmed=False,
        residual_host_egress_acknowledged=True,
        volatile_session_refresh_digest=evidence.contract_digest(),
        o5_daemon_tls_uncertainty_accepted=True,
    )
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    persist_readonly_discovery_pre_evidence(
        authoritative_root=tmp_path, session_id=auth.session_id, record=evidence
    )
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
    with pytest.raises(PermissionError, match=match):
        issue_real_session_approval(
            authoritative_root=tmp_path,
            authorisation=auth,
            runtime_interpreter=identity["executable"],
            dedicated_xdg_config_home=xdg,
            operator_approval_attestation=att,
        )


def test_readonly_issuance_refuses_altered_underlying_baseline_file(
    tmp_path: Path,
) -> None:
    auth, _pre, binding, identity, evidence = _readonly_bundle(tmp_path)
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    persist_readonly_discovery_pre_evidence(
        authoritative_root=tmp_path, session_id=auth.session_id, record=evidence
    )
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
    # Alter underlying baseline after reference digest was sealed.
    path = tmp_path / RETAINED_REF
    data = json.loads(path.read_text(encoding="utf-8"))
    data["baseline"]["provenance_tier"] = "simulated_verification"
    data["baseline"]["provenance_source"] = "isolated_amigent_fakeamiga"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(PermissionError, match="observed"):
        issue_real_session_approval(
            authoritative_root=tmp_path,
            authorisation=auth,
            runtime_interpreter=identity["executable"],
            dedicated_xdg_config_home=xdg,
            operator_approval_attestation=att,
        )


def test_proposal_own_arguments_validated_at_approval_boundary(tmp_path: Path) -> None:
    auth, _pre, _binding, identity, evidence = _readonly_bundle(tmp_path)
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    persist_readonly_discovery_pre_evidence(
        authoritative_root=tmp_path, session_id=auth.session_id, record=evidence
    )
    proposal = build_session_approval_proposal(
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
    )
    # Malformed proposal object (not re-digested) must be refused by contract check.
    bad = proposal.__class__(
        **{
            **{k: getattr(proposal, k) for k in proposal.__dataclass_fields__},
            "permitted_arguments": {"path": "RAM:", "recursive": 0},
        }
    )
    with pytest.raises(PermissionError, match="Boolean False|proposal amiga_list"):
        validate_complete_approved_contract(
            authorisation=auth,
            proposal=bad,
            runtime_interpreter=identity["executable"],
            dedicated_xdg_config_home=xdg,
        )


def test_attestation_argument_fields_must_match_contract(tmp_path: Path) -> None:
    auth, _pre, _binding, identity, evidence = _readonly_bundle(tmp_path)
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    persist_readonly_discovery_pre_evidence(
        authoritative_root=tmp_path, session_id=auth.session_id, record=evidence
    )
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
    att = dict(att)
    att["permitted_arguments"] = {"path": "RAM:", "recursive": 0}
    with pytest.raises(PermissionError, match="permitted_arguments|Boolean False"):
        validate_operator_approval_attestation(
            att,
            authorisation=auth,
            runtime_interpreter=identity["executable"],
            dedicated_xdg_config_home=xdg,
            authoritative_root=tmp_path,
        )
    att["permitted_arguments"] = {"path": "RAM:", "recursive": False, "extra": 1}
    with pytest.raises(PermissionError, match="permitted_arguments|exact argument"):
        validate_operator_approval_attestation(
            att,
            authorisation=auth,
            runtime_interpreter=identity["executable"],
            dedicated_xdg_config_home=xdg,
            authoritative_root=tmp_path,
        )
    att["permitted_arguments"] = {"path": "RAM:", "recursive": False}
    att["operation_class"] = "bootstrap_discovery"
    with pytest.raises(PermissionError, match="operation_class"):
        validate_operator_approval_attestation(
            att,
            authorisation=auth,
            runtime_interpreter=identity["executable"],
            dedicated_xdg_config_home=xdg,
            authoritative_root=tmp_path,
        )


def test_historical_baseline_proposal_without_permitted_arguments(
    tmp_path: Path,
) -> None:
    """Pre-list proposals omit permitted_arguments; digests stay readable historical-only.

    Historical baseline authorisation digests that were sealed before
    ``permitted_arguments`` entered the proposal payload remain loadable for
    provenance. They are not rewritten and must not be reused for new list
    authorisations (which require exact immutable arguments).
    """
    binding = PhysicalTargetBinding(
        framework_target_id="apollo-v4-sa-hist",
        amigent_roster_id="amiga-hist-1",
        machine_selector="V4SA",
        network_endpoint="192.0.2.80:6801",
        tls_peer_identity=tls_fingerprint(PIN_MATERIAL),
        operator_hardware_identity="particular-instance:hist",
        status="operator_confirmed",
    )
    identity = _identity(tmp_path)
    refresh = SessionVolatileRefresh(
        o7_memory_and_reserve=(
            "chip_free=1 B; fast_free=1 B; total_free=2 B; "
            "operator_reserve=adequate_for_single_baseline"
        ),
        o8_responsiveness_and_ram="responsive=yes; ram_usable=yes",
        continued_supervision=True,
        no_competing_clients=True,
        stable_conditions_unchanged=True,
        o5_daemon_tls_uncertainty_accepted=True,
        recorded_at_utc="2026-12-04T04:00:00Z",
    )
    auth = SessionAuthorisation(
        authorisation_id="auth-hist-1",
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
        preflight_contract_digest="p" * 64,
        registration_contract_digest=registration_contract_digest(binding),
        session_id="sess-hist-1",
        fictional=False,
        permitted_operation="amiga_baseline",
        permitted_arguments={},
        operation_class="supervised_session",
        operator_supervision_confirmed=True,
        residual_host_egress_acknowledged=True,
        volatile_session_refresh_digest=refresh.contract_digest(),
        o5_daemon_tls_uncertainty_accepted=True,
    )
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    proposal = build_session_approval_proposal(
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
    )
    path = proposal_path(tmp_path, proposal.proposal_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    stored = proposal.to_dict()
    digest_body = {
        k: v
        for k, v in stored.items()
        if k not in {"proposal_digest", "permitted_arguments"}
    }
    historical_digest = hashlib.sha256(
        json.dumps(digest_body, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    del stored["permitted_arguments"]
    stored["proposal_digest"] = historical_digest
    path.write_text(json.dumps(stored, indent=2) + "\n", encoding="utf-8")
    loaded = load_session_approval_proposal(
        authoritative_root=tmp_path, proposal_id=proposal.proposal_id
    )
    assert loaded.permitted_arguments == {}
    assert loaded.proposal_digest == historical_digest


def test_historical_baseline_result_without_observed_at_utc_uses_run_start(
    tmp_path: Path,
) -> None:
    """Main-branch baseline_result omitted observed_at_utc; use marker started_at."""
    auth, _pre, binding, identity, _evidence = _readonly_bundle(
        tmp_path, plant_evidence=False
    )
    ref = _plant_retained_observed_baseline(
        tmp_path,
        binding=binding,
        include_observed_at=False,
        marker_started_at=RETAINED_AT,
    )
    evidence = _readonly_pre_evidence(evidence_ref=ref)
    auth = SessionAuthorisation(
        authorisation_id=auth.authorisation_id,
        contact_mode="physical",
        framework_target_id=binding.framework_target_id,
        amigent_roster_id=binding.amigent_roster_id,
        machine_selector=binding.machine_selector,
        network_endpoint=binding.network_endpoint,
        tls_certificate_fingerprint=binding.tls_peer_identity,
        operator_hardware_identity=binding.operator_hardware_identity,
        runtime_identity_digest=auth.runtime_identity_digest,
        runtime_package_file=auth.runtime_package_file,
        runtime_package_version=auth.runtime_package_version,
        runtime_mcp_version=auth.runtime_mcp_version,
        authoritative_root=str(tmp_path.resolve()),
        preflight_contract_digest=auth.preflight_contract_digest,
        registration_contract_digest=registration_contract_digest(binding),
        session_id=auth.session_id,
        fictional=False,
        permitted_operation="amiga_list",
        permitted_arguments={"path": "RAM:", "recursive": False},
        operation_class="readonly_discovery",
        operator_supervision_confirmed=False,
        residual_host_egress_acknowledged=True,
        volatile_session_refresh_digest=evidence.contract_digest(),
        o5_daemon_tls_uncertainty_accepted=True,
    )
    issued, _proposal, _att, _xdg = _issue_readonly(tmp_path, auth, identity, evidence)
    assert issued.simulated_issuance is False


def test_historical_baseline_without_observed_at_refuses_marker_mismatch(
    tmp_path: Path,
) -> None:
    auth, _pre, binding, identity, _evidence = _readonly_bundle(
        tmp_path, plant_evidence=False
    )
    ref = _plant_retained_observed_baseline(
        tmp_path,
        binding=binding,
        include_observed_at=False,
        marker_started_at="2099-01-01T00:00:00Z",
    )
    evidence = _readonly_pre_evidence(evidence_ref=ref)
    auth = SessionAuthorisation(
        authorisation_id=auth.authorisation_id,
        contact_mode="physical",
        framework_target_id=binding.framework_target_id,
        amigent_roster_id=binding.amigent_roster_id,
        machine_selector=binding.machine_selector,
        network_endpoint=binding.network_endpoint,
        tls_certificate_fingerprint=binding.tls_peer_identity,
        operator_hardware_identity=binding.operator_hardware_identity,
        runtime_identity_digest=auth.runtime_identity_digest,
        runtime_package_file=auth.runtime_package_file,
        runtime_package_version=auth.runtime_package_version,
        runtime_mcp_version=auth.runtime_mcp_version,
        authoritative_root=str(tmp_path.resolve()),
        preflight_contract_digest=auth.preflight_contract_digest,
        registration_contract_digest=registration_contract_digest(binding),
        session_id=auth.session_id,
        fictional=False,
        permitted_operation="amiga_list",
        permitted_arguments={"path": "RAM:", "recursive": False},
        operation_class="readonly_discovery",
        operator_supervision_confirmed=False,
        residual_host_egress_acknowledged=True,
        volatile_session_refresh_digest=evidence.contract_digest(),
        o5_daemon_tls_uncertainty_accepted=True,
    )
    with pytest.raises(PermissionError, match="started_at|observation time"):
        _issue_readonly(tmp_path, auth, identity, evidence)


def test_historical_reconciled_physical_schema_validates(tmp_path: Path) -> None:
    """Sanitised fixture of retained run 44d9f78a… schema must validate offline."""
    binding = PhysicalTargetBinding(
        framework_target_id="apollo-v4-sa-phys-list",
        amigent_roster_id="amiga-list-1",
        machine_selector="V4SA",
        network_endpoint="192.0.2.80:6801",
        tls_peer_identity=tls_fingerprint(PIN_MATERIAL),
        operator_hardware_identity="particular-instance:list-board",
        status="operator_confirmed",
    )
    ref = _plant_historical_reconciled_observed_baseline(tmp_path, binding=binding)
    evidence = ReadonlyDiscoveryPreEvidence(
        retained_observed_baseline_run_id=RETAINED_RUN,
        retained_baseline_observed_at_utc=HISTORICAL_RUN_START,
        retained_baseline_provenance_tier="observed",
        retained_baseline_evidence_ref=ref,
        unattended_readonly_discovery_accepted=True,
        no_competing_clients_policy=True,
        residual_host_egress_accepted_for_readonly_discovery=True,
        o5_daemon_tls_uncertainty_accepted=True,
        limited_resource_effects_acknowledged=True,
        physical_recovery_known_available=True,
        no_fresh_console_telemetry_required=True,
        no_rebootstrap_required=True,
        recorded_at_utc="2026-12-04T08:00:00Z",
    )
    identity = _identity(tmp_path)
    auth = SessionAuthorisation(
        authorisation_id="auth-hist-reconciled",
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
        preflight_contract_digest="p" * 64,
        registration_contract_digest=registration_contract_digest(binding),
        session_id="sess-hist-reconciled",
        fictional=False,
        permitted_operation="amiga_list",
        permitted_arguments={"path": "RAM:", "recursive": False},
        operation_class="readonly_discovery",
        operator_supervision_confirmed=False,
        residual_host_egress_acknowledged=True,
        volatile_session_refresh_digest=evidence.contract_digest(),
        o5_daemon_tls_uncertainty_accepted=True,
    )
    validate_readonly_discovery_pre_evidence_for_authorisation(
        evidence,
        authorisation_volatile_digest=evidence.contract_digest(),
        authoritative_root=tmp_path,
        authorisation=auth,
    )


def test_historical_reconciled_refuses_completion_time_as_observation(
    tmp_path: Path,
) -> None:
    binding = PhysicalTargetBinding(
        framework_target_id="apollo-v4-sa-phys-list",
        amigent_roster_id="amiga-list-1",
        machine_selector="V4SA",
        network_endpoint="192.0.2.80:6801",
        tls_peer_identity=tls_fingerprint(PIN_MATERIAL),
        operator_hardware_identity="particular-instance:list-board",
        status="operator_confirmed",
    )
    ref = _plant_historical_reconciled_observed_baseline(tmp_path, binding=binding)
    evidence = ReadonlyDiscoveryPreEvidence(
        retained_observed_baseline_run_id=RETAINED_RUN,
        # Intentionally the reconciliation completion time — must be refused.
        retained_baseline_observed_at_utc=HISTORICAL_RECONCILED_AT,
        retained_baseline_provenance_tier="observed",
        retained_baseline_evidence_ref=ref,
        unattended_readonly_discovery_accepted=True,
        no_competing_clients_policy=True,
        residual_host_egress_accepted_for_readonly_discovery=True,
        o5_daemon_tls_uncertainty_accepted=True,
        limited_resource_effects_acknowledged=True,
        physical_recovery_known_available=True,
        no_fresh_console_telemetry_required=True,
        no_rebootstrap_required=True,
        recorded_at_utc="2026-12-04T08:00:00Z",
    )
    identity = _identity(tmp_path)
    auth = SessionAuthorisation(
        authorisation_id="auth-hist-bad-ts",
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
        preflight_contract_digest="p" * 64,
        registration_contract_digest=registration_contract_digest(binding),
        session_id="sess-hist-bad-ts",
        fictional=False,
        permitted_operation="amiga_list",
        permitted_arguments={"path": "RAM:", "recursive": False},
        operation_class="readonly_discovery",
        operator_supervision_confirmed=False,
        residual_host_egress_acknowledged=True,
        volatile_session_refresh_digest=evidence.contract_digest(),
        o5_daemon_tls_uncertainty_accepted=True,
    )
    with pytest.raises(PermissionError, match="completion|reconciled_at|observation"):
        validate_readonly_discovery_pre_evidence_for_authorisation(
            evidence,
            authorisation_volatile_digest=evidence.contract_digest(),
            authoritative_root=tmp_path,
            authorisation=auth,
        )


def test_supervised_session_still_requires_volatile_refresh(tmp_path: Path) -> None:
    binding = PhysicalTargetBinding(
        framework_target_id="apollo-v4-sa-sup",
        amigent_roster_id="amiga-sup-1",
        machine_selector="V4SA",
        network_endpoint="192.0.2.80:6801",
        tls_peer_identity=tls_fingerprint(PIN_MATERIAL),
        operator_hardware_identity="particular-instance:sup",
        status="operator_confirmed",
    )
    identity = _identity(tmp_path)
    refresh = SessionVolatileRefresh(
        o7_memory_and_reserve=(
            "chip_free=1 B; fast_free=1 B; total_free=2 B; "
            "operator_reserve=adequate_for_single_baseline"
        ),
        o8_responsiveness_and_ram="responsive=yes; ram_usable=yes",
        continued_supervision=True,
        no_competing_clients=True,
        stable_conditions_unchanged=True,
        o5_daemon_tls_uncertainty_accepted=True,
        recorded_at_utc="2026-12-04T04:00:00Z",
    )
    auth = SessionAuthorisation(
        authorisation_id="auth-sup-1",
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
        preflight_contract_digest="p" * 64,
        registration_contract_digest=registration_contract_digest(binding),
        session_id="sess-sup-1",
        fictional=False,
        permitted_operation="amiga_baseline",
        permitted_arguments={},
        operation_class="supervised_session",
        operator_supervision_confirmed=True,
        residual_host_egress_acknowledged=True,
        volatile_session_refresh_digest=refresh.contract_digest(),
        o5_daemon_tls_uncertainty_accepted=True,
    )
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
    with pytest.raises(PermissionError, match="SessionVolatileRefresh"):
        issue_real_session_approval(
            authoritative_root=tmp_path,
            authorisation=auth,
            runtime_interpreter=identity["executable"],
            dedicated_xdg_config_home=xdg,
            operator_approval_attestation=att,
        )
    persist_session_volatile_refresh(
        authoritative_root=tmp_path, session_id=auth.session_id, refresh=refresh
    )
    issued = issue_real_session_approval(
        authoritative_root=tmp_path,
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
        operator_approval_attestation=att,
    )
    assert issued.simulated_issuance is False
