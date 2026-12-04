"""Unit coverage for Stage 2 defaults-only amiga_screen_text."""

from __future__ import annotations

import pytest

from atestframework.adapt.amigent.admission import assess_operation_admission
from atestframework.adapt.amigent.adapter import RestrictedAmiGentDiscovery
from atestframework.adapt.amigent.binding import TargetBinding
from atestframework.adapt.amigent.physical_authorisation import SessionAuthorisation
from atestframework.adapt.amigent.screen_text_admission import (
    ADMITTED_SCREEN_TEXT_ARGUMENTS,
    assess_amiga_screen_text_arguments,
    assert_exact_screen_text_contract_arguments,
)
from atestframework.adapt.amigent.screen_text_map import (
    ScreenTextMappingError,
    map_amiga_screen_text,
)
from atestframework.adapt.mcp.screen_text_extract import (
    ScreenTextExtractionError,
    extract_screen_text_or_error,
)
from atestframework.adapt.mcp.simulated import SimulatedMcpExchange, SimulatedScenario
from atestframework.disposition.store import DispositionStore
from atestframework.results.types import InfrastructureOutcome


def test_screen_text_argument_gate_defaults_only() -> None:
    ok = assess_amiga_screen_text_arguments(dict(ADMITTED_SCREEN_TEXT_ARGUMENTS))
    assert ok.admitted
    assert ok.normalised_arguments == dict(ADMITTED_SCREEN_TEXT_ARGUMENTS)

    # Omitted keys → defaults.
    omitted = assess_amiga_screen_text_arguments({})
    assert omitted.admitted
    assert omitted.normalised_arguments == dict(ADMITTED_SCREEN_TEXT_ARGUMENTS)

    assert not assess_amiga_screen_text_arguments({"find": "Shell"}).admitted
    assert not assess_amiga_screen_text_arguments({"window": "Workbench"}).admitted
    assert not assess_amiga_screen_text_arguments({"hidden": True}).admitted
    assert not assess_amiga_screen_text_arguments({"x": 1}).admitted
    assert not assess_amiga_screen_text_arguments({"extra": 1}).admitted


def test_screen_text_strict_types() -> None:
    assert not assess_amiga_screen_text_arguments({"hidden": 0}).admitted
    assert not assess_amiga_screen_text_arguments({"hidden": "False"}).admitted
    assert not assess_amiga_screen_text_arguments({"x": False}).admitted  # bool ≠ int
    assert not assess_amiga_screen_text_arguments({"y": 0.0}).admitted
    assert not assess_amiga_screen_text_arguments({"width": "0"}).admitted
    assert not assess_amiga_screen_text_arguments({"find": None}).admitted


def test_screen_text_machine_binding() -> None:
    ok = assess_operation_admission(
        "amiga_screen_text",
        {**ADMITTED_SCREEN_TEXT_ARGUMENTS, "machine": "Box"},
        require_machine="Box",
    )
    assert ok.admitted
    assert ok.normalised_arguments["machine"] == "Box"
    assert not assess_operation_admission(
        "amiga_screen_text",
        {**ADMITTED_SCREEN_TEXT_ARGUMENTS, "machine": "Other"},
        require_machine="Box",
    ).admitted


def test_exact_contract_arguments() -> None:
    assert_exact_screen_text_contract_arguments(ADMITTED_SCREEN_TEXT_ARGUMENTS)
    with pytest.raises(PermissionError):
        assert_exact_screen_text_contract_arguments({"find": ""})  # missing keys
    with pytest.raises(PermissionError):
        assert_exact_screen_text_contract_arguments(
            {**ADMITTED_SCREEN_TEXT_ARGUMENTS, "hidden": 0}
        )


def test_map_empty_nonempty_unsupported() -> None:
    empty = map_amiga_screen_text(
        "no text recorded on the front screen: it may show graphics"
    )
    assert empty.collection_kind == "successful_empty"
    assert empty.empty_text is True
    assert empty.public_summary()["raw_text_redacted"] is True
    assert "raw_text" not in empty.public_summary()

    populated = map_amiga_screen_text(
        "window 'Shell' 1 (10,10 200x100) active\n  (20,30) AmiDOS Ready"
    )
    assert populated.collection_kind == "successful_non_empty"
    assert populated.window_header_count == 1
    assert populated.row_line_count == 1
    assert "AmiDOS" in populated.raw_text
    assert "AmiDOS" not in str(populated.public_summary())

    unsupported = map_amiga_screen_text(
        "amigentd records no text on this Amiga (started with NOTEXT). Use amiga_screenshot."
    )
    assert unsupported.collection_kind == "unsupported_unavailable"

    with pytest.raises(ScreenTextMappingError):
        map_amiga_screen_text("   \n")


def test_extract_malformed_refused() -> None:
    with pytest.raises(ScreenTextExtractionError):
        extract_screen_text_or_error({"content": "not-a-list", "isError": False})
    empty = extract_screen_text_or_error(
        {"content": [{"type": "text", "text": ""}], "isError": False}
    )
    assert empty.empty_text is True


def test_session_authorisation_binds_exact_screen_text_args() -> None:
    auth = SessionAuthorisation(
        authorisation_id="auth-st-1",
        contact_mode="host_simulated_tls",
        framework_target_id="fictional-st-1",
        amigent_roster_id="amiga-" + "a" * 32,
        machine_selector="ScreenSim",
        network_endpoint="127.0.0.1:6801",
        tls_certificate_fingerprint="sha256:" + "ab" * 32,
        operator_hardware_identity="sim-hw",
        runtime_identity_digest="d" * 64,
        runtime_package_file="amigent",
        runtime_package_version="0",
        runtime_mcp_version="0",
        authoritative_root="/tmp/st-auth",
        preflight_contract_digest="p" * 64,
        registration_contract_digest="r" * 64,
        session_id="sess-st-1",
        fictional=True,
        permitted_operation="amiga_screen_text",
        permitted_arguments=dict(ADMITTED_SCREEN_TEXT_ARGUMENTS),
        operation_class="readonly_discovery",
    )
    assert dict(auth.permitted_arguments) == ADMITTED_SCREEN_TEXT_ARGUMENTS
    with pytest.raises(PermissionError):
        SessionAuthorisation(
            authorisation_id="auth-st-bad",
            contact_mode="host_simulated_tls",
            framework_target_id="fictional-st-1",
            amigent_roster_id="amiga-" + "a" * 32,
            machine_selector="ScreenSim",
            network_endpoint="127.0.0.1:6801",
            tls_certificate_fingerprint="sha256:" + "ab" * 32,
            operator_hardware_identity="sim-hw",
            runtime_identity_digest="d" * 64,
            runtime_package_file="amigent",
            runtime_package_version="0",
            runtime_mcp_version="0",
            authoritative_root="/tmp/st-auth",
            preflight_contract_digest="p" * 64,
            registration_contract_digest="r" * 64,
            session_id="sess-st-bad",
            fictional=True,
            permitted_operation="amiga_screen_text",
            permitted_arguments={**ADMITTED_SCREEN_TEXT_ARGUMENTS, "find": "x"},
            operation_class="readonly_discovery",
        )


def test_cross_operation_refusals(tmp_path) -> None:
    from atestframework.adapt.amigent.physical_admission import PhysicalAdmissionSession
    from atestframework.adapt.amigent.physical_binding import PhysicalTargetBinding
    from atestframework.adapt.amigent.physical_limits import (
        ProviderLifetimeGuard,
        SessionDeadline,
    )
    from atestframework.adapt.amigent.physical_network import NetworkAdmissionContract

    binding = PhysicalTargetBinding(
        framework_target_id="fictional-cross-st",
        amigent_roster_id="amiga-" + "b" * 32,
        machine_selector="CrossSim",
        network_endpoint="127.0.0.1:6801",
        tls_peer_identity="sha256:" + "cd" * 32,
        operator_hardware_identity="sim-hw",
        status="host_verified",
    )
    st_auth = SessionAuthorisation(
        authorisation_id="auth-cross-st",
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
        session_id="sess-cross-st",
        fictional=True,
        permitted_operation="amiga_screen_text",
        permitted_arguments=dict(ADMITTED_SCREEN_TEXT_ARGUMENTS),
        operation_class="readonly_discovery",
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

        def discover_screen_text(self):
            raise AssertionError("must not call screen_text")

        def last_result(self):
            return None

        def durable_evidence_paths(self):
            return ()

        def automatic_recovery_action_counts(self):
            return {}

    ev = tmp_path / "ev"
    ev.mkdir()
    sess = PhysicalAdmissionSession(
        authorisation=st_auth,
        binding=binding,
        store=DispositionStore(tmp_path / "store"),
        evidence_dir=ev,
        network=NetworkAdmissionContract(
            contact_mode="host_simulated_tls",
            authorised_endpoint=st_auth.network_endpoint,
            tls_certificate_fingerprint=st_auth.tls_certificate_fingerprint,
        ),
        deadline=SessionDeadline(wall_seconds=30.0),
        run_id="run-cross-st",
        pin_selection={},
        runtime_identity={},
        _exchange=_Ex(),
        _adapter=_Ad(),
        _lifetime=ProviderLifetimeGuard(wall_seconds=30.0, force_terminate=lambda: None),
    )
    sess._lifetime.start()
    with pytest.raises(PermissionError, match="amiga_baseline"):
        sess.discover_baseline_once()
    with pytest.raises(PermissionError, match="amiga_list"):
        sess.discover_ram_list_once()


def test_adapter_discover_screen_text_empty_and_populated(tmp_path) -> None:
    binding = TargetBinding(
        framework_target_id="fictional-st-1",
        machine_selector="Box",
        expected_roster_id="id-box",
    )
    empty_ex = SimulatedMcpExchange(
        SimulatedScenario(
            require_machine_selector="Box",
            screen_text_payload="no text recorded on the front screen: graphics only",
        )
    )
    adapter = RestrictedAmiGentDiscovery(
        exchange=empty_ex,
        store=DispositionStore(tmp_path / "a"),
        binding=binding,
    )
    capture = adapter.discover_screen_text()
    assert capture.collection_kind == "successful_empty"
    assert adapter.last_result().infrastructure is InfrastructureOutcome.COMPLETED

    populated = SimulatedMcpExchange(
        SimulatedScenario(
            require_machine_selector="Box",
            screen_text_payload=(
                "window 'Shell' 1 (0,0 100x50) active\n  (1,2) SECRET_PROMPT"
            ),
        )
    )
    adapter2 = RestrictedAmiGentDiscovery(
        exchange=populated,
        store=DispositionStore(tmp_path / "b"),
        binding=binding,
    )
    capture2 = adapter2.discover_screen_text()
    assert capture2.collection_kind == "successful_non_empty"
    assert "SECRET_PROMPT" in capture2.raw_text
    assert "SECRET_PROMPT" not in str(capture2.public_summary())


def test_adapter_unsupported_screen_text_holds(tmp_path) -> None:
    from atestframework.adapt.amigent.adapter import RestrictedAdapterError

    binding = TargetBinding(
        framework_target_id="fictional-st-2",
        machine_selector="Box",
        expected_roster_id="id-box",
    )
    ex = SimulatedMcpExchange(
        SimulatedScenario(
            require_machine_selector="Box",
            screen_text_payload=(
                "amigentd records no text on this Amiga (started with NOTEXT)."
            ),
        )
    )
    adapter = RestrictedAmiGentDiscovery(
        exchange=ex,
        store=DispositionStore(tmp_path / "c"),
        binding=binding,
    )
    with pytest.raises(RestrictedAdapterError):
        adapter.discover_screen_text()
