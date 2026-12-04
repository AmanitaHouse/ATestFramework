"""Focused R41–R46 correction regressions for Increment 3."""

from __future__ import annotations

import json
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
)
from atestframework.adapt.amigent.failures import FrameworkFailureKind
from atestframework.adapt.mcp.baseline_extract import (
    BaselineExtractionError,
    extract_baseline_or_error,
)
from atestframework.adapt.mcp.captured import CapturedFixtureExchange
from atestframework.adapt.mcp.exchange import McpError, McpErrorKind
from atestframework.adapt.mcp.jsonrpc import JsonRpcError, parse_json_line, parse_response
from atestframework.adapt.mcp.protocol import RestrictedMcpSession, VERIFIED_PROTOCOL_VERSION
from atestframework.adapt.mcp.stdio import (
    StdioMcpExchange,
    StdioProcessTransport,
    open_fixture_stdio_exchange,
)
from atestframework.adapt.mcp.simulated import SimulatedMcpExchange, SimulatedScenario
from atestframework.capability.classification import CapabilityTier
from atestframework.disposition.store import DispositionStore, TargetDisposition
from atestframework.results.types import InfrastructureOutcome


@pytest.fixture
def store(tmp_path: Path) -> DispositionStore:
    return DispositionStore(tmp_path / "state")


def _binding(roster: str = "id-box") -> TargetBinding:
    return TargetBinding(
        framework_target_id="corr-target",
        machine_selector="Box",
        expected_roster_id=roster,
    )


def _assertions(*, tier: CapabilityTier = CapabilityTier.SIMULATED_VERIFICATION):
    return RuntimeCompatibilityAssertions(
        testing_comms_behaviour=True,
        restricted_profile=True,
        claim_tier=tier,
        evidence=("test",),
    )


# --- R41 -----------------------------------------------------------------


def test_r41_non_fixture_stdio_refused(store: DispositionStore) -> None:
    transport = StdioProcessTransport(
        command=[sys.executable, "-c", "import time; time.sleep(30)"],
        env={"PATH": os.environ.get("PATH", "")},
    )
    exchange = StdioMcpExchange(transport=transport)
    assert exchange.authorised_fixture is False
    adapter = RestrictedAmiGentDiscovery(
        exchange=exchange,
        store=store,
        binding=_binding(),
        runtime_assertions=_assertions(tier=CapabilityTier.EXPOSED),
    )
    with pytest.raises(RestrictedAdapterError, match="not admitted|forged"):
        adapter.assess_compatibility()


def test_r41_assertions_cannot_authorise_arbitrary_exchange(store: DispositionStore) -> None:
    class Alien:
        def initialize(self):  # noqa: ANN001
            raise AssertionError("must not be called")

        def list_tools(self):  # noqa: ANN001
            raise AssertionError("must not be called")

        def call_tool(self, *a, **k):  # noqa: ANN001
            raise AssertionError("must not be called")

        def request_count(self) -> int:
            return 0

        def ordinary_request_count_after_hold(self) -> int:
            return 0

    adapter = RestrictedAmiGentDiscovery(
        exchange=Alien(),  # type: ignore[arg-type]
        store=store,
        binding=_binding(),
        runtime_assertions=_assertions(tier=CapabilityTier.EXPOSED),
    )
    with pytest.raises(RestrictedAdapterError, match="not admitted"):
        adapter.discover_baseline()


def test_r41_session_refuses_non_allowlisted_before_transmission() -> None:
    exchange = open_fixture_stdio_exchange(mode="success")
    try:
        exchange.initialize()
        exchange.list_tools()
        with pytest.raises(McpError, match="non-allowlisted|before transmission"):
            exchange.call_tool("amiga_exec", {"machine": "Box"})
        with pytest.raises(McpError, match="machine selector"):
            exchange.call_tool("amiga_baseline", {})
    finally:
        exchange.close()


def test_r41_fixture_claims_remain_simulated(store: DispositionStore) -> None:
    exchange = CapturedFixtureExchange(scenario="success")
    adapter = RestrictedAmiGentDiscovery(
        exchange=exchange,
        store=store,
        binding=TargetBinding(
            framework_target_id="cap",
            machine_selector="SimBox",
            expected_roster_id="amiga-649c3a1200a9441aa0364bb53417f73d",
        ),
        runtime_assertions=_assertions(tier=CapabilityTier.EXPOSED),
    )
    assessment = adapter.assess_compatibility()
    assert all(c.tier is CapabilityTier.SIMULATED_VERIFICATION for c in assessment.claims)
    baseline = adapter.discover_baseline()
    assert baseline.provenance_tier == CapabilityTier.SIMULATED_VERIFICATION.value


# --- R42 -----------------------------------------------------------------


def test_r42_oversized_and_unterminated_within_bounds() -> None:
    exchange = open_fixture_stdio_exchange(mode="oversized", max_message_bytes=8_000)
    try:
        exchange.initialize()
        exchange.list_tools()
        with pytest.raises(McpError) as exc:
            exchange.call_tool("amiga_baseline", {"machine": "Box"})
        assert exc.value.error_kind is McpErrorKind.INTERRUPTED
        assert exchange.is_terminal()
    finally:
        exchange.close()


def test_r42_empty_env_not_production_inherit() -> None:
    # Controlled empty env must not silently become os.environ.
    transport = StdioProcessTransport(
        command=[sys.executable, "-c", "import os,sys; sys.exit(0 if 'SECRET_X' not in os.environ else 1)"],
        env={},  # empty controlled
    )
    os.environ["SECRET_X"] = "leak"
    try:
        transport.start()
        transport.close()
        assert transport.poll() == 0
    finally:
        os.environ.pop("SECRET_X", None)


def test_r42_bounded_stderr() -> None:
    huge = "E" * 5_000
    exchange = open_fixture_stdio_exchange(
        mode="success", stderr=huge, max_stderr_bytes=200
    )
    try:
        exchange.initialize()
        diag = exchange.transport.stderr_diagnostics()
        assert diag.truncated
        assert diag.retained_size is not None and diag.retained_size <= 200
        assert "STDERR_TRUNCATED" in exchange.transport.stderr_text()
    finally:
        exchange.close()


# --- R43 -----------------------------------------------------------------


def test_r43_bool_and_float_ids_do_not_match_int() -> None:
    with pytest.raises(JsonRpcError, match="invalid type|does not match"):
        parse_response(
            {"jsonrpc": "2.0", "id": True, "result": {}},
            expected_id=1,
        )
    with pytest.raises(JsonRpcError, match="invalid type|does not match"):
        parse_response(
            {"jsonrpc": "2.0", "id": 1.0, "result": {}},
            expected_id=1,
        )
    with pytest.raises(JsonRpcError, match="duplicate key"):
        parse_json_line(b'{"a":1,"a":2}\n', max_bytes=100)


def test_r43_invalid_initialisation_protocol() -> None:
    exchange = open_fixture_stdio_exchange(mode="success")
    # Monkeypatch fixture by using a custom broken initialize via raw transport after close.
    exchange.close()

    # Dedicated fixture mode would be better; emulate via session against a script.
    cmd = [
        sys.executable,
        "-c",
        (
            "import json,sys\n"
            "line=sys.stdin.buffer.readline()\n"
            "msg=json.loads(line)\n"
            "sys.stdout.buffer.write(json.dumps({"
            "'jsonrpc':'2.0','id':msg['id'],"
            "'result':{'protocolVersion':'nope','serverInfo':{'name':'x'}}"
            "}).encode()+b'\\n')\n"
            "sys.stdout.buffer.flush()\n"
            "sys.stdin.buffer.readline()\n"
        ),
    ]
    transport = StdioProcessTransport(
        command=cmd,
        env={
            "PATH": os.environ.get("PATH", ""),
            "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
            "PYTHONUNBUFFERED": "1",
        },
    )
    session = RestrictedMcpSession(transport=transport)
    transport.start()
    try:
        with pytest.raises(McpError, match="unsupported protocolVersion"):
            session.initialize()
        assert session.is_terminal()
    finally:
        session.close()


def test_r43_ambiguous_tool_error_envelope() -> None:
    with pytest.raises(BaselineExtractionError, match="ambiguous|contradict"):
        extract_baseline_or_error(
            {
                "content": [{"type": "text", "text": "AMIGENT_READ_ONLY: x is not offered by this server"}],
                "isError": True,
                "structuredContent": {"result": {"sneaky": True}},
            }
        )
    with pytest.raises(BaselineExtractionError, match="Boolean"):
        extract_baseline_or_error(
            {
                "content": [{"type": "text", "text": "err"}],
                "isError": "yes",
            }
        )
    with pytest.raises(BaselineExtractionError, match="single text item"):
        extract_baseline_or_error(
            {
                "content": [
                    {"type": "text", "text": '{"a":1}'},
                    {"type": "text", "text": "extra"},
                ],
                "isError": False,
            }
        )


# --- R44 -----------------------------------------------------------------


def test_r44_timeout_auto_terminal_without_manual_hold() -> None:
    exchange = open_fixture_stdio_exchange(mode="success", delay="2.5", startup_timeout=30.0)
    try:
        session = exchange._require()
        exchange.initialize()
        exchange.list_tools()
        # Shorten only after handshake so cold start cannot false-timeout.
        session.default_timeout = 0.3
        with pytest.raises(McpError) as exc:
            exchange.call_tool("amiga_baseline", {"machine": "Box"})
        assert exc.value.error_kind is McpErrorKind.INTERRUPTED
        assert exchange.is_terminal()
        with pytest.raises(McpError, match="terminal|held"):
            exchange.call_tool("amiga_baseline", {"machine": "Box"})
        with pytest.raises(McpError, match="terminal|held"):
            exchange.list_tools()
    finally:
        exchange.close()


def test_r44_adapter_disposition_after_subprocess_interrupt(store: DispositionStore) -> None:
    exchange = open_fixture_stdio_exchange(mode="exit_on_call")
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
        assert exc.value.classification.kind is FrameworkFailureKind.INTERRUPTED
        assert exc.value.result is not None
        assert exc.value.result.infrastructure is InfrastructureOutcome.INTERRUPTED
        rec = store.load_target("corr-target")
        assert rec.disposition in {
            TargetDisposition.UNKNOWN,
            TargetDisposition.TAINTED,
        }
        assert exchange.is_terminal()
    finally:
        exchange.close()


# --- R45 -----------------------------------------------------------------


def test_r45_raw_failure_evidence_preserved(store: DispositionStore) -> None:
    exchange = open_fixture_stdio_exchange(mode="jsonrpc_error_with_marker")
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
        preserved = [
            e for e in adapter.preserved_evidence() if e.get("kind") == "provider_failure"
        ]
        assert preserved
        assert "raw" in preserved[0] or "mcp_error" in preserved[0]
    finally:
        exchange.close()


# --- R46 -----------------------------------------------------------------


def test_r46_blocked_result_evidence_failure_retains_exclusion(
    store: DispositionStore,
) -> None:
    # Incompatible simulated profile → blocked path after successful compatibility evidence.
    scenario = SimulatedScenario(
        testing_mode=False,
        read_only_mode=False,
        require_machine_selector="Box",
    )
    exchange = SimulatedMcpExchange(scenario)
    adapter = RestrictedAmiGentDiscovery(
        exchange=exchange,
        store=store,
        binding=_binding(),
        fail_evidence_persist_kinds=("blocked_result",),
    )
    with pytest.raises(RestrictedAdapterError) as exc:
        adapter.discover_baseline()
    result = exc.value.result
    assert result is not None
    assert result.infrastructure is InfrastructureOutcome.HOST_PERSISTENCE_FAILED
    assert any("evidence persistence failed" in m for m in result.messages)
    # Result file may still have been written after the blocked evidence failure.
    assert adapter.last_result() is not None
    ok, _ = store.is_admissible("corr-target")
    assert not ok


def test_r46_transient_blocked_evidence_then_result_persist(
    store: DispositionStore,
) -> None:
    scenario = SimulatedScenario(
        testing_mode=False,
        read_only_mode=False,
        require_machine_selector="Box",
    )
    adapter = RestrictedAmiGentDiscovery(
        exchange=SimulatedMcpExchange(scenario),
        store=store,
        binding=_binding(),
        fail_evidence_persist_kinds_once=("blocked_result",),
    )
    with pytest.raises(RestrictedAdapterError) as exc:
        adapter.discover_baseline()
    result = exc.value.result
    assert result is not None
    assert result.disposition_persist_failed or any(
        "evidence persistence failed" in m for m in result.messages
    )
    ok, _ = store.is_admissible("corr-target")
    assert not ok
