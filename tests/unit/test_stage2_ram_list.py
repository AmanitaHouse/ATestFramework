"""Unit coverage for Stage 2 non-recursive amiga_list on RAM:."""

from __future__ import annotations

import pytest

from atestframework.adapt.amigent.admission import assess_operation_admission
from atestframework.adapt.amigent.adapter import RestrictedAmiGentDiscovery
from atestframework.adapt.amigent.binding import TargetBinding
from atestframework.adapt.amigent.list_admission import assess_amiga_list_arguments
from atestframework.adapt.amigent.list_map import ListMappingError, map_amiga_list
from atestframework.adapt.amigent.physical_authorisation import SessionAuthorisation
from atestframework.adapt.mcp.exchange import McpErro
from atestframework.adapt.mcp.list_extract import ListExtractionError, extract_list_or_erro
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
