"""Offline tests for the restricted AmiGent adapter (Host-Only Increment 2).

Deterministic simulated MCP only. No network. No AmiGent subprocess.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from atestframework.adapt.amigent import (
    ADMITTED_PROVIDER_TOOLS,
    RestrictedAmiGentDiscovery,
    assess_operation_admission,
    classify_provider_failure,
)
from atestframework.adapt.amigent.adapter import RestrictedAdapterError
from atestframework.adapt.amigent.baseline_map import map_amiga_baseline
from atestframework.adapt.amigent.failures import FrameworkFailureKind
from atestframework.adapt.mcp.simulated import (
    ERR_HELD,
    ERR_NOT_ATTEMPTED,
    ERR_UNCERTAIN,
    ERR_UNSUPPORTED,
    SimulatedMcpExchange,
    SimulatedScenario,
    compatible_restricted_tools,
    default_baseline_payload,
)
from atestframework.adapt.mcp.exchange import McpToolDescriptor
from atestframework.capability.classification import CapabilityTier
from atestframework.disposition.store import DispositionStore, TargetDisposition
from atestframework.results.types import FunctionalVerdict, InfrastructureOutcome


@pytest.fixture
def store(tmp_path: Path) -> DispositionStore:
    return DispositionStore(tmp_path / "state")


def _adapter(
    store: DispositionStore,
    scenario: SimulatedScenario | None = None,
    *,
    target_id: str = "sim-amiga",
    evidence_dir: Path | None = None,
) -> tuple[RestrictedAmiGentDiscovery, SimulatedMcpExchange]:
    exchange = SimulatedMcpExchange(scenario or SimulatedScenario())
    adapter = RestrictedAmiGentDiscovery(
        exchange=exchange,
        store=store,
        target_id=target_id,
        evidence_dir=evidence_dir,
    )
    return adapter, exchange


def test_compatible_restricted_testing_profile(store: DispositionStore) -> None:
    adapter, _ = _adapter(store)
    assessment = adapter.assess_compatibility()
    assert assessment.compatible
    assert assessment.required_tools_present
    assert assessment.testing_comms_behaviour_established
    assert assessment.restricted_profile_established
    assert assessment.read_only_hint_sufficient is False
    tiers = {c.tier for c in assessment.claims}
    assert tiers == {CapabilityTier.SIMULATED_VERIFICATION}
    assert CapabilityTier.EXPOSED not in tiers
    assert CapabilityTier.OBSERVED not in tiers


def test_older_runtime_without_area_a_b(store: DispositionStore) -> None:
    scenario = SimulatedScenario(
        server_version="1.4.0",
        testing_mode=None,
        read_only_mode=None,
        omit_profile_flags=True,
        tools=(
            McpToolDescriptor(name="amiga_list", description="legacy"),
            McpToolDescriptor(name="amiga_exec", description="legacy"),
        ),
    )
    adapter, _ = _adapter(store, scenario)
    assessment = adapter.assess_compatibility()
    assert not assessment.compatible
    assert not assessment.required_tools_present
    assert any("amiga_baseline" in r for r in assessment.refusal_reasons)
    assert any(p.identifier == "AMIGENT_TESTING" and not p.established
               for p in assessment.prerequisites)


def test_missing_required_tools(store: DispositionStore) -> None:
    scenario = SimulatedScenario(
        tools=(McpToolDescriptor(name="amiga_list"),),
        testing_mode=True,
        read_only_mode=True,
    )
    adapter, _ = _adapter(store, scenario)
    assessment = adapter.assess_compatibility()
    assert not assessment.compatible
    assert not assessment.required_tools_present


def test_unexpected_incompatible_schema(store: DispositionStore) -> None:
    bad = McpToolDescriptor(
        name="amiga_baseline",
        input_schema={
            "type": "object",
            "required": ["command", "path"],
            "properties": {"command": {"type": "string"}, "path": {"type": "string"}},
        },
        annotations={"readOnlyHint": True},
    )
    scenario = SimulatedScenario(tools=(bad,), testing_mode=True, read_only_mode=True)
    adapter, _ = _adapter(store, scenario)
    assessment = adapter.assess_compatibility()
    assert not assessment.compatible
    assert any("incompatible" in r or "unexpected required" in r
               for r in assessment.refusal_reasons)


def test_valid_baseline_response_mapping(store: DispositionStore) -> None:
    adapter, _ = _adapter(store)
    baseline = adapter.discover_baseline()
    assert baseline.provenance_tier == CapabilityTier.SIMULATED_VERIFICATION.value
    assert baseline.target.name == "Box"
    assert baseline.os.fields["os"] == "ApolloOS"
    assert baseline.os.fields["kickstart"] == "47.115"
    chip = next(m for m in baseline.memory_classes if m.class_name == "chip")
    assert chip.free == 1048576
    assert chip.unit == "bytes"
    fast = next(m for m in baseline.memory_classes if m.class_name == "fast")
    assert fast.total == 16777216
    assert baseline.volumes[0].name == "RAM Disk:"
    assert baseline.daemon.protocol == 6
    assert baseline.daemon.revision_status == "unavailable"
    assert "daemon.revision" in baseline.unavailable
    assert baseline.assignments_status == "not_provided"
    assert "live_assignments_including_T" in baseline.not_inferred
    assert "daemon_binary_revision_from_protocol" in baseline.not_inferred
    assert baseline.provenance_tier != CapabilityTier.EXPOSED.value
    assert baseline.provenance_tier != CapabilityTier.OBSERVED.value


def test_missing_and_malformed_baseline(store: DispositionStore) -> None:
    incomplete = default_baseline_payload()
    del incomplete["memory"]
    adapter, _ = _adapter(
        store, SimulatedScenario(baseline_payload=incomplete)
    )
    with pytest.raises(RestrictedAdapterError, match="missing required sections"):
        adapter.discover_baseline()

    adapter2, _ = _adapter(
        store, SimulatedScenario(baseline_raw_text="not-json{")
    )
    adapter2.assess_compatibility()
    with pytest.raises(RestrictedAdapterError, match="not valid JSON"):
        adapter2.discover_baseline()


def test_explicitly_unavailable_fields_preserved(store: DispositionStore) -> None:
    payload = default_baseline_payload()
    # Drop chip_largest from memory; keep it listed under unavailable.
    payload["memory"].pop("chip_largest", None)
    if "memory.chip_largest" not in payload["unavailable"]:
        payload["unavailable"].append("memory.chip_largest")
    baseline = map_amiga_baseline(payload)
    chip = next(m for m in baseline.memory_classes if m.class_name == "chip")
    assert "chip_largest" in chip.unavailable
    assert "memory.chip_largest" in baseline.unavailable
    assert chip.largest is None


def test_zero_memory_kept(store: DispositionStore) -> None:
    del store
    payload = default_baseline_payload()
    payload["memory"]["chip_free"] = 0
    baseline = map_amiga_baseline(payload)
    chip = next(m for m in baseline.memory_classes if m.class_name == "chip")
    assert chip.free == 0
    assert "chip_free" not in chip.unavailable


def test_refusal_of_non_allowlisted_operations(store: DispositionStore) -> None:
    adapter, _ = _adapter(store)
    for op in (
        "amiga_exec",
        "amiga_put",
        "amiga_delete",
        "amiga_run",
        "amiga_restart",
        "amiga_list",
        "general_exec",
        "graphical_interaction",
        "assignment_change",
        "composite_unassessed",
    ):
        decision = assess_operation_admission(op)
        assert not decision.admitted, op
        with pytest.raises(RestrictedAdapterError):
            adapter.request_operation(op)
    assert ADMITTED_PROVIDER_TOOLS == frozenset({"amiga_baseline"})
    assert assess_operation_admission("amiga_list").future_candidate


@pytest.mark.parametrize(
    "marker,kind",
    [
        (ERR_UNCERTAIN + " during command", FrameworkFailureKind.UNCERTAIN_COMPLETION),
        (ERR_NOT_ATTEMPTED + " before transmission", FrameworkFailureKind.NOT_ATTEMPTED),
        (ERR_HELD + " this Amiga is held after a communications loss", FrameworkFailureKind.HELD),
        (ERR_UNSUPPORTED + " outside the testing-compatible server scope", FrameworkFailureKind.UNSUPPORTED),
    ],
)
def test_area_a_failure_markers(marker: str, kind: FrameworkFailureKind) -> None:
    classification = classify_provider_failure(marker)
    assert classification.kind == kind
    assert classification.functional is FunctionalVerdict.NOT_EXECUTED
    if kind is FrameworkFailureKind.UNSUPPORTED:
        assert not classification.is_communications_loss
        assert not classification.refuse_further_ordinary_ops
    else:
        assert classification.refuse_further_ordinary_ops
        assert classification.forbids_automatic_recovery_actions


def test_unknown_and_ambiguous_failures_conservative() -> None:
    c = classify_provider_failure("something weird happened on the wire")
    assert c.kind is FrameworkFailureKind.UNKNOWN_AMBIGUOUS
    assert c.is_communications_loss
    assert c.refuse_further_ordinary_ops
    assert c.durable_disposition is TargetDisposition.UNKNOWN


def test_ordinary_refusal_not_comms_loss() -> None:
    c = classify_provider_failure("AMIGENT_READ_ONLY: amiga_exec is not offered by this server")
    assert c.kind is FrameworkFailureKind.ORDINARY_REFUSAL
    assert not c.is_communications_loss
    assert not c.refuse_further_ordinary_ops


def test_interrupted_exchange_uncertain(store: DispositionStore) -> None:
    adapter, exchange = _adapter(
        store, SimulatedScenario(baseline_interrupted=True)
    )
    with pytest.raises(RestrictedAdapterError) as raised:
        adapter.discover_baseline()
    assert raised.value.classification is not None
    assert raised.value.classification.kind in {
        FrameworkFailureKind.INTERRUPTED,
        FrameworkFailureKind.UNCERTAIN_COMPLETION,
    }
    assert raised.value.result is not None
    assert raised.value.result.functional is FunctionalVerdict.NOT_EXECUTED
    assert raised.value.result.infrastructure in {
        InfrastructureOutcome.INTERRUPTED,
        InfrastructureOutcome.COMMUNICATIONS_LOST,
    }
    counts = adapter.automatic_recovery_action_counts()
    assert counts["retries"] == 0
    assert counts["reconnects"] == 0
    assert counts["fallback_transports"] == 0
    assert counts["post_loss_probes"] == 0
    assert exchange.ordinary_request_count_after_hold() == 0


def test_durable_taint_across_adapter_and_store_reconstruction(
    store: DispositionStore, tmp_path: Path
) -> None:
    adapter, _ = _adapter(
        store,
        SimulatedScenario(baseline_error=f"{ERR_UNCERTAIN} link dropped after send"),
        evidence_dir=tmp_path / "ev",
    )
    with pytest.raises(RestrictedAdapterError):
        adapter.discover_baseline()
    rec = store.load_target("sim-amiga")
    assert rec.disposition is TargetDisposition.UNKNOWN
    assert rec.reason
    evidence = adapter.preserved_evidence()
    assert evidence

    # Reconstruct adapter + store from same durable root.
    store2 = DispositionStore(tmp_path / "state")
    # store fixture already uses tmp_path/state — reuse same path
    store2 = DispositionStore(store.root)
    adapter2, exchange2 = _adapter(store2)
    ok, reason = store2.is_admissible("sim-amiga")
    assert not ok
    with pytest.raises(RestrictedAdapterError, match="durable disposition"):
        adapter2.discover_baseline()
    # No ordinary tools/call after hold/taint; refused attempts are local only.
    assert exchange2.request_count() == 0
    counts = adapter2.automatic_recovery_action_counts()
    assert counts["retries"] == 0
    assert counts["reconnects"] == 0
    assert counts["fallback_transports"] == 0
    assert counts["post_loss_probes"] == 0
    assert counts["ordinary_requests_after_hold"] >= 1


def test_zero_subsequent_ordinary_requests_after_comms_hold(
    store: DispositionStore,
) -> None:
    adapter, exchange = _adapter(
        store,
        SimulatedScenario(
            baseline_error=f"{ERR_NOT_ATTEMPTED} cannot reach amigentd"
        ),
    )
    with pytest.raises(RestrictedAdapterError):
        adapter.discover_baseline()
    before = exchange.request_count()
    with pytest.raises(RestrictedAdapterError):
        adapter.discover_baseline()
    with pytest.raises(RestrictedAdapterError):
        adapter.request_operation("amiga_baseline")
    # Second discover_baseline must not issue another tools/call.
    assert exchange.request_count() == before
    assert adapter.ordinary_requests_after_hold >= 1
    assert exchange.ordinary_request_count_after_hold() == 0
    assert adapter.automatic_recovery_action_counts()["retries"] == 0


def test_no_network_or_subprocess(store: DispositionStore) -> None:
    adapter, exchange = _adapter(store)
    adapter.assess_compatibility()
    adapter.discover_baseline()
    assert exchange.network_connection_attempts() == 0
    assert exchange.subprocess_launch_attempts() == 0


def test_simulated_verification_separated_from_exposed_observed(
    store: DispositionStore,
) -> None:
    adapter, _ = _adapter(store)
    assessment = adapter.assess_compatibility()
    baseline = adapter.discover_baseline()
    for claim in assessment.claims:
        assert claim.tier is CapabilityTier.SIMULATED_VERIFICATION
    assert baseline.provenance_tier == "simulated_verification"
    dumped = json.dumps(baseline.to_dict())
    assert "observed" not in dumped.lower() or "not_inferred" in dumped
    assert baseline.provenance_tier != "exposed"
    assert baseline.provenance_tier != "observed"


def test_functional_verdict_not_replaced_by_infrastructure(
    store: DispositionStore,
) -> None:
    adapter, _ = _adapter(
        store,
        SimulatedScenario(baseline_error=f"{ERR_UNCERTAIN} drop"),
    )
    with pytest.raises(RestrictedAdapterError) as raised:
        adapter.discover_baseline()
    result = raised.value.result
    assert result is not None
    assert result.functional is FunctionalVerdict.NOT_EXECUTED
    assert result.infrastructure is InfrastructureOutcome.COMMUNICATIONS_LOST


def test_compatibility_required_before_baseline_call(store: DispositionStore) -> None:
    scenario = SimulatedScenario(
        tools=compatible_restricted_tools(),
        testing_mode=False,
        read_only_mode=True,
    )
    adapter, exchange = _adapter(store, scenario)
    with pytest.raises(RestrictedAdapterError, match="compatibility"):
        adapter.discover_baseline()
    # initialize + tools/list happen during assess inside discover; no tools/call
    methods = [m for m, _ in exchange._requests]
    assert "tools/call" not in methods


def test_existing_simulator_regression_untouched() -> None:
    """Import smoke: Increment 1 simulator still importable beside Increment 2."""
    from atestframework.adapt import SimulatedAdapter, TargetAdapter, TargetDiscovery
    from atestframework.adapt.amigent import RestrictedAmiGentDiscovery

    assert SimulatedAdapter is not None
    assert TargetAdapter is not None
    assert TargetDiscovery is not None
    assert RestrictedAmiGentDiscovery is not None
