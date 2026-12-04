"""R79: readonly_discovery approval lifecycle for defaults-only amiga_screen_text.

Reuses the PR #19 retained-baseline / attestation patterns with the screen-text
contract. No physical contact.
"""

from __future__ import annotations

import threading
from pathlib import Path
from types import MappingProxyType

import pytest

from atestframework.adapt.amigent.physical_authorisation import (
    SessionAuthorisation,
    associate_claim_with_run,
    claim_authorisation_durably,
    issue_real_session_approval,
    issue_simulated_session_approval,
    mark_provider_launch_consumed,
    mint_simulated_physical_path_authorisation,
    provider_launch_consume_path,
    registration_contract_digest,
    require_issued_approval_for_nonfictional,
    revalidate_issued_approval_associations,
)
from atestframework.adapt.amigent.physical_binding import PhysicalTargetBinding
from atestframework.adapt.amigent.physical_network import tls_fingerprint
from atestframework.adapt.amigent.physical_operator_approval import (
    build_session_approval_proposal,
    persist_session_approval_proposal,
    record_operator_approval_response,
    validate_complete_approved_contract,
    validate_operator_approval_attestation,
)
from atestframework.adapt.amigent.physical_preflight import (
    build_operator_preflight_from_console_package,
    fictional_complete_preflight,
    persist_readonly_discovery_pre_evidence,
)
from atestframework.adapt.amigent.screen_text_admission import (
    ADMITTED_SCREEN_TEXT_ARGUMENTS,
)
from atestframework.disposition.store import DispositionStore

# Reuse planting helpers from the list readonly lifecycle suite.
from test_stage2_readonly_discovery_approval import (  # noqa: E402
    PIN_MATERIAL,
    RETAINED_REF,
    _identity,
    _plant_historical_reconciled_observed_baseline,
    _plant_retained_observed_baseline,
    _readonly_pre_evidence,
    HISTORICAL_RUN_START,
)


def _screen_text_bundle(tmp_path: Path, *, plant_evidence: bool = True):
    binding = PhysicalTargetBinding(
        framework_target_id="apollo-v4-sa-phys-st",
        amigent_roster_id="amiga-st-1",
        machine_selector="V4SA",
        network_endpoint="192.0.2.80:6801",
        tls_peer_identity=tls_fingerprint(PIN_MATERIAL),
        operator_hardware_identity="particular-instance:st-board",
        status="operator_confirmed",
    )
    pre = build_operator_preflight_from_console_package(
        framework_target_id=binding.framework_target_id,
        record_id="console-preflight-historical-st",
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
        authorisation_id="auth-st-ro-1",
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
        session_id="sess-st-ro-1",
        fictional=False,
        permitted_operation="amiga_screen_text",
        permitted_arguments=dict(ADMITTED_SCREEN_TEXT_ARGUMENTS),
        operation_class="readonly_discovery",
        operator_supervision_confirmed=False,
        residual_host_egress_acknowledged=True,
        volatile_session_refresh_digest=evidence.contract_digest(),
        o5_daemon_tls_uncertainty_accepted=True,
    )
    return auth, binding, identity, evidence


def _issue_screen_text(tmp_path: Path, auth, identity, evidence):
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
    issued = issue_real_session_approval(
        authoritative_root=tmp_path,
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
        operator_approval_attestation=att,
    )
    return issued, proposal, att, xdg


def test_screen_text_args_immutable_and_strict(tmp_path: Path) -> None:
    auth, *_rest = _screen_text_bundle(tmp_path)
    assert isinstance(auth.permitted_arguments, MappingProxyType)
    with pytest.raises(TypeError):
        auth.permitted_arguments["hidden"] = True  # type: ignore[index]
    for bad in (0, 1, "False", None):
        with pytest.raises(PermissionError):
            SessionAuthorisation(
                authorisation_id="auth-st-bad-args",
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
                session_id="sess-st-bad-args",
                fictional=False,
                permitted_operation="amiga_screen_text",
                permitted_arguments={**ADMITTED_SCREEN_TEXT_ARGUMENTS, "hidden": bad},
                operation_class="readonly_discovery",
                operator_supervision_confirmed=False,
                residual_host_egress_acknowledged=True,
                volatile_session_refresh_digest=auth.volatile_session_refresh_digest,
                o5_daemon_tls_uncertainty_accepted=True,
            )
    with pytest.raises(PermissionError):
        SessionAuthorisation(
            authorisation_id="auth-st-missing-key",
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
            session_id="sess-st-missing-key",
            fictional=False,
            permitted_operation="amiga_screen_text",
            permitted_arguments={
                k: v for k, v in ADMITTED_SCREEN_TEXT_ARGUMENTS.items() if k != "find"
            },
            operation_class="readonly_discovery",
            operator_supervision_confirmed=False,
            residual_host_egress_acknowledged=True,
            volatile_session_refresh_digest=auth.volatile_session_refresh_digest,
            o5_daemon_tls_uncertainty_accepted=True,
        )


def test_screen_text_issuance_attestation_and_revalidation(tmp_path: Path) -> None:
    auth, _binding, identity, evidence = _screen_text_bundle(tmp_path)
    issued, proposal, _att, xdg = _issue_screen_text(
        tmp_path, auth, identity, evidence
    )
    assert issued.simulated_issuance is False
    assert proposal.operation_class == "readonly_discovery"
    assert proposal.permitted_operation == "amiga_screen_text"
    assert dict(proposal.permitted_arguments) == ADMITTED_SCREEN_TEXT_ARGUMENTS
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


def test_screen_text_proposal_and_attestation_reject_altered_args(
    tmp_path: Path,
) -> None:
    auth, _binding, identity, evidence = _screen_text_bundle(tmp_path)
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
    bad = proposal.__class__(
        **{
            **{k: getattr(proposal, k) for k in proposal.__dataclass_fields__},
            "permitted_arguments": {
                **ADMITTED_SCREEN_TEXT_ARGUMENTS,
                "hidden": 0,  # bool-as-int
            },
        }
    )
    with pytest.raises(PermissionError, match="Boolean False|hidden|amiga_screen_text"):
        validate_complete_approved_contract(
            authorisation=auth,
            proposal=bad,
            runtime_interpreter=identity["executable"],
            dedicated_xdg_config_home=xdg,
        )

    persist_session_approval_proposal(authoritative_root=tmp_path, proposal=proposal)
    att = record_operator_approval_response(
        proposal=proposal,
        operator_response_text=f"I approve session contract {proposal.proposal_digest}",
    )
    att = dict(att)
    att["permitted_arguments"] = {**ADMITTED_SCREEN_TEXT_ARGUMENTS, "x": False}
    with pytest.raises(PermissionError, match="permitted_arguments|integer|Boolean"):
        validate_operator_approval_attestation(
            att,
            authorisation=auth,
            runtime_interpreter=identity["executable"],
            dedicated_xdg_config_home=xdg,
            authoritative_root=tmp_path,
        )
    att["permitted_arguments"] = {
        k: v for k, v in ADMITTED_SCREEN_TEXT_ARGUMENTS.items() if k != "window"
    }
    with pytest.raises(PermissionError, match="permitted_arguments|exact argument"):
        validate_operator_approval_attestation(
            att,
            authorisation=auth,
            runtime_interpreter=identity["executable"],
            dedicated_xdg_config_home=xdg,
            authoritative_root=tmp_path,
        )


def test_screen_text_cross_operation_substitution_refused(tmp_path: Path) -> None:
    auth, binding, identity, evidence = _screen_text_bundle(tmp_path)
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    persist_readonly_discovery_pre_evidence(
        authoritative_root=tmp_path, session_id=auth.session_id, record=evidence
    )
    # Attestation claiming list under a screen_text authorisation.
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
    att["permitted_operation"] = "amiga_list"
    att["permitted_arguments"] = {"path": "RAM:", "recursive": False}
    with pytest.raises(PermissionError, match="permitted_operation|amiga_screen_text"):
        validate_operator_approval_attestation(
            att,
            authorisation=auth,
            runtime_interpreter=identity["executable"],
            dedicated_xdg_config_home=xdg,
            authoritative_root=tmp_path,
        )

    # List contract cannot be constructed as screen_text args.
    with pytest.raises(PermissionError):
        SessionAuthorisation(
            authorisation_id="auth-st-cross-list",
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
            preflight_contract_digest=auth.preflight_contract_digest,
            registration_contract_digest=registration_contract_digest(binding),
            session_id="sess-st-cross-list",
            fictional=False,
            permitted_operation="amiga_list",
            permitted_arguments=dict(ADMITTED_SCREEN_TEXT_ARGUMENTS),
            operation_class="readonly_discovery",
            operator_supervision_confirmed=False,
            residual_host_egress_acknowledged=True,
            volatile_session_refresh_digest=auth.volatile_session_refresh_digest,
            o5_daemon_tls_uncertainty_accepted=True,
        )


def test_screen_text_reconciled_observed_baseline_association(tmp_path: Path) -> None:
    binding = PhysicalTargetBinding(
        framework_target_id="apollo-v4-sa-phys-st",
        amigent_roster_id="amiga-st-1",
        machine_selector="V4SA",
        network_endpoint="192.0.2.80:6801",
        tls_peer_identity=tls_fingerprint(PIN_MATERIAL),
        operator_hardware_identity="particular-instance:st-board",
        status="operator_confirmed",
    )
    ref = _plant_historical_reconciled_observed_baseline(tmp_path, binding=binding)
    from atestframework.adapt.amigent.physical_preflight import (
        ReadonlyDiscoveryPreEvidence,
        validate_readonly_discovery_pre_evidence_for_authorisation,
    )

    evidence = ReadonlyDiscoveryPreEvidence(
        retained_observed_baseline_run_id="44d9f78a-9d54-4207-80fe-9aabf564eee6",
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
        authorisation_id="auth-st-hist-reconciled",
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
        session_id="sess-st-hist-reconciled",
        fictional=False,
        permitted_operation="amiga_screen_text",
        permitted_arguments=dict(ADMITTED_SCREEN_TEXT_ARGUMENTS),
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


def test_screen_text_single_use_launch_consume(tmp_path: Path) -> None:
    binding = PhysicalTargetBinding(
        framework_target_id="fictional-st-launch",
        amigent_roster_id="amiga-st-launch",
        machine_selector="sim",
        network_endpoint="127.0.0.1:6801",
        tls_peer_identity=tls_fingerprint(PIN_MATERIAL),
        operator_hardware_identity="sim-hw-st-launch",
    )
    pre = fictional_complete_preflight(framework_target_id=binding.framework_target_id)
    identity = _identity(tmp_path)
    auth = mint_simulated_physical_path_authorisation(
        binding=binding,
        preflight=pre,
        runtime_identity=identity,
        authoritative_root=tmp_path,
        session_id="sess-st-launch-1",
        authorisation_id="auth-st-launch-1",
        tls_pin_material=PIN_MATERIAL,
        permitted_operation="amiga_screen_text",
        permitted_arguments=dict(ADMITTED_SCREEN_TEXT_ARGUMENTS),
        operation_class="readonly_discovery",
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
        except BaseException as e:  # noqa: BLE001
            errors.append(e)

    t1 = threading.Thread(target=consume)
    t2 = threading.Thread(target=consume)
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    assert provider_launch_consume_path(claim).is_file()
    assert sum(1 for e in errors if isinstance(e, PermissionError)) == 1
    with pytest.raises(PermissionError, match="already consumed|concurrent"):
        mark_provider_launch_consumed(
            claim_path=claim, authorisation=auth, run_id=run_id
        )
