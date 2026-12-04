"""Unit coverage for Stage 2 non-recursive amiga_list on RAM:."""

from __future__ import annotations

import pytest

from atestframework.adapt.amigent.admission import assess_operation_admission
from atestframework.adapt.amigent.adapter import RestrictedAmiGentDiscovery
from atestframework.adapt.amigent.binding import TargetBinding
from atestframework.adapt.amigent.list_admission import assess_amiga_list_arguments
from atestframework.adapt.amigent.list_map import ListMappingError, map_amiga_list
from atestframework.adapt.amigent.physical_authorisation import SessionAuthorisation
from atestframework.adapt.mcp.exchange import McpError
from atestframework.adapt.mcp.list_extract import ListExtractionError, extract_list_or_error
from atestframework.adapt.mcp.simulated import SimulatedMcpExchange, SimulatedScenario
from atestframework.disposition.store import DispositionStore


def test_list_argument_gate_refuses_alternatives() -> None:
    assert assess_amiga_list_arguments(
        {"path": "RAM:", "recursive": False}
    ).admitted
    assert not assess_amiga_list_arguments({"path": "SYS:", "recursive": False}).admitted
    assert not assess_amiga_list_arguments({"path": "RAM:", "recursive": True}).admitted
    assert not assess_amiga_list_arguments(
        {"path": "RAM:", "recursive": False, "extra": 1}
    ).admitted


def test_empty_listing_vs_ambiguous() -> None:
    empty = extract_list_or_error(
        {"content": [{"type": "text", "text": ""}], "isError": False}
    )
    assert empty.empty_directory is True
    mapped = map_amiga_list("", empty_directory=True)
    assert mapped.empty_directory is True
    assert mapped.entries == ()

    with pytest.raises(ListExtractionError):
        extract_list_or_error(
            {"content": [{"type": "text", "text": "   \n"}], "isError": False}
        )
    with pytest.raises(ListMappingError):
        map_amiga_list("not a listing line")


def test_normalise_unambiguous_entries() -> None:
    text = (
        "DIR          0 2026-11-02 10:00:00 T\n"
        "FILE      1234 2026-11-02 10:00:00 note.txt"
    )
    listing = map_amiga_list(text)
    assert listing.empty_directory is False
    assert len(listing.entries) == 2
    assert listing.entries[0].entry_type == "DIR"
    assert listing.entries[0].name == "T"
    assert listing.formatted_listing == text
    assert "no_t_assign_from_ram_t_presence" in listing.interpretation_limits


def test_filename_with_spaces_not_consumed_by_date() -> None:
    text = "FILE      1234 2026-11-02 10:00:00 my spaced file.txt"
    listing = map_amiga_list(text)
    assert len(listing.entries) == 1
    assert listing.entries[0].name == "my spaced file.txt"
    assert listing.entries[0].date == "2026-11-02 10:00:00"
    assert listing.formatted_listing == text
    assert listing.unparsed_lines == ()


def test_date_only_stamp_with_spaced_name() -> None:
    text = "DIR          0 2026-11-02 my folder"
    listing = map_amiga_list(text)
    assert listing.entries[0].name == "my folder"
    assert listing.entries[0].date == "2026-11-02"


def test_ambiguous_date_left_unparsed_with_sibling() -> None:
    good = "DIR          0 2026-11-02 10:00:00 T"
    bad = "FILE         1 not-a-real-stamp name"
    listing = map_amiga_list(f"{good}\n{bad}")
    assert len(listing.entries) == 1
    assert listing.entries[0].name == "T"
    assert listing.unparsed_lines == (bad,)
    assert listing.formatted_listing.startswith(good)


def test_malformed_mcp_list_response_refused() -> None:
    with pytest.raises(ListExtractionError):
        extract_list_or_error({"content": "not-a-list", "isError": False})
    with pytest.raises(ListExtractionError):
        extract_list_or_error(
            {
                "content": [{"type": "text", "text": ""}],
                "structuredContent": {"result": 123},
                "isError": False,
            }
        )
    errored = extract_list_or_error(
        {"content": [{"type": "text", "text": "FILE bad"}], "isError": True}
    )
    assert errored.is_error is True
    assert errored.error_text == "FILE bad"
    assert errored.empty_directory is False


def test_session_authorisation_binds_exact_list_args() -> None:
    auth = SessionAuthorisation(
        authorisation_id="auth-list-1",
        contact_mode="host_simulated_tls",
        framework_target_id="fictional-list-1",
        amigent_roster_id="amiga-" + "a" * 32,
        machine_selector="ListSim",
        network_endpoint="127.0.0.1:6801",
        tls_certificate_fingerprint="sha256:" + "ab" * 32,
        operator_hardware_identity="sim-hw",
        runtime_identity_digest="d" * 64,
        runtime_package_file="amigent",
        runtime_package_version="0",
        runtime_mcp_version="0",
        authoritative_root="/tmp/list-auth",
        preflight_contract_digest="p" * 64,
        registration_contract_digest="r" * 64,
        session_id="sess-list-1",
        fictional=True,
        permitted_operation="amiga_list",
        permitted_arguments={"path": "RAM:", "recursive": False},
        operation_class="readonly_discovery",
    )
    assert auth.permitted_arguments == {"path": "RAM:", "recursive": False}
    assert auth.is_autonomous_discovery() is True
    with pytest.raises(PermissionError):
        SessionAuthorisation(
            authorisation_id="auth-list-bad",
            contact_mode="host_simulated_tls",
            framework_target_id="fictional-list-1",
            amigent_roster_id="amiga-" + "a" * 32,
            machine_selector="ListSim",
            network_endpoint="127.0.0.1:6801",
            tls_certificate_fingerprint="sha256:" + "ab" * 32,
            operator_hardware_identity="sim-hw",
            runtime_identity_digest="d" * 64,
            runtime_package_file="amigent",
            runtime_package_version="0",
            runtime_mcp_version="0",
            authoritative_root="/tmp/list-auth",
            preflight_contract_digest="p" * 64,
            registration_contract_digest="r" * 64,
            session_id="sess-list-bad",
            fictional=True,
            permitted_operation="amiga_list",
            permitted_arguments={"path": "SYS:", "recursive": False},
            operation_class="readonly_discovery",
        )


def test_wrong_path_and_recursive_refused_before_transmit() -> None:
    assert not assess_operation_admission(
        "amiga_list",
        {"machine": "Box", "path": "SYS:", "recursive": False},
        require_machine="Box",
    ).admitted
    assert not assess_operation_admission(
        "amiga_list",
        {"machine": "Box", "path": "RAM:", "recursive": True},
        require_machine="Box",
    ).admitted
    # Strict Boolean: string/int recursive refused before transmission.
    assert not assess_operation_admission(
        "amiga_list",
        {"machine": "Box", "path": "RAM:", "recursive": "False"},
        require_machine="Box",
    ).admitted
    assert not assess_operation_admission(
        "amiga_list",
        {"machine": "Box", "path": "RAM:", "recursive": 0},
        require_machine="Box",
    ).admitted
    assert not assess_operation_admission(
        "amiga_list",
        {"machine": "Other", "path": "RAM:", "recursive": False},
        require_machine="Box",
    ).admitted
    ok = assess_operation_admission(
        "amiga_list",
        {"machine": "Box", "path": "RAM:", "recursive": False},
        require_machine="Box",
    )
    assert ok.admitted
    assert ok.normalised_arguments == {
        "path": "RAM:",
        "recursive": False,
        "machine": "Box",
    }


def test_session_refuses_cross_operation(tmp_path) -> None:
    """List session must not run baseline; baseline session must not run list."""
    from atestframework.adapt.amigent.physical_admission import PhysicalAdmissionSession
    from atestframework.adapt.amigent.physical_binding import PhysicalTargetBinding
    from atestframework.adapt.amigent.physical_limits import (
        ProviderLifetimeGuard,
        SessionDeadline,
    )
    from atestframework.adapt.amigent.physical_network import NetworkAdmissionContract

    binding = PhysicalTargetBinding(
        framework_target_id="fictional-cross-1",
        amigent_roster_id="amiga-" + "b" * 32,
        machine_selector="CrossSim",
        network_endpoint="127.0.0.1:6801",
        tls_peer_identity="sha256:" + "cd" * 32,
        operator_hardware_identity="sim-hw",
        status="host_verified",
    )
    list_auth = SessionAuthorisation(
        authorisation_id="auth-cross-list",
        contact_mode="host_simulated_tls",
        framework_target_id=binding.framework_target_id,
        amigent_roster_id=binding.amigent_roster_id,
        machine_selector=binding.machine_selector,
        network_endpoint=binding.network_endpoint,
        tls_certificate_fingerprint=binding.tls_peer_identity,
        operator_hardware_identity=binding.operator_hardware_identity,
        runtime_identity_digest="d" * 64,
        runtime_package_file="amigent",
        runtime_package_version="0",
        runtime_mcp_version="0",
        authoritative_root=str(tmp_path.resolve()),
        preflight_contract_digest="p" * 64,
        registration_contract_digest="r" * 64,
        session_id="sess-cross-list",
        fictional=True,
        permitted_operation="amiga_list",
        permitted_arguments={"path": "RAM:", "recursive": False},
        operation_class="readonly_discovery",
    )
    base_auth = SessionAuthorisation(
        authorisation_id="auth-cross-base",
        contact_mode="host_simulated_tls",
        framework_target_id=binding.framework_target_id,
        amigent_roster_id=binding.amigent_roster_id,
        machine_selector=binding.machine_selector,
        network_endpoint=binding.network_endpoint,
        tls_certificate_fingerprint=binding.tls_peer_identity,
        operator_hardware_identity=binding.operator_hardware_identity,
        runtime_identity_digest="d" * 64,
        runtime_package_file="amigent",
        runtime_package_version="0",
        runtime_mcp_version="0",
        authoritative_root=str(tmp_path.resolve()),
        preflight_contract_digest="p" * 64,
        registration_contract_digest="r" * 64,
        session_id="sess-cross-base",
        fictional=True,
        permitted_operation="amiga_baseline",
        permitted_arguments={},
        operation_class="bootstrap_discovery",
    )

    class _Ex:
        def close(self) -> None:
            return None

    class _Ad:
        def __init__(self) -> None:
            self.binding = TargetBinding(
                framework_target_id=binding.framework_target_id,
                machine_selector=binding.machine_selector,
                expected_roster_id=binding.amigent_roster_id,
            )

        def discover_baseline(self):
            raise AssertionError("must not call baseline")

        def discover_ram_list(self):
            raise AssertionError("must not call list")

        def last_result(self):
            return None

        def durable_evidence_paths(self):
            return ()

        def automatic_recovery_action_counts(self):
            return {}

    def _session(auth):
        ev = tmp_path / auth.session_id / "ev"
        ev.mkdir(parents=True, exist_ok=True)
        return PhysicalAdmissionSession(
            authorisation=auth,
            binding=binding,
            store=DispositionStore(tmp_path / auth.session_id),
            evidence_dir=ev,
            network=NetworkAdmissionContract(
                contact_mode="host_simulated_tls",
                authorised_endpoint=auth.network_endpoint,
                tls_certificate_fingerprint=auth.tls_certificate_fingerprint,
            ),
            deadline=SessionDeadline(wall_seconds=30.0),
            run_id="run-cross",
            pin_selection={},
            runtime_identity={},
            _exchange=_Ex(),
            _adapter=_Ad(),
            _lifetime=ProviderLifetimeGuard(wall_seconds=30.0, force_terminate=lambda: None),
        )

    list_sess = _session(list_auth)
    list_sess._lifetime.start()
    with pytest.raises(PermissionError, match="amiga_baseline"):
        list_sess.discover_baseline_once()
    base_sess = _session(base_auth)
    base_sess._lifetime.start()
    with pytest.raises(PermissionError, match="amiga_list"):
        base_sess.discover_ram_list_once()


def test_adapter_discover_ram_list_empty_and_populated(tmp_path) -> None:
    binding = TargetBinding(
        framework_target_id="fictional-list-1",
        machine_selector="Box",
        expected_roster_id="id-box",
    )
    empty_ex = SimulatedMcpExchange(
        SimulatedScenario(require_machine_selector="Box", list_payload="")
    )
    adapter = RestrictedAmiGentDiscovery(
        exchange=empty_ex,
        store=DispositionStore(tmp_path / "a"),
        binding=binding,
    )
    listing = adapter.discover_ram_list()
    assert listing.empty_directory is True
    assert adapter.last_result() is not None
    from atestframework.results.types import InfrastructureOutcome

    assert adapter.last_result().infrastructure is InfrastructureOutcome.COMPLETED

    populated = SimulatedMcpExchange(
        SimulatedScenario(
            require_machine_selector="Box",
            list_payload="DIR          0 2026-11-02 10:00:00 T",
        )
    )
    adapter2 = RestrictedAmiGentDiscovery(
        exchange=populated,
        store=DispositionStore(tmp_path / "b"),
        binding=binding,
    )
    listing2 = adapter2.discover_ram_list()
    assert listing2.empty_directory is False
    assert listing2.entries[0].name == "T"
