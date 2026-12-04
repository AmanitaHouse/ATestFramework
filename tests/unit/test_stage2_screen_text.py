"""Unit coverage for Stage 2 defaults-only amiga_screen_text."""

from __future__ import annotations

import json
import traceback

import pytest

from atestframework.adapt.amigent.admission import assess_operation_admission
from atestframework.adapt.amigent.adapter import (
    RestrictedAdapterError,
    RestrictedAmiGentDiscovery,
)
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
from atestframework.adapt.amigent.screen_text_privacy import (
    SCREEN_TEXT_SENSITIVE_CANARY,
    contains_screen_text_canary,
    public_failure_category_from_classification,
    public_failure_message,
    publish_screen_text_fixture_outcome,
    scrub_public_structure,
)
from atestframework.adapt.mcp.exchange import McpError, McpErrorKind
from atestframework.adapt.mcp.failure_contract import MARKER_UNSUPPORTED
from atestframework.adapt.mcp.screen_text_extract import (
    ScreenTextExtractionError,
    extract_screen_text_or_error,
)
from atestframework.adapt.mcp.simulated import SimulatedMcpExchange, SimulatedScenario
from atestframework.disposition.store import DispositionStore
from atestframework.results.types import InfrastructureOutcome


def _rendered_traceback(raised) -> str:
    return "".join(
        traceback.format_exception(raised.type, raised.value, raised.tb)
    )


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

    needs_daemon = map_amiga_screen_text(
        "reading the screen's text needs amigentd 1.3.0 or later"
    )
    assert needs_daemon.collection_kind == "unsupported_unavailable"

    with pytest.raises(ScreenTextMappingError):
        map_amiga_screen_text("   \n")


def test_status_marker_phrases_inside_window_text_remain_content() -> None:
    """R78: empty/unsupported templates inside captured rows are not status."""
    for phrase in (
        "no text recorded on the front screen: it may show graphics",
        "amigentd records no text on this Amiga (started with NOTEXT).",
        "reading the screen's text needs amigentd 1.3.0 or later",
    ):
        body = (
            "window 'Shell' 1 (10,10 200x100) active\n"
            f"  (20,30) note about {phrase}"
        )
        mapped = map_amiga_screen_text(body)
        assert mapped.collection_kind == "successful_non_empty"
        assert mapped.empty_text is False
        assert mapped.window_header_count == 1
        assert mapped.row_line_count == 1
        assert phrase in mapped.raw_text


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
    with pytest.raises(RestrictedAdapterError) as raised:
        adapter.discover_screen_text()
    assert "screen_text_unsupported_or_unavailable" in str(raised.value)
    assert "NOTEXT" not in str(raised.value)
    result = adapter.last_result()
    assert result is not None
    assert not contains_screen_text_canary(result.messages)
    assert all("NOTEXT" not in m for m in result.messages)


def test_screen_text_canary_stays_out_of_public_surfaces(tmp_path) -> None:
    """R77/R80: canaries must not escape public summaries or rendered tracebacks."""
    canary = SCREEN_TEXT_SENSITIVE_CANARY
    short_secret = "pwdX9"
    binding = TargetBinding(
        framework_target_id="fictional-st-canary",
        machine_selector="Box",
        expected_roster_id="id-box",
    )

    # Successful populated capture retains canary locally only.
    ok_ex = SimulatedMcpExchange(
        SimulatedScenario(
            require_machine_selector="Box",
            screen_text_payload=(
                f"window 'Shell' 1 (0,0 10x10) active\n  (1,1) {canary}"
            ),
        )
    )
    ok_adapter = RestrictedAmiGentDiscovery(
        exchange=ok_ex,
        store=DispositionStore(tmp_path / "canary-ok"),
        binding=binding,
    )
    capture = ok_adapter.discover_screen_text()
    assert canary in capture.raw_text
    assert not contains_screen_text_canary(capture.public_summary())
    assert not contains_screen_text_canary(ok_adapter.last_result().to_dict())

    # Provider tool-error path with canary in error text.
    def _tool_error(_args):
        return {
            "content": [{"type": "text", "text": f"tool blew up {canary}"}],
            "isError": True,
        }

    err_ex = SimulatedMcpExchange(
        SimulatedScenario(
            require_machine_selector="Box",
            call_handlers={"amiga_screen_text": _tool_error},
        )
    )
    err_adapter = RestrictedAmiGentDiscovery(
        exchange=err_ex,
        store=DispositionStore(tmp_path / "canary-err"),
        binding=binding,
    )
    with pytest.raises(RestrictedAdapterError) as tool_raised:
        err_adapter.discover_screen_text()
    rendered = _rendered_traceback(tool_raised)
    assert canary not in str(tool_raised.value)
    assert canary not in rendered
    assert "screen_text_" in str(tool_raised.value)
    assert not contains_screen_text_canary(err_adapter.last_result().to_dict())

    # Malformed envelope carrying canary.
    def _malformed(_args):
        return {"content": "not-a-list", "isError": False, "hint": canary}

    mal_ex = SimulatedMcpExchange(
        SimulatedScenario(
            require_machine_selector="Box",
            call_handlers={"amiga_screen_text": _malformed},
        )
    )
    mal_adapter = RestrictedAmiGentDiscovery(
        exchange=mal_ex,
        store=DispositionStore(tmp_path / "canary-mal"),
        binding=binding,
    )
    with pytest.raises(RestrictedAdapterError) as mal_raised:
        mal_adapter.discover_screen_text()
    rendered = _rendered_traceback(mal_raised)
    assert canary not in str(mal_raised.value)
    assert canary not in rendered
    assert "screen_text_malformed_or_ambiguous" in str(mal_raised.value)
    assert not contains_screen_text_canary(mal_adapter.last_result().to_dict())

    # Communications-loss exception path (post-call raise) with canary.
    def _raise_comms(_args):
        raise McpError(
            f"stream reset while waiting {canary}",
            error_kind=McpErrorKind.INTERRUPTED,
            interrupted=True,
        )

    com_ex = SimulatedMcpExchange(
        SimulatedScenario(
            require_machine_selector="Box",
            call_handlers={"amiga_screen_text": _raise_comms},
        )
    )
    com_adapter = RestrictedAmiGentDiscovery(
        exchange=com_ex,
        store=DispositionStore(tmp_path / "canary-com"),
        binding=binding,
    )
    with pytest.raises(RestrictedAdapterError) as com_raised:
        com_adapter.discover_screen_text()
    rendered = _rendered_traceback(com_raised)
    assert canary not in str(com_raised.value)
    assert canary not in rendered
    assert "screen_text_interrupted" in str(com_raised.value)
    result = com_adapter.last_result()
    assert result is not None
    assert not contains_screen_text_canary(result.messages)
    # Local durable evidence may retain the diagnostic; public scrub must not.
    scrubbed = scrub_public_structure(result.to_dict())
    assert not contains_screen_text_canary(scrubbed)
    assert canary not in json.dumps(scrubbed)

    # Public fixture publication is allowlist-based (short secrets / nested noise).
    published = publish_screen_text_fixture_outcome(
        {
            "label": "nested",
            "error": f"outer {short_secret}",
            "close_error": f"close blew up {canary}",
            "further_request_refused": f"PermissionError: {short_secret}",
            "secret_nested": {"pwd": short_secret, "canary": canary},
            "disposition": {"exclusion_retained": True, "secret": short_secret},
            "public_failure_category": "screen_text_communications_loss",
            "failure_observed": True,
            "failure_exception_type": "RestrictedAdapterError",
        }
    )
    blob = json.dumps(published, sort_keys=True)
    assert short_secret not in blob
    assert canary not in blob
    assert "error" not in published
    assert "close_error" not in published
    assert published["further_request_refused"] is True
    assert published["public_failure_category"] == "screen_text_communications_loss"
    assert "secret" not in published.get("disposition", {})


def test_screen_text_public_category_follows_classification(tmp_path) -> None:
    """R80: MCP failures are categorised from underlying classification."""
    binding = TargetBinding(
        framework_target_id="fictional-st-cat",
        machine_selector="Box",
        expected_roster_id="id-box",
    )

    def _unsupported(_args):
        return {
            "content": [
                {
                    "type": "text",
                    "text": f"{MARKER_UNSUPPORTED} AMIGENT_TESTING: refused",
                }
            ],
            "isError": True,
        }

    adapter = RestrictedAmiGentDiscovery(
        exchange=SimulatedMcpExchange(
            SimulatedScenario(
                require_machine_selector="Box",
                call_handlers={"amiga_screen_text": _unsupported},
            )
        ),
        store=DispositionStore(tmp_path / "cat-unsup"),
        binding=binding,
    )
    with pytest.raises(RestrictedAdapterError) as raised:
        adapter.discover_screen_text()
    assert raised.value.classification is not None
    assert (
        public_failure_category_from_classification(raised.value.classification)
        == "screen_text_provider_tool_error"
    )
    assert "screen_text_provider_tool_error" in str(raised.value)
    assert "screen_text_communications_loss" not in str(raised.value)


def test_adapter_status_phrases_in_window_text_succeed(tmp_path) -> None:
    binding = TargetBinding(
        framework_target_id="fictional-st-phrase",
        machine_selector="Box",
        expected_roster_id="id-box",
    )
    body = (
        "window 'Shell' 1 (0,0 100x50) active\n"
        "  (1,2) amigentd records no text on this Amiga (started with NOTEXT).\n"
        "  (1,3) no text recorded on the front screen: graphics only"
    )
    ex = SimulatedMcpExchange(
        SimulatedScenario(require_machine_selector="Box", screen_text_payload=body)
    )
    adapter = RestrictedAmiGentDiscovery(
        exchange=ex,
        store=DispositionStore(tmp_path / "phrase"),
        binding=binding,
    )
    capture = adapter.discover_screen_text()
    assert capture.collection_kind == "successful_non_empty"
    assert capture.empty_text is False
    assert adapter.last_result().infrastructure is InfrastructureOutcome.COMPLETED


def test_adapter_malformed_and_post_transmit_comms_loss(tmp_path) -> None:
    """R79: isolated failure after TEXT-equivalent transmission, not only refuse."""
    binding = TargetBinding(
        framework_target_id="fictional-st-fail",
        machine_selector="Box",
        expected_roster_id="id-box",
    )

    def _malformed(_args):
        return {"content": [{"type": "text"}], "isError": False}

    mal = RestrictedAmiGentDiscovery(
        exchange=SimulatedMcpExchange(
            SimulatedScenario(
                require_machine_selector="Box",
                call_handlers={"amiga_screen_text": _malformed},
            )
        ),
        store=DispositionStore(tmp_path / "fail-mal"),
        binding=binding,
    )
    with pytest.raises(RestrictedAdapterError) as mal_raised:
        mal.discover_screen_text()
    assert "screen_text_malformed_or_ambiguous" in str(mal_raised.value)

    def _drop(_args):
        raise McpError(
            "peer closed after tools/call amiga_screen_text",
            error_kind=McpErrorKind.INTERRUPTED,
            interrupted=True,
        )

    drop = RestrictedAmiGentDiscovery(
        exchange=SimulatedMcpExchange(
            SimulatedScenario(
                require_machine_selector="Box",
                call_handlers={"amiga_screen_text": _drop},
            )
        ),
        store=DispositionStore(tmp_path / "fail-drop"),
        binding=binding,
    )
    with pytest.raises(RestrictedAdapterError) as drop_raised:
        drop.discover_screen_text()
    msg = str(drop_raised.value)
    assert "screen_text_interrupted" in msg
    assert public_failure_message("screen_text_interrupted") in msg
    assert drop_raised.value.classification is not None
    assert (
        public_failure_category_from_classification(drop_raised.value.classification)
        == "screen_text_interrupted"
    )
