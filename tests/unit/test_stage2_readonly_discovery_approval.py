"""R71–R73: autonomous readonly_discovery approval lifecycle (no physical contact)."""

from __future__ import annotations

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
)
from atestframework.adapt.amigent.physical_preflight import (
    ReadonlyDiscoveryPreEvidence,
    SessionVolatileRefresh,
    build_operator_preflight_from_console_package,
    persist_readonly_discovery_pre_evidence,
    persist_session_volatile_refresh,
)

PIN_MATERIAL = b"-----BEGIN CERTIFICATE-----\nREADONLY\n-----END CERTIFICATE-----\n"
# Retained first physical Observed baseline (local STATE); timestamps are actual.
RETAINED_RUN = "44d9f78a-9d54-4207-80fe-9aabf564eee6"
RETAINED_AT = "2026-12-04T06:00:00Z"
RETAINED_REF = (
    f"local-evidence/runs/{RETAINED_RUN}/baseline_result.json"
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
        "src_content_digest": "digest-readonly-1",
        "has_amiga_baseline": True,
    }


def _readonly_pre_evidence() -> ReadonlyDiscoveryPreEvidence:
    return ReadonlyDiscoveryPreEvidence(
        retained_observed_baseline_run_id=RETAINED_RUN,
        retained_baseline_observed_at_utc=RETAINED_AT,
        retained_baseline_provenance_tier="observed",
        retained_baseline_evidence_ref=RETAINED_REF,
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


def _readonly_bundle(tmp_path: Path):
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
    evidence = _readonly_pre_evidence()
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


def test_readonly_args_immutable_and_strict(tmp_path: Path) -> None:
    auth, *_rest = _readonly_bundle(tmp_path)
    assert isinstance(auth.permitted_arguments, MappingProxyType)
    with pytest.raises(TypeError):
        auth.permitted_arguments["recursive"] = True  # type: ignore[index]
    for bad in (0, 0.0, None, "False", False):  # False alone is ok only with exact dict
        if bad is False:
            continue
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
    with pytest.raises(PermissionError, match="exact argument keys"):
        SessionAuthorisation(
            authorisation_id="auth-extra",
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
            session_id="sess-extra",
            fictional=False,
            permitted_operation="amiga_list",
            permitted_arguments={
                "path": "RAM:",
                "recursive": False,
                "extra": 1,
            },
            operation_class="readonly_discovery",
            operator_supervision_confirmed=False,
            residual_host_egress_acknowledged=True,
            volatile_session_refresh_digest=auth.volatile_session_refresh_digest,
            o5_daemon_tls_uncertainty_accepted=True,
        )
    with pytest.raises(PermissionError, match="exact argument keys"):
        SessionAuthorisation(
            authorisation_id="auth-missing",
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
            session_id="sess-missing",
            fictional=False,
            permitted_operation="amiga_list",
            permitted_arguments={"path": "RAM:"},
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
    assert proposal.operation_class == "readonly_discovery"
    assert proposal.operator_supervision_confirmed is False
    assert proposal.permitted_arguments == {"path": "RAM:", "recursive": False}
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
    auth, _pre, _binding, identity, _evidence = _readonly_bundle(tmp_path)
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
    with pytest.raises(PermissionError, match="ReadonlyDiscoveryPreEvidence"):
        issue_real_session_approval(
            authoritative_root=tmp_path,
            authorisation=auth,
            runtime_interpreter=identity["executable"],
            dedicated_xdg_config_home=xdg,
            operator_approval_attestation=att,
        )


def test_readonly_issuance_refuses_altered_arguments(tmp_path: Path) -> None:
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
    att["permitted_arguments"] = {"path": "SYS:", "recursive": False}
    # Attestation alteration alone is not enough if proposal still matches;
    # mutate persisted proposal arguments and digest check must fail.
    path = proposal_path(tmp_path, proposal.proposal_id)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["permitted_arguments"] = {"path": "SYS:", "recursive": False}
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(PermissionError, match="proposal_digest mismatch"):
        issue_real_session_approval(
            authoritative_root=tmp_path,
            authorisation=auth,
            runtime_interpreter=identity["executable"],
            dedicated_xdg_config_home=xdg,
            operator_approval_attestation=att,
        )


def test_historical_baseline_proposal_without_permitted_arguments(
    tmp_path: Path,
) -> None:
    """Pre-list proposals omit permitted_arguments; digests stay valid."""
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
    # Simulate a historical on-disk proposal that never stored permitted_arguments.
    path = proposal_path(tmp_path, proposal.proposal_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    stored = proposal.to_dict()
    digest_body = {
        k: v for k, v in stored.items() if k not in {"proposal_digest", "permitted_arguments"}
    }
    import hashlib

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
