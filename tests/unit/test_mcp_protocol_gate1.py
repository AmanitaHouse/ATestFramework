"""Gate 1 — offline MCP protocol handling and captured-fixture replay."""

from __future__ import annotations

import json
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
from atestframework.adapt.mcp.baseline_extract import (
    BaselineExtractionError,
    extract_baseline_or_error,
)
from atestframework.adapt.mcp.captured import CapturedFixtureExchange, default_fixture_root
from atestframework.adapt.mcp.evidence_limits import DEFAULT_MAX_RAW_CHARS, bound_jsonable
from atestframework.adapt.mcp.exchange import McpErrorKind
from atestframework.adapt.mcp.jsonrpc import (
    JsonRpcError,
    build_request,
    parse_json_line,
    parse_response,
)
from atestframework.adapt.mcp.protocol import VERIFIED_PROTOCOL_VERSION
from atestframework.adapt.mcp.simulated import COMBINED_RESTRICTED_TESTING_TOOLS
from atestframework.capability.classification import CapabilityTier
from atestframework.disposition.store import DispositionStore
from atestframework.results.types import InfrastructureOutcome


FIXTURE_ROOT = default_fixture_root()
SUCCESS_ROSTER = "amiga-649c3a1200a9441aa0364bb53417f73d"
SPARSE_ROSTER = "amiga-307d1fb1a2bc46e3ba6dae59301c250c"


@pytest.fixture
def store(tmp_path: Path) -> DispositionStore:
    return DispositionStore(tmp_path / "state")


def _assertions() -> RuntimeCompatibilityAssertions:
    return RuntimeCompatibilityAssertions(
        testing_comms_behaviour=True,
        restricted_profile=True,
        runtime_identity_note="offline captured fixtures; not package identity",
        claim_tier=CapabilityTier.SIMULATED_VERIFICATION,
        evidence=("docs/discovery/fixtures/isolated-runtime-f3990b6/",),
    )


def _binding(roster: str = SUCCESS_ROSTER) -> TargetBinding:
    return TargetBinding(
        framework_target_id="captured-sim",
        machine_selector="SimBox",
        expected_roster_id=roster,
    )


def test_verified_protocol_version_pin() -> None:
    assert VERIFIED_PROTOCOL_VERSION == "2025-06-18"
    init = json.loads((FIXTURE_ROOT / "mcp_initialize.json").read_text(encoding="utf-8"))
    assert init["result"]["protocolVersion"] == VERIFIED_PROTOCOL_VERSION


def test_jsonrpc_request_response_correlation() -> None:
    req = build_request("tools/list", request_id=3)
    line = req.encode_line()
    obj = parse_json_line(line, max_bytes=10_000)
    assert obj["id"] == 3
    resp = parse_response(
        {"jsonrpc": "2.0", "id": 3, "result": {"tools": []}},
        expected_id=3,
    )
    assert resp.ok
    with pytest.raises(JsonRpcError, match="does not match"):
        parse_response(
            {"jsonrpc": "2.0", "id": 9, "result": {}},
            expected_id=3,
        )
    with pytest.raises(JsonRpcError, match="invalid JSON"):
        parse_json_line(b"{nope", max_bytes=100)


def test_baseline_extraction_consistent_dual_representation() -> None:
    envelope = json.loads(
        (FIXTURE_ROOT / "baseline_success_envelope.json").read_text(encoding="utf-8")
    )["envelope"]
    extraction = extract_baseline_or_error(envelope)
    assert not extraction.is_error
    assert extraction.sources_used == (
        "content[0].text",
        "structuredContent.result",
    )
    assert extraction.payload["target"]["id"] == SUCCESS_ROSTER
    assert extraction.raw_preserved.truncated is False


def test_baseline_extraction_refuses_contradiction() -> None:
    envelope = {
        "content": [{"type": "text", "text": json.dumps({"target": {"id": "a"}})}],
        "isError": False,
        "structuredContent": {"result": json.dumps({"target": {"id": "b"}})},
    }
    with pytest.raises(BaselineExtractionError, match="contradict"):
        extract_baseline_or_error(envelope)


def test_baseline_extraction_sparse_and_alternatives() -> None:
    sparse = json.loads(
        (FIXTURE_ROOT / "baseline_sparse_envelope.json").read_text(encoding="utf-8")
    )["envelope"]
    extraction = extract_baseline_or_error(sparse)
    assert extraction.payload["target"]["id"] == SPARSE_ROSTER
    direct = extract_baseline_or_error({"target": {"id": "direct"}})
    assert direct.sources_used == ("direct_object",)
    text = extract_baseline_or_error(json.dumps({"target": {"id": "from-text"}}))
    assert text.sources_used == ("direct_json_text",)


def test_captured_init_does_not_invent_testing_fields() -> None:
    exchange = CapturedFixtureExchange()
    init = exchange.initialize()
    meta = init.actual_mcp_metadata()
    assert "testing_mode" not in meta
    assert "read_only_mode" not in meta
    assert init.testing_mode is None
    assert init.read_only_mode is None
    assert init.protocol_version == VERIFIED_PROTOCOL_VERSION
    # serverInfo.version is MCP SDK identity, not AmiGent package identity.
    assert init.server_version  # present but not treated as package pin


def test_captured_tool_surface_matches_pin() -> None:
    tools = CapturedFixtureExchange().list_tools()
    assert {t.name for t in tools} == set(COMBINED_RESTRICTED_TESTING_TOOLS)


@pytest.mark.parametrize(
    ("scenario", "kind", "infra"),
    [
        ("connection_failure", FrameworkFailureKind.NOT_ATTEMPTED, InfrastructureOutcome.COMMUNICATIONS_LOST),
        ("interrupt", FrameworkFailureKind.CONFLICTING_MARKERS, InfrastructureOutcome.COMMUNICATIONS_LOST),
    ],
)
def test_captured_error_classifications(
    store: DispositionStore,
    scenario: str,
    kind: FrameworkFailureKind,
    infra: InfrastructureOutcome,
) -> None:
    exchange = CapturedFixtureExchange(scenario=scenario)
    adapter = RestrictedAmiGentDiscovery(
        exchange=exchange,
        store=store,
        binding=_binding(),
        runtime_assertions=_assertions(),
    )
    with pytest.raises(RestrictedAdapterError) as exc:
        adapter.discover_baseline()
    assert exc.value.classification is not None
    assert exc.value.classification.kind is kind
    assert exc.value.classification.infrastructure is infra
    assert exc.value.classification.refuse_further_ordinary_ops
    with pytest.raises(RestrictedAdapterError, match="held|refuse"):
        adapter.discover_baseline()
    assert adapter.ordinary_requests_after_hold >= 1
    counts = adapter.automatic_recovery_action_counts()
    assert counts["retries"] == 0
    assert counts["reconnects"] == 0
    assert counts["fallback_transports"] == 0
    assert counts["post_loss_probes"] == 0


def test_captured_held_after_connection_failure(store: DispositionStore) -> None:
    exchange = CapturedFixtureExchange(scenario="connection_failure")
    # First call → not_attempted and hold; second tool call → held marker.
    with pytest.raises(Exception):
        exchange.call_tool("amiga_baseline", {"machine": "SimBox"})
    with pytest.raises(Exception) as exc:
        exchange.call_tool("amiga_baseline", {"machine": "SimBox"})
    clf = classify_provider_failure(str(exc.value), error_kind=McpErrorKind.TOOL_ERROR)
    assert clf.kind is FrameworkFailureKind.HELD


def test_captured_held_after_interrupt(store: DispositionStore) -> None:
    del store
    exchange = CapturedFixtureExchange(scenario="interrupt")
    with pytest.raises(Exception):
        exchange.call_tool("amiga_baseline", {"machine": "SimBox"})
    with pytest.raises(Exception) as exc:
        exchange.call_tool("amiga_baseline", {"machine": "SimBox"})
    clf = classify_provider_failure(str(exc.value), error_kind=McpErrorKind.TOOL_ERROR)
    assert clf.kind is FrameworkFailureKind.HELD


def test_outside_surface_ordinary_refusal() -> None:
    exchange = CapturedFixtureExchange(scenario="outside")
    with pytest.raises(Exception) as exc:
        exchange.call_tool("amiga_exec", {})
    clf = classify_provider_failure(str(exc.value), error_kind=McpErrorKind.TOOL_ERROR)
    assert clf.kind is FrameworkFailureKind.ORDINARY_REFUSAL
    assert clf.refuse_further_ordinary_ops is False


def test_jsonrpc_failure_with_marker_text_not_tool_refusal() -> None:
    clf = classify_provider_failure(
        "transport failed AMIGENT_TESTING_ERR=unsupported should not win",
        error_kind=McpErrorKind.PROTOCOL_ERROR,
    )
    assert clf.kind is FrameworkFailureKind.UNKNOWN_AMBIGUOUS
    assert clf.refuse_further_ordinary_ops is True


def test_captured_success_and_sparse_adapter(store: DispositionStore) -> None:
    for scenario, roster in (("success", SUCCESS_ROSTER), ("sparse", SPARSE_ROSTER)):
        exchange = CapturedFixtureExchange(scenario=scenario)
        adapter = RestrictedAmiGentDiscovery(
            exchange=exchange,
            store=store,
            binding=_binding(roster),
            runtime_assertions=_assertions(),
            evidence_dir=store.root / "mirror",
        )
        baseline = adapter.discover_baseline()
        assert baseline.target.target_id == roster
        assert baseline.provenance_tier == CapabilityTier.SIMULATED_VERIFICATION.value
        result = adapter.last_result()
        assert result is not None
        assert result.infrastructure is InfrastructureOutcome.COMPLETED
        assert adapter.durable_evidence_paths()
        raw_ev = [
            e for e in adapter.preserved_evidence() if e.get("kind") == "raw_baseline_response"
        ]
        assert raw_ev
        assert "raw" in raw_ev[0]


def test_wholly_malformed_baseline_identity_uncertainty(store: DispositionStore) -> None:
    class BadExchange(CapturedFixtureExchange):
        def call_tool(self, name: str, arguments=None):  # type: ignore[no-untyped-def]
            self._requests.append((f"tools/call:{name}", dict(arguments or {})))
            return {
                "content": [{"type": "text", "text": "not-json{{{"}],
                "isError": False,
                "structuredContent": {"result": "also-bad"},
            }

    adapter = RestrictedAmiGentDiscovery(
        exchange=BadExchange(),
        store=store,
        binding=_binding(),
        runtime_assertions=_assertions(),
    )
    with pytest.raises(RestrictedAdapterError) as exc:
        adapter.discover_baseline()
    assert exc.value.classification is not None
    assert exc.value.classification.kind is FrameworkFailureKind.IDENTITY_UNCERTAIN
    with pytest.raises(RestrictedAdapterError, match="held|refuse|disposition"):
        adapter.discover_baseline()


def test_blocked_path_persistence_failure_retains_exclusion(
    store: DispositionStore,
) -> None:
    adapter = RestrictedAmiGentDiscovery(
        exchange=CapturedFixtureExchange(scenario="success"),
        store=store,
        binding=_binding(),
        runtime_assertions=_assertions(),
        fail_evidence_persist=True,
    )
    with pytest.raises(RestrictedAdapterError, match="persistence failed"):
        adapter.discover_baseline()
    result = adapter.last_result()
    assert result is not None
    assert result.infrastructure is InfrastructureOutcome.HOST_PERSISTENCE_FAILED
    assert result.disposition_persist_failed
    ok, _ = store.is_admissible("captured-sim")
    assert not ok


def test_raw_evidence_truncation_recorded(store: DispositionStore) -> None:
    huge = "Z" * (DEFAULT_MAX_RAW_CHARS + 500)
    bounded = bound_jsonable({"blob": huge})
    assert bounded.truncated
    assert bounded.note

    class HugeExchange(CapturedFixtureExchange):
        def call_tool(self, name: str, arguments=None):  # type: ignore[no-untyped-def]
            self._requests.append((f"tools/call:{name}", dict(arguments or {})))
            payload = {
                "target": {
                    "id": SUCCESS_ROSTER,
                    "name": "SimBox",
                    "address": "127.0.0.1",
                    "runtime": {},
                    "note": "x",
                },
                "os": {"kickstart": "40.60"},
                "daemon": {
                    "protocol": 4,
                    "sysinfo": {},
                    "revision": {"status": "unavailable", "note": "n/a"},
                },
                "memory": {"unit": "bytes"},
                "volumes": [
                    {
                        "name": "RAM Disk:",
                        "used_bytes": 0,
                        "free_bytes": 1,
                        "capacity_bytes": 1,
                        "blocksize_bytes": 512,
                    }
                ],
                "unavailable": [],
                "side_effects": ["SYSINFO"],
                "assignments": {"status": "not_provided", "note": "n/a"},
                "padding": huge,
            }
            text = json.dumps(payload)
            return {
                "content": [{"type": "text", "text": text}],
                "isError": False,
                "structuredContent": {"result": text},
            }

    adapter = RestrictedAmiGentDiscovery(
        exchange=HugeExchange(),
        store=store,
        binding=_binding(),
        runtime_assertions=_assertions(),
    )
    baseline = adapter.discover_baseline()
    assert baseline.target.target_id == SUCCESS_ROSTER
    result = adapter.last_result()
    assert result is not None
    assert result.evidence_completeness.value == "PARTIAL"
    assert any("truncated" in m.lower() for m in result.messages)


def test_captured_fixture_without_assertions_is_incompatible(
    store: DispositionStore,
) -> None:
    # Captured fixtures are admitted by the Increment 3 boundary, but without
    # independent testing/profile assertions compatibility remains unmet.
    adapter = RestrictedAmiGentDiscovery(
        exchange=CapturedFixtureExchange(),
        store=store,
        binding=_binding(),
        runtime_assertions=None,
    )
    assessment = adapter.assess_compatibility()
    assert not assessment.compatible
