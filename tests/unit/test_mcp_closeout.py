"""Bounded close-out regressions for PR #11 (fixture admission, hold, transport)."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import pytest

from atestframework.adapt.amigent import (
    RestrictedAdapterError,
    RestrictedAmiGentDiscovery,
    RuntimeCompatibilityAssertions,
    TargetBinding,
    assess_restricted_compatibility,
)
from atestframework.adapt.amigent.failures import FrameworkFailureKind
from atestframework.adapt.mcp.exchange import McpError, McpErrorKind
from atestframework.adapt.mcp.stdio import (
    AuthorisedFixtureStdioExchange,
    StdioMcpExchange,
    StdioProcessTransport,
    fixture_server_command,
    fixture_server_env,
    open_fixture_stdio_exchange,
    validate_fixture_launch,
)
from atestframework.capability.classification import CapabilityTier
from atestframework.disposition.store import DispositionStore
from atestframework.results.types import InfrastructureOutcome


@pytest.fixture
def store(tmp_path: Path) -> DispositionStore:
    return DispositionStore(tmp_path / "state")


def _binding() -> TargetBinding:
    return TargetBinding(
        framework_target_id="closeout",
        machine_selector="Box",
        expected_roster_id="id-box",
    )


def _assertions() -> RuntimeCompatibilityAssertions:
    return RuntimeCompatibilityAssertions(
        testing_comms_behaviour=True,
        restricted_profile=True,
        claim_tier=CapabilityTier.EXPOSED,
        evidence=("closeout",),
    )


def test_forged_fixture_flag_arbitrary_command_refused_before_launch(
    store: DispositionStore,
) -> None:
    transport = StdioProcessTransport(
        command=[sys.executable, "-c", "import time; time.sleep(60)"],
        env=fixture_server_env(mode="success"),
    )
    # Forged subclass construction without seal must fail before start.
    with pytest.raises(PermissionError, match="open_fixture_stdio_exchange|forged"):
        AuthorisedFixtureStdioExchange(transport=transport, _seal=object())

    exchange = StdioMcpExchange(transport=transport)
    assert exchange.authorised_fixture is False
    adapter = RestrictedAmiGentDiscovery(
        exchange=exchange,
        store=store,
        binding=_binding(),
        runtime_assertions=_assertions(),
    )
    with pytest.raises(RestrictedAdapterError, match="not admitted|forged"):
        adapter.assess_compatibility()
    # Process must not have been started by the refusal path.
    assert transport.poll() is None
    assert transport.pid() is None


def test_env_extra_cannot_override_fixture_pythonpath() -> None:
    with pytest.raises(ValueError, match="PYTHONPATH"):
        fixture_server_env(extra={"PYTHONPATH": "/evil/path"})
    with pytest.raises(PermissionError, match="command does not match"):
        validate_fixture_launch(
            [sys.executable, "-c", "print('nope')"],
            fixture_server_env(mode="success"),
        )


def test_public_compatibility_refuses_arbitrary_exchange() -> None:
    transport = StdioProcessTransport(
        command=fixture_server_command(),
        env=fixture_server_env(mode="success"),
    )
    exchange = StdioMcpExchange(transport=transport)
    with pytest.raises(TypeError, match="supported path|forged"):
        assess_restricted_compatibility(exchange, runtime_assertions=_assertions())


def test_comms_loss_auto_terminals_session_without_caller_hold() -> None:
    exchange = open_fixture_stdio_exchange(mode="connection_failure")
    try:
        exchange.initialize()
        exchange.list_tools()
        with pytest.raises(McpError) as exc:
            exchange.call_tool("amiga_baseline", {"machine": "Box"})
        assert exc.value.error_kind is McpErrorKind.TOOL_ERROR
        assert "not_attempted" in str(exc.value)
        assert exchange.is_terminal()
        # Metadata reassessment refused without caller mark_held.
        with pytest.raises(McpError, match="terminal|held"):
            exchange.list_tools()
        with pytest.raises(McpError, match="terminal|held"):
            exchange.initialize()
    finally:
        exchange.close()


def test_init_failure_structured_discovery_result(store: DispositionStore) -> None:
    exchange = open_fixture_stdio_exchange(mode="bad_protocol")
    try:
        adapter = RestrictedAmiGentDiscovery(
            exchange=exchange,
            store=store,
            binding=_binding(),
            runtime_assertions=_assertions(),
        )
        with pytest.raises(RestrictedAdapterError) as exc:
            adapter.discover_baseline()
        assert exc.value.result is not None
        assert exc.value.result.infrastructure is InfrastructureOutcome.SETUP_FAILED
        assert exc.value.classification is not None
        assert any(
            "pre-operation setup" in m or "protocol" in m.lower()
            for m in exc.value.result.messages
        )
        ok, _ = store.is_admissible("closeout")
        assert not ok
    finally:
        exchange.close()


def test_oversized_unterminated_reported_promptly() -> None:
    exchange = open_fixture_stdio_exchange(
        mode="oversized_unterminated",
        max_message_bytes=8_000,
        startup_timeout=30.0,
    )
    try:
        exchange.initialize()
        exchange.list_tools()
        started = time.monotonic()
        with pytest.raises(McpError) as exc:
            exchange.call_tool("amiga_baseline", {"machine": "Box"})
        elapsed = time.monotonic() - started
        assert exc.value.error_kind is McpErrorKind.INTERRUPTED
        assert elapsed < 15.0  # must not wait for the fixture's 60s sleep
        assert exchange.is_terminal()
        assert exc.value.raw_evidence is not None
        # Incomplete/truncated indication present.
        detail = str(exc.value).lower()
        assert "oversized" in detail or "truncated" in detail or "incomplete" in detail
        raw = exc.value.raw_evidence
        assert getattr(raw, "value", None) is not None or isinstance(raw, dict)
    finally:
        exchange.close()


def test_send_timeout_stops_writer_and_shuts_down_child() -> None:
    # Child never reads stdin so the OS pipe buffer fills and write blocks.
    cmd = [sys.executable, "-c", "import time; time.sleep(30)"]
    transport = StdioProcessTransport(
        command=cmd,
        env={
            "PATH": os.environ.get("PATH", ""),
            "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
            "PYTHONUNBUFFERED": "1",
        },
        send_timeout=0.4,
        shutdown_timeout=1.0,
        max_message_bytes=256_000,
    )
    transport.start()
    try:
        payload = (b"y" * 64_000) + b"\n"
        raised = False
        for _ in range(64):
            try:
                transport.send_line(payload)
            except Exception:
                raised = True
                break
        assert raised
    finally:
        transport.close()
        deadline = time.monotonic() + 5.0
        while transport.poll() is None and time.monotonic() < deadline:
            time.sleep(0.05)
        assert transport.poll() is not None


def test_wrong_id_preserves_raw_evidence() -> None:
    exchange = open_fixture_stdio_exchange(mode="wrong_id")
    try:
        exchange.initialize()
        with pytest.raises(McpError) as exc:
            exchange.list_tools()
        assert exc.value.error_kind is McpErrorKind.PROTOCOL_ERROR
        assert exc.value.raw_evidence is not None
        assert exchange.is_terminal()
        # Completeness: correlated response unavailable.
        assert "correlated_response" in (exc.value.unavailable_material or ())
    finally:
        exchange.close()
