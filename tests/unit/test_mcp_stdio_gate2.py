"""Gate 2 — restricted stdio transport against deterministic subprocess fixture."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from atestframework.adapt.amigent import (
    RestrictedAdapterError,
    RestrictedAmiGentDiscovery,
    RuntimeCompatibilityAssertions,
    TargetBinding,
    classify_provider_failure,
)
from atestframework.adapt.amigent.failures import FrameworkFailureKind
from atestframework.adapt.mcp.baseline_extract import BaselineExtractionError, extract_baseline_or_error
from atestframework.adapt.mcp.exchange import McpError, McpErrorKind
from atestframework.adapt.mcp.stdio import StdioMcpExchange, open_fixture_stdio_exchange
from atestframework.adapt.mcp.simulated import COMBINED_RESTRICTED_TESTING_TOOLS
from atestframework.capability.classification import CapabilityTier
from atestframework.disposition.store import DispositionStore
from atestframework.results.types import InfrastructureOutcome


def _assertions() -> RuntimeCompatibilityAssertions:
    return RuntimeCompatibilityAssertions(
        testing_comms_behaviour=True,
        restricted_profile=True,
        runtime_identity_note="deterministic fixture_server; not AmiGent",
        claim_tier=CapabilityTier.SIMULATED_VERIFICATION,
        evidence=("atestframework.adapt.mcp.fixture_server",),
    )


def _binding(roster: str = "id-box") -> TargetBinding:
    return TargetBinding(
        framework_target_id="stdio-fixture",
        machine_selector="Box",
        expected_roster_id=roster,
    )


@pytest.fixture
def store(tmp_path: Path) -> DispositionStore:
    return DispositionStore(tmp_path / "state")


def _open_exchange(
    *,
    mode: str = "success",
    delay: str = "0",
    stderr: str = "",
    max_message_bytes: int = 256_000,
) -> StdioMcpExchange:
    return open_fixture_stdio_exchange(
        mode=mode,
        delay=delay,
        stderr=stderr,
        max_message_bytes=max_message_bytes,
        startup_timeout=30.0,
    )


def test_stdio_initialize_and_tools_list() -> None:
    exchange = _open_exchange(mode="success", stderr="fixture-stderr-note")
    try:
        init = exchange.initialize()
        assert init.protocol_version == "2025-06-18"
        assert init.testing_mode is None
        assert init.read_only_mode is None
        tools = exchange.list_tools()
        assert {t.name for t in tools} == set(COMBINED_RESTRICTED_TESTING_TOOLS)
        # stderr drained without blocking the protocol stream
        deadline = time.time() + 2.0
        text = ""
        while time.time() < deadline:
            text = exchange.transport.stderr_text()
            if "fixture-stderr-note" in text:
                break
            time.sleep(0.05)
        assert "fixture-stderr-note" in text
    finally:
        exchange.close()


def test_stdio_success_and_sparse_via_adapter(store: DispositionStore) -> None:
    for mode, roster in (("success", "id-box"), ("sparse", "amiga-sparse000000000000000000000001")):
        exchange = _open_exchange(mode=mode)
        try:
            adapter = RestrictedAmiGentDiscovery(
                exchange=exchange,
                store=store,
                binding=_binding(roster),
                runtime_assertions=_assertions(),
            )
            baseline = adapter.discover_baseline()
            assert baseline.target.target_id == roster
            assert adapter.last_result() is not None
            assert adapter.last_result().infrastructure is InfrastructureOutcome.COMPLETED
        finally:
            exchange.close()


def test_stdio_connection_failure_and_held(store: DispositionStore) -> None:
    exchange = _open_exchange(mode="connection_failure")
    try:
        adapter = RestrictedAmiGentDiscovery(
            exchange=exchange,
            store=store,
            binding=_binding(),
            runtime_assertions=_assertions(),
        )
        with pytest.raises(RestrictedAdapterError) as exc:
            adapter.discover_baseline()
        assert exc.value.classification is not None
        assert exc.value.classification.kind is FrameworkFailureKind.NOT_ATTEMPTED
        with pytest.raises(RestrictedAdapterError):
            adapter.discover_baseline()
        assert adapter.ordinary_requests_after_hold >= 1
    finally:
        exchange.close()


def test_stdio_interrupt_nested_conflicting(store: DispositionStore) -> None:
    exchange = _open_exchange(mode="interrupt_nested")
    try:
        adapter = RestrictedAmiGentDiscovery(
            exchange=exchange,
            store=store,
            binding=_binding(),
            runtime_assertions=_assertions(),
        )
        with pytest.raises(RestrictedAdapterError) as exc:
            adapter.discover_baseline()
        assert exc.value.classification is not None
        assert (
            exc.value.classification.kind is FrameworkFailureKind.CONFLICTING_MARKERS
        )
    finally:
        exchange.close()


def test_stdio_contradictory_content_terminal_hold(store: DispositionStore) -> None:
    exchange = _open_exchange(mode="contradictory")
    try:
        adapter = RestrictedAmiGentDiscovery(
            exchange=exchange,
            store=store,
            binding=_binding(),
            runtime_assertions=_assertions(),
        )
        with pytest.raises(RestrictedAdapterError) as exc:
            adapter.discover_baseline()
        assert exc.value.classification is not None
        # Session rejects ambiguous envelopes as protocol corruption (terminal).
        assert exc.value.classification.refuse_further_ordinary_ops
        assert exchange.is_terminal()
        with pytest.raises(RestrictedAdapterError):
            adapter.discover_baseline()
    finally:
        exchange.close()


def test_stdio_wrong_id() -> None:
    exchange = _open_exchange(mode="wrong_id")
    try:
        exchange.initialize()
        with pytest.raises(McpError) as exc:
            exchange.list_tools()
        assert exc.value.error_kind is McpErrorKind.PROTOCOL_ERROR
    finally:
        exchange.close()


def test_stdio_invalid_json() -> None:
    exchange = _open_exchange(mode="invalid_json_once")
    try:
        exchange.initialize()
        with pytest.raises(McpError) as exc:
            exchange.list_tools()
        assert exc.value.error_kind is McpErrorKind.PROTOCOL_ERROR
    finally:
        exchange.close()


def test_stdio_oversized_message() -> None:
    exchange = _open_exchange(mode="oversized", max_message_bytes=8_000)
    try:
        exchange.initialize()
        exchange.list_tools()
        with pytest.raises(McpError) as exc:
            exchange.call_tool("amiga_baseline", {"machine": "Box"})
        assert exc.value.error_kind is McpErrorKind.INTERRUPTED
        # Timeout/oversized is interruption, not proof of non-execution.
        clf = classify_provider_failure(
            str(exc.value), interrupted=True, error_kind=McpErrorKind.INTERRUPTED
        )
        assert clf.kind is FrameworkFailureKind.INTERRUPTED
        assert clf.refuse_further_ordinary_ops
    finally:
        exchange.close()


def test_stdio_response_timeout(store: DispositionStore) -> None:
    del store
    exchange = _open_exchange(mode="success", delay="2.5")
    try:
        session = exchange._require()
        exchange.initialize()
        exchange.list_tools()
        # Shorten only after handshake so cold start cannot false-timeout.
        session.default_timeout = 0.3
        with pytest.raises(McpError) as exc:
            exchange.call_tool("amiga_baseline", {"machine": "Box"})
        assert exc.value.error_kind is McpErrorKind.INTERRUPTED
        assert "timeout" in str(exc.value).lower()
        # R44: terminal hold is automatic — no manual mark_held.
        assert exchange.is_terminal()
        with pytest.raises(McpError, match="terminal|held"):
            exchange.call_tool("amiga_baseline", {"machine": "Box"})
    finally:
        exchange.close()


def test_stdio_unexpected_process_exit() -> None:
    exchange = _open_exchange(mode="exit_on_call")
    try:
        exchange.initialize()
        exchange.list_tools()
        with pytest.raises(McpError) as exc:
            exchange.call_tool("amiga_baseline", {"machine": "Box"})
        assert exc.value.error_kind is McpErrorKind.INTERRUPTED
        # Process exit is not recovery — wait briefly for the OS to reap.
        deadline = time.time() + 2.0
        code = exchange.transport.poll()
        while code is None and time.time() < deadline:
            time.sleep(0.05)
            code = exchange.transport.poll()
        assert code is not None
    finally:
        exchange.close()


def test_stdio_force_terminate_is_interruption_not_recovery() -> None:
    exchange = _open_exchange(mode="success", delay="5")
    try:
        exchange.initialize()
        exchange.list_tools()

        def _late_call() -> None:
            exchange.call_tool("amiga_baseline", {"machine": "Box"})

        import threading

        err: list[BaseException] = []

        def runner() -> None:
            try:
                _late_call()
            except BaseException as e:  # noqa: BLE001
                err.append(e)

        t = threading.Thread(target=runner)
        t.start()
        time.sleep(0.2)
        exchange.transport.force_terminate()
        t.join(timeout=5)
        assert err
        assert isinstance(err[0], McpError)
        assert err[0].error_kind is McpErrorKind.INTERRUPTED
    finally:
        exchange.close()


def test_stdio_jsonrpc_error_not_ordinary_refusal(store: DispositionStore) -> None:
    exchange = _open_exchange(mode="jsonrpc_error_with_marker")
    try:
        adapter = RestrictedAmiGentDiscovery(
            exchange=exchange,
            store=store,
            binding=_binding(),
            runtime_assertions=_assertions(),
        )
        with pytest.raises(RestrictedAdapterError) as exc:
            adapter.discover_baseline()
        assert exc.value.classification is not None
        assert exc.value.classification.kind is FrameworkFailureKind.UNKNOWN_AMBIGUOUS
        assert exc.value.classification.error_kind == McpErrorKind.PROTOCOL_ERROR.value
    finally:
        exchange.close()


def test_stdio_controlled_shutdown() -> None:
    exchange = _open_exchange(mode="success")
    exchange.initialize()
    exchange.close()
    assert exchange.transport.poll() is not None


def test_contradictory_envelope_direct() -> None:
    with pytest.raises(BaselineExtractionError, match="contradict"):
        extract_baseline_or_error(
            {
                "content": [{"type": "text", "text": '{"a":1}'}],
                "isError": False,
                "structuredContent": {"result": '{"a":2}'},
            }
        )
