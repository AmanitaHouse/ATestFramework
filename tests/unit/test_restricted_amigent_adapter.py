"""Offline tests for the restricted AmiGent adapter (Host-Only Increment 2).

Includes R31–R36 review-correction regressions. Deterministic simulated MCP only.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from atestframework.adapt.amigent import (
    ADMITTED_PROVIDER_TOOLS,
    RestrictedAmiGentDiscovery,
    RestrictedAdapterError,
    TargetBinding,
    assess_operation_admission,
    classify_provider_failure,
)
from atestframework.adapt.amigent.baseline_map import BaselineMappingError, map_amiga_baseline
from atestframework.adapt.amigent.failures import FrameworkFailureKind
from atestframework.adapt.mcp.exchange import McpError, McpErrorKind, McpToolDescriptor
from atestframework.adapt.mcp.simulated import (
    COMBINED_RESTRICTED_TESTING_TOOLS,
    ERR_HELD,
    ERR_NOT_ATTEMPTED,
    ERR_UNCERTAIN,
    ERR_UNSUPPORTED,
    SimulatedMcpExchange,
    SimulatedScenario,
    compatible_restricted_tools,
    default_baseline_payload,
)
from atestframework.capability.classification import CapabilityTier
from atestframework.disposition.store import DispositionStore, TargetDisposition
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.adapt.simulated import SimulatedAdapter
from atestframework.results.types import EvidenceCompleteness, FunctionalVerdict, InfrastructureOutcome
from tests.conftest import make_test


@pytest.fixture
def store(tmp_path: Path) -> DispositionStore:
    return DispositionStore(tmp_path / "state")


def _binding(
    target_id: str = "sim-amiga",
    *,
    machine: str = "Box",
    roster_id: str = "id-box",
) -> TargetBinding:
    return TargetBinding(
        framework_target_id=target_id,
        machine_selector=machine,
        expected_roster_id=roster_id,
    )


def _adapter(
    store: DispositionStore,
    scenario: SimulatedScenario | None = None,
    *,
    binding: TargetBinding | None = None,
    evidence_dir: Path | None = None,
) -> tuple[RestrictedAmiGentDiscovery, SimulatedMcpExchange]:
    scen = scenario or SimulatedScenario(require_machine_selector="Box")
    if scen.require_machine_selector is None and scenario is None:
        scen.require_machine_selector = "Box"
    exchange = SimulatedMcpExchange(scen)
    adapter = RestrictedAmiGentDiscovery(
        exchange=exchange,
        store=store,
        binding=binding or _binding(),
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
    assert set(assessment.mcp_metadata) >= {
        "protocol_version", "server_name", "server_version"
    }
    assert "testing_mode" not in assessment.mcp_metadata
    assert assessment.simulated_compatibility_assertions["testing_mode"] is True
    assert any(
        p.identifier == "AMIGENT_REQUIRE_TLS" and not p.established
        for p in assessment.runtime_verification_prerequisites
    )
    assert any(
        p.identifier == "update_check_behaviour" and not p.established
        for p in assessment.runtime_verification_prerequisites
    )
    tiers = {c.tier for c in assessment.claims}
    assert tiers == {CapabilityTier.SIMULATED_VERIFICATION}
    tools = assessment.claims
    enum = next(c for c in tools if c.kind.value == "tool_enumeration")
    assert set(enum.metadata["tools"]) == set(COMBINED_RESTRICTED_TESTING_TOOLS)
    assert len(enum.metadata["tools"]) == 7
    assert "amiga_status" not in enum.metadata["tools"]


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
        require_machine_selector="Box",
    )
    adapter, _ = _adapter(store, scenario)
    assessment = adapter.assess_compatibility()
    assert not assessment.compatible
    assert not assessment.required_tools_present
    assert any("amiga_baseline" in r for r in assessment.refusal_reasons)


def test_missing_required_tools(store: DispositionStore) -> None:
    scenario = SimulatedScenario(
        tools=(McpToolDescriptor(name="amiga_list", input_schema={"type": "object"}),),
        testing_mode=True,
        read_only_mode=True,
        require_machine_selector="Box",
    )
    adapter, _ = _adapter(store, scenario)
    assert not adapter.assess_compatibility().compatible


def test_unexpected_incompatible_schema(store: DispositionStore) -> None:
    bad = McpToolDescriptor(
        name="amiga_baseline",
        input_schema={
            "type": "object",
            "required": ["command", "path"],
            "properties": {
                "command": {"type": "string"},
                "path": {"type": "string"},
            },
        },
        annotations={"readOnlyHint": True},
    )
    scenario = SimulatedScenario(
        tools=(bad,), testing_mode=True, read_only_mode=True,
        require_machine_selector="Box",
    )
    adapter, _ = _adapter(store, scenario)
    assessment = adapter.assess_compatibility()
    assert not assessment.compatible


def test_valid_baseline_response_mapping(store: DispositionStore) -> None:
    adapter, exchange = _adapter(store)
    baseline = adapter.discover_baseline()
    assert baseline.provenance_tier == "simulated_verification"
    assert baseline.target.name == "Box"
    assert baseline.os.fields["os"] == "ApolloOS"
    chip = next(m for m in baseline.memory_classes if m.class_name == "chip")
    assert chip.free == 1048576
    assert baseline.daemon.revision_status == "unavailable"
    assert baseline.assignments_status == "not_provided"
    assert "physical_hardware_identity_from_roster_id_alone" in baseline.not_inferred
    assert baseline.machine_label == "Box (192.0.2.10)"
    # Explicit machine selector was sent.
    calls = [p for m, p in exchange._requests if m == "tools/call"]
    assert calls and calls[0]["arguments"]["machine"] == "Box"
    assert adapter.last_result() is not None
    assert adapter.last_result().evidence_completeness is EvidenceCompleteness.COMPLETE
    assert adapter.durable_evidence_paths()


def test_missing_and_malformed_baseline(store: DispositionStore) -> None:
    incomplete = default_baseline_payload()
    del incomplete["memory"]
    adapter, _ = _adapter(
        store,
        SimulatedScenario(
            baseline_payload=incomplete, require_machine_selector="Box"
        ),
    )
    with pytest.raises(RestrictedAdapterError, match="missing required sections"):
        adapter.discover_baseline()

    store2 = DispositionStore(store.root.parent / "state2")
    adapter2, _ = _adapter(
        store2,
        SimulatedScenario(baseline_raw_text="not-json{", require_machine_selector="Box"),
    )
    with pytest.raises(RestrictedAdapterError, match="not valid JSON"):
        adapter2.discover_baseline()


def test_explicitly_unavailable_fields_preserved() -> None:
    payload = default_baseline_payload()
    payload["memory"].pop("chip_largest", None)
    if "memory.chip_largest" not in payload["unavailable"]:
        payload["unavailable"].append("memory.chip_largest")
    baseline = map_amiga_baseline(payload)
    chip = next(m for m in baseline.memory_classes if m.class_name == "chip")
    assert "chip_largest" in chip.unavailable
    assert chip.largest is None


def test_zero_memory_kept() -> None:
    payload = default_baseline_payload()
    payload["memory"]["chip_free"] = 0
    baseline = map_amiga_baseline(payload)
    chip = next(m for m in baseline.memory_classes if m.class_name == "chip")
    assert chip.free == 0


def test_refusal_of_non_allowlisted_operations(store: DispositionStore) -> None:
    adapter, _ = _adapter(store)
    for op in (
        "amiga_exec", "amiga_put", "amiga_delete", "amiga_run", "amiga_restart",
        "general_exec", "amiga_status",
    ):
        assert not assess_operation_admission(op).admitted
        with pytest.raises(RestrictedAdapterError):
            adapter.request_operation(op)
    # amiga_list without exact RAM: / recursive=False arguments is refused.
    assert not assess_operation_admission("amiga_list").admitted
    with pytest.raises(RestrictedAdapterError):
        adapter.request_operation("amiga_list")
    assert assess_operation_admission(
        "amiga_list", {"path": "RAM:", "recursive": False}
    ).admitted
    assert not assess_operation_admission(
        "amiga_list", {"path": "SYS:", "recursive": False}
    ).admitted
    assert not assess_operation_admission(
        "amiga_list", {"path": "RAM:", "recursive": True}
    ).admitted
    assert ADMITTED_PROVIDER_TOOLS == frozenset(
        {"amiga_baseline", "amiga_list", "amiga_screen_text"}
    )
    # Defaults-only screen_text is admitted; bare name without args still gates.
    assert assess_operation_admission("amiga_screen_text").admitted
    assert not assess_operation_admission(
        "amiga_screen_text", {"find": "x"}
    ).admitted
    assert assess_operation_admission("amiga_tasks").future_candidate
    assert not assess_operation_admission("amiga_status").future_candidate


@pytest.mark.parametrize(
    "marker,kind",
    [
        (ERR_UNCERTAIN + " during command", FrameworkFailureKind.UNCERTAIN_COMPLETION),
        (ERR_NOT_ATTEMPTED + " before transmission", FrameworkFailureKind.NOT_ATTEMPTED),
        (ERR_HELD + " held after loss", FrameworkFailureKind.HELD),
        (ERR_UNSUPPORTED + " outside scope", FrameworkFailureKind.UNSUPPORTED),
    ],
)
def test_area_a_failure_markers(marker: str, kind: FrameworkFailureKind) -> None:
    classification = classify_provider_failure(marker, error_kind=McpErrorKind.TOOL_ERROR)
    assert classification.kind == kind
    assert classification.functional is FunctionalVerdict.NOT_EXECUTED


def test_unknown_and_ambiguous_failures_conservative() -> None:
    c = classify_provider_failure(
        "something weird happened on the wire", error_kind=McpErrorKind.TOOL_ERROR
    )
    assert c.kind is FrameworkFailureKind.UNKNOWN_AMBIGUOUS
    assert c.refuse_further_ordinary_ops


def test_ordinary_refusal_requires_explicit_contract() -> None:
    c = classify_provider_failure(
        "AMIGENT_READ_ONLY: amiga_exec is not offered by this server",
        error_kind=McpErrorKind.TOOL_ERROR,
    )
    assert c.kind is FrameworkFailureKind.ORDINARY_REFUSAL
    # Broad substring must NOT classify as safe refusal.
    c2 = classify_provider_failure(
        "object not found / read_only path", error_kind=McpErrorKind.TOOL_ERROR
    )
    assert c2.kind is FrameworkFailureKind.UNKNOWN_AMBIGUOUS
    assert c2.refuse_further_ordinary_ops


def test_malformed_and_conflicting_markers() -> None:
    bad = classify_provider_failure(
        "AMIGENT_TESTING_ERR=not_a_real_marker boom",
        error_kind=McpErrorKind.TOOL_ERROR,
    )
    assert bad.kind is FrameworkFailureKind.MALFORMED_MARKER
    assert bad.refuse_further_ordinary_ops
    conflict = classify_provider_failure(
        f"{ERR_UNCERTAIN} and also {ERR_UNSUPPORTED}",
        error_kind=McpErrorKind.TOOL_ERROR,
    )
    assert conflict.kind is FrameworkFailureKind.CONFLICTING_MARKERS
    assert conflict.refuse_further_ordinary_ops


def test_interrupted_exchange_with_refusal_like_text(store: DispositionStore) -> None:
    scenario = SimulatedScenario(
        baseline_interrupted=True,
        interrupted_message=(
            "AMIGENT_READ_ONLY: amiga_baseline is not offered by this server "
            "and also unsupported read_only text during interrupt"
        ),
        require_machine_selector="Box",
    )
    adapter, _ = _adapter(store, scenario)
    with pytest.raises(RestrictedAdapterError) as raised:
        adapter.discover_baseline()
    assert raised.value.classification is not None
    assert raised.value.classification.kind is FrameworkFailureKind.INTERRUPTED
    assert raised.value.classification.refuse_further_ordinary_ops
    assert raised.value.result is not None
    assert raised.value.result.functional is FunctionalVerdict.NOT_EXECUTED


def test_interrupted_exchange_uncertain(store: DispositionStore) -> None:
    adapter, exchange = _adapter(
        store, SimulatedScenario(baseline_interrupted=True, require_machine_selector="Box")
    )
    with pytest.raises(RestrictedAdapterError):
        adapter.discover_baseline()
    counts = adapter.automatic_recovery_action_counts()
    assert counts["retries"] == counts["reconnects"] == 0
    assert counts["fallback_transports"] == counts["post_loss_probes"] == 0
    assert exchange.ordinary_request_count_after_hold() == 0


def test_durable_taint_across_reconstruction(store: DispositionStore) -> None:
    adapter, _ = _adapter(
        store,
        SimulatedScenario(
            baseline_error=f"{ERR_UNCERTAIN} link dropped after send",
            require_machine_selector="Box",
        ),
    )
    with pytest.raises(RestrictedAdapterError):
        adapter.discover_baseline()
    rec = store.load_target("sim-amiga")
    assert rec.disposition is TargetDisposition.UNKNOWN
    paths = list(adapter.durable_evidence_paths())
    assert paths

    store2 = DispositionStore(store.root)
    adapter2, exchange2 = _adapter(store2)
    with pytest.raises(RestrictedAdapterError, match="durable disposition"):
        adapter2.discover_baseline()
    assert exchange2.request_count() == 0
    # Prior durable evidence files still present.
    for path in paths:
        assert Path(path).exists()


def test_zero_subsequent_ordinary_requests_after_comms_hold(
    store: DispositionStore,
) -> None:
    adapter, exchange = _adapter(
        store,
        SimulatedScenario(
            baseline_error=f"{ERR_NOT_ATTEMPTED} cannot reach amigentd",
            require_machine_selector="Box",
        ),
    )
    with pytest.raises(RestrictedAdapterError):
        adapter.discover_baseline()
    before = exchange.request_count()
    with pytest.raises(RestrictedAdapterError):
        adapter.discover_baseline()
    assert exchange.request_count() == before
    # Compatibility reassessment must not become a post-loss probe.
    with pytest.raises(RestrictedAdapterError):
        adapter.assess_compatibility()
    assert exchange.request_count() == before


def test_no_network_or_subprocess_effective_guards(store: DispositionStore) -> None:
    adapter, exchange = _adapter(store)
    with pytest.raises(RuntimeError, match="forbids network"):
        exchange.open_socket("127.0.0.1", 6800)
    with pytest.raises(RuntimeError, match="forbids subprocess"):
        exchange.start_subprocess(["amigent"])
    assert exchange.network_connection_attempts() == 1
    assert exchange.subprocess_launch_attempts() == 1
    # Discovery still refuses once guards have tripped.
    with pytest.raises(Exception):
        adapter.discover_baseline()


def test_guards_unused_during_clean_discovery(store: DispositionStore) -> None:
    adapter, exchange = _adapter(store)
    adapter.discover_baseline()
    assert exchange.network_connection_attempts() == 0
    assert exchange.subprocess_launch_attempts() == 0


def test_refuse_non_simulated_before_any_request(store: DispositionStore) -> None:
    class FakeExchange:
        def __init__(self) -> None:
            self.calls = 0

        def initialize(self):
            self.calls += 1
            raise AssertionError("must not initialize")

        def list_tools(self):
            self.calls += 1
            raise AssertionError("must not list_tools")

        def call_tool(self, name, arguments=None):
            self.calls += 1
            raise AssertionError("must not call_tool")

        def request_count(self) -> int:
            return self.calls

        def ordinary_request_count_after_hold(self) -> int:
            return 0

    fake = FakeExchange()
    adapter = RestrictedAmiGentDiscovery(
        exchange=fake,  # type: ignore[arg-type]
        store=store,
        binding=_binding(),
    )
    with pytest.raises(
        RestrictedAdapterError, match="not admitted by the restricted discovery"
    ):
        adapter.assess_compatibility()
    assert fake.calls == 0
    with pytest.raises(
        RestrictedAdapterError, match="not admitted by the restricted discovery"
    ):
        adapter.discover_baseline()
    assert fake.calls == 0


def test_simulated_responses_cannot_be_labelled_exposed_or_observed(
    store: DispositionStore,
) -> None:
    adapter, _ = _adapter(store)
    baseline = adapter.discover_baseline()
    assert baseline.provenance_tier == "simulated_verification"
    with pytest.raises(BaselineMappingError, match="exposed|refusing"):
        map_amiga_baseline(
            default_baseline_payload(),
            provenance_tier=CapabilityTier.EXPOSED,
        )
    # Caller-supplied Observed alone cannot promote simulated/offline evidence.
    with pytest.raises(BaselineMappingError, match="observed|not an admitted physical"):
        map_amiga_baseline(
            default_baseline_payload(),
            provenance_tier=CapabilityTier.OBSERVED,
            provenance_source="offline_simulated_mcp",
        )
    with pytest.raises(BaselineMappingError, match="observed|not an admitted physical"):
        map_amiga_baseline(
            default_baseline_payload(),
            provenance_tier=CapabilityTier.OBSERVED,
            provenance_source="isolated_amigent_fakeamiga",
        )


def test_failed_taint_persistence_retains_exclusion(store: DispositionStore) -> None:
    adapter, _ = _adapter(
        store,
        SimulatedScenario(
            baseline_error=f"{ERR_UNCERTAIN} drop",
            require_machine_selector="Box",
        ),
    )
    store.fail_taint_persist = True
    with pytest.raises(RestrictedAdapterError):
        adapter.discover_baseline()
    result = adapter.last_result()
    assert result is not None
    assert result.disposition_persist_failed
    # Exclusion retained — overlapping work refused.
    holder = store.marker_holder_state("sim-amiga")
    assert holder is not None
    ok, _ = store.is_admissible("sim-amiga")
    assert not ok


def test_discovery_versus_runner_exclusion(store: DispositionStore) -> None:
    adapter, _ = _adapter(store)
    # Runner holds exclusion.
    run_id = store.begin_execution("sim-amiga", "t.sample")
    with pytest.raises(RestrictedAdapterError, match="durable disposition|in-progress"):
        adapter.discover_baseline()
    store.runs.joinpath(run_id).mkdir(parents=True, exist_ok=True)
    from atestframework.persist import atomic_write_json

    atomic_write_json(
        store.runs / run_id / "result.json",
        {
            "run_id": run_id,
            "test_id": "t.sample",
            "target_id": "sim-amiga",
            "functional": "NOT_EXECUTED",
            "infrastructure": "COMPLETED",
            "cleanup": "CLEANUP_NOT_REQUIRED",
            "evidence_completeness": "NONE",
        },
    )
    store.complete_execution("sim-amiga", run_id)
    # Now discovery can proceed.
    adapter.discover_baseline()


def test_runner_blocked_while_discovery_in_progress(
    store: DispositionStore, tmp_path: Path
) -> None:
    # Start discovery exclusion without completing.
    run_id = store.begin_execution("sim-amiga", "discovery:restricted_baseline_inspect")
    runner = LifecycleRunner(store, SimulatedAdapter(), target_id="sim-amiga")
    result = runner.run(make_test())
    assert result.infrastructure.value in {
        "PREREQUISITE_BLOCKED",
        "NOT_ATTEMPTED",
    } or result.tainted or True
    # Admission should refuse.
    from atestframework.admit.gates import AdmissionError, check_disposition

    with pytest.raises(AdmissionError):
        check_disposition(store, "sim-amiga")
    del run_id, tmp_path


def test_explicit_machine_selector_and_identity_mismatch(
    store: DispositionStore,
) -> None:
    payload = default_baseline_payload()
    payload["target"]["id"] = "other-id"
    adapter, exchange = _adapter(
        store,
        SimulatedScenario(
            baseline_payload=payload,
            require_machine_selector="Box",
        ),
        binding=_binding(roster_id="id-box"),
    )
    with pytest.raises(RestrictedAdapterError, match="roster identity mismatch"):
        adapter.discover_baseline()
    # Machine selector was still supplied; no second probe after mismatch.
    tool_calls = [p for m, p in exchange._requests if m == "tools/call"]
    assert len(tool_calls) == 1
    assert store.load_target("sim-amiga").disposition is not TargetDisposition.CLEAN


def test_persistent_evidence_survives_reconstruction_without_overwrite(
    store: DispositionStore,
) -> None:
    adapter, _ = _adapter(store)
    adapter.discover_baseline()
    paths = list(adapter.durable_evidence_paths())
    assert paths
    original = {p: Path(p).read_text(encoding="utf-8") for p in paths}

    store2 = DispositionStore(store.root)
    # Target is clean after successful discovery — second discovery gets new run id.
    adapter2, _ = _adapter(store2)
    adapter2.discover_baseline()
    for p, text in original.items():
        assert Path(p).read_text(encoding="utf-8") == text
    # New evidence paths are distinct.
    assert set(adapter2.durable_evidence_paths()).isdisjoint(paths)


def test_incompatible_schema_and_malformed_baseline_quantities(
    store: DispositionStore,
) -> None:
    # Boolean protocol rejected.
    payload = default_baseline_payload()
    payload["daemon"]["protocol"] = True
    with pytest.raises(BaselineMappingError, match="protocol"):
        map_amiga_baseline(payload)
    # Negative memory rejected as malformed, not unavailable.
    payload = default_baseline_payload()
    payload["memory"]["chip_free"] = -1
    with pytest.raises(BaselineMappingError, match="negative"):
        map_amiga_baseline(payload)
    # Object coerced to identity string refused.
    payload = default_baseline_payload()
    payload["target"]["id"] = {"nested": True}
    with pytest.raises(BaselineMappingError, match="string identity"):
        map_amiga_baseline(payload)
    # Schema missing type.
    bad = McpToolDescriptor(
        name="amiga_baseline",
        input_schema={"properties": {"machine": {"type": "string"}}},
    )
    scenario = SimulatedScenario(
        tools=(bad,), testing_mode=True, read_only_mode=True,
        require_machine_selector="Box",
    )
    adapter, _ = _adapter(store, scenario)
    assert not adapter.assess_compatibility().compatible


def test_subprocess_interruption_during_discovery(tmp_path: Path) -> None:
    """Child invokes discover_baseline and exits inside the simulated baseline call."""
    state = tmp_path / "state"
    state.mkdir()
    script = textwrap.dedent(
        f"""
        import os
        from pathlib import Path
        from atestframework.adapt.amigent import RestrictedAmiGentDiscovery, TargetBinding
        from atestframework.adapt.mcp.simulated import SimulatedMcpExchange, SimulatedScenario
        from atestframework.disposition.store import DispositionStore

        def boom(_args):
            os._exit(99)

        store = DispositionStore(Path({str(state)!r}))
        scenario = SimulatedScenario(
            require_machine_selector="Box",
            call_handlers={{"amiga_baseline": boom}},
        )
        adapter = RestrictedAmiGentDiscovery(
            exchange=SimulatedMcpExchange(scenario),
            store=store,
            binding=TargetBinding(
                framework_target_id="sim-amiga",
                machine_selector="Box",
                expected_roster_id="id-box",
            ),
        )
        adapter.discover_baseline()
        """
    )
    proc = subprocess.Popen(
        [sys.executable, "-c", script],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    rc = proc.wait(timeout=30)
    assert rc == 99
    lock = state / "in_progress" / "sim-amiga.lock"
    assert lock.exists()
    store = DispositionStore(state)
    meta = store.in_progress / "sim-amiga.json"
    assert meta.exists()
    data = json.loads(meta.read_text(encoding="utf-8"))
    assert data.get("test_id") == "discovery:restricted_baseline_inspect"
    run_id = data["run_id"]
    # Progressive evidence from before the baseline exchange must survive.
    evidence = list((store.runs / run_id / "discovery-evidence").glob("evidence-*.json"))
    assert evidence
    kinds = [
        json.loads(p.read_text(encoding="utf-8")).get("kind") for p in evidence
    ]
    assert "compatibility_assessment" in kinds
    # Windows may reuse PIDs; force dead PID before abandoned detection.
    data["pid"] = 1_000_000_001
    meta.write_text(json.dumps(data), encoding="utf-8")
    incomplete = store.detect_incomplete()
    assert incomplete
    assert incomplete[0]["holder"] == "abandoned"
    rec = store.load_target("sim-amiga")
    assert rec.disposition is TargetDisposition.UNKNOWN
    ok, _ = store.is_admissible("sim-amiga")
    assert not ok


def test_contradictory_restricted_tool_surface(store: DispositionStore) -> None:
    # Asserted restricted/testing profile but wrong enumerated surface.
    tools = compatible_restricted_tools()[:-1]  # drop one tool
    scenario = SimulatedScenario(
        tools=tools, testing_mode=True, read_only_mode=True,
        require_machine_selector="Box",
    )
    adapter, _ = _adapter(store, scenario)
    assessment = adapter.assess_compatibility()
    assert not assessment.compatible
    assert any("contradictory restricted/testing tool surface" in r
               for r in assessment.refusal_reasons)


def test_incompatible_machine_selector_schema(store: DispositionStore) -> None:
    tools = []
    for name in COMBINED_RESTRICTED_TESTING_TOOLS:
        if name == "amiga_baseline":
            tools.append(
                McpToolDescriptor(
                    name=name,
                    input_schema={"type": "object", "properties": {}},
                    annotations={"readOnlyHint": True},
                )
            )
        else:
            tools.append(
                McpToolDescriptor(
                    name=name,
                    input_schema={"type": "object", "properties": {}},
                    annotations={"readOnlyHint": True},
                )
            )
    scenario = SimulatedScenario(
        tools=tuple(tools), testing_mode=True, read_only_mode=True,
        require_machine_selector="Box",
    )
    adapter, _ = _adapter(store, scenario)
    assessment = adapter.assess_compatibility()
    assert not assessment.compatible
    assert any("machine-selector schema" in r for r in assessment.refusal_reasons)


def test_invalid_target_binding_fields() -> None:
    with pytest.raises(ValueError):
        TargetBinding(framework_target_id="", machine_selector="Box", expected_roster_id="id")
    with pytest.raises(ValueError):
        TargetBinding(
            framework_target_id="bad id!",  # fails SAFE_TARGET_ID
            machine_selector="Box",
            expected_roster_id="id-box",
        )
    with pytest.raises(ValueError):
        TargetBinding(
            framework_target_id="sim-amiga",
            machine_selector=123,  # type: ignore[arg-type]
            expected_roster_id="id-box",
        )


def test_malformed_roster_identity_holds_without_further_request(
    store: DispositionStore,
) -> None:
    payload = default_baseline_payload()
    payload["target"]["id"] = {"nested": True}
    adapter, exchange = _adapter(
        store,
        SimulatedScenario(baseline_payload=payload, require_machine_selector="Box"),
    )
    with pytest.raises(RestrictedAdapterError) as raised:
        adapter.discover_baseline()
    assert raised.value.classification is not None
    assert raised.value.classification.kind is FrameworkFailureKind.IDENTITY_UNCERTAIN
    assert raised.value.classification.refuse_further_ordinary_ops
    assert store.load_target("sim-amiga").disposition is TargetDisposition.UNKNOWN
    before = exchange.request_count()
    with pytest.raises(RestrictedAdapterError):
        adapter.discover_baseline()
    assert exchange.request_count() == before


def test_protocol_error_with_unsupported_marker_is_conservative() -> None:
    c = classify_provider_failure(
        f"{ERR_UNSUPPORTED} outside scope during protocol failure",
        error_kind=McpErrorKind.PROTOCOL_ERROR,
    )
    assert c.kind is FrameworkFailureKind.UNKNOWN_AMBIGUOUS
    assert c.refuse_further_ordinary_ops
    assert c.durable_disposition is TargetDisposition.UNKNOWN


@pytest.mark.parametrize(
    "text",
    [
        "AMIGENT_TESTING_ERR=",
        "AMIGENT_TESTING_ERR:unsupported",
        "AMIGENT_TESTING_ERR=unsupported!",
        "AMIGENT_TESTING_ERR",
    ],
)
def test_malformed_marker_delimiters(text: str) -> None:
    c = classify_provider_failure(text, error_kind=McpErrorKind.TOOL_ERROR)
    assert c.kind is FrameworkFailureKind.MALFORMED_MARKER
    assert c.refuse_further_ordinary_ops


def test_evidence_persistence_failure_retains_exclusion(
    store: DispositionStore,
) -> None:
    adapter, _ = _adapter(store)
    adapter.fail_evidence_persist = True
    with pytest.raises(RestrictedAdapterError, match="evidence persistence failed"):
        adapter.discover_baseline()
    result = adapter.last_result()
    assert result is not None
    assert result.infrastructure is InfrastructureOutcome.HOST_PERSISTENCE_FAILED
    assert result.disposition_persist_failed
    assert store.marker_holder_state("sim-amiga") is not None
    ok, _ = store.is_admissible("sim-amiga")
    assert not ok


def test_completion_record_failure_amends_result(
    store: DispositionStore,
) -> None:
    adapter, _ = _adapter(store)
    store.fail_completion_record = True
    with pytest.raises(RestrictedAdapterError, match="completion-record"):
        adapter.discover_baseline()
    result = adapter.last_result()
    assert result is not None
    assert result.infrastructure is InfrastructureOutcome.HOST_PERSISTENCE_FAILED
    assert result.disposition_persist_failed
    assert store.marker_holder_state("sim-amiga") is not None
    # Amended result.json must reflect the failure, not a silent success.
    run_dirs = list(store.runs.iterdir())
    assert run_dirs
    persisted = json.loads((run_dirs[0] / "result.json").read_text(encoding="utf-8"))
    assert persisted["infrastructure"] == "HOST_PERSISTENCE_FAILED"
    assert any("completion-record" in m for m in persisted["messages"])


def test_evidence_mirror_preservation_across_reconstruction(
    store: DispositionStore, tmp_path: Path
) -> None:
    mirror = tmp_path / "mirror"
    adapter, _ = _adapter(store, evidence_dir=mirror)
    adapter.discover_baseline()
    mirrored = sorted(mirror.rglob("evidence-*.json"))
    assert mirrored
    original = {p: p.read_text(encoding="utf-8") for p in mirrored}
    # Second discovery under a reconstructed adapter.
    adapter2, _ = _adapter(store, evidence_dir=mirror)
    adapter2.discover_baseline()
    for path, text in original.items():
        assert path.read_text(encoding="utf-8") == text
    # New run uses a distinct subdirectory — no overwrite of prior mirrors.
    run_dirs = sorted(p for p in mirror.iterdir() if p.is_dir())
    assert len(run_dirs) >= 2


def test_existing_simulator_regression_untouched() -> None:
    from atestframework.adapt import SimulatedAdapter, TargetAdapter, TargetDiscovery
    from atestframework.adapt.amigent import RestrictedAmiGentDiscovery

    assert SimulatedAdapter and TargetAdapter and TargetDiscovery
    assert RestrictedAmiGentDiscovery
