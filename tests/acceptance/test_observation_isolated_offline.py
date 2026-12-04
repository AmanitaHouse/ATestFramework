"""Offline acceptance for IsolatedAmigentObservationAdapter (SimulatedMcpExchange)."""

from __future__ import annotations

import json
import traceback
from pathlib import Path

import pytest

from atestframework.adapt.amigent.binding import TargetBinding
from atestframework.adapt.amigent.lifecycle_adapter import IsolatedAmigentObservationAdapter
from atestframework.adapt.amigent.lifecycle_bridge import LifecycleBridgeError
from atestframework.adapt.amigent.observation_privacy import (
    OBSERVATION_PROVIDER_ERROR_CANARY,
    OBSERVATION_SENSITIVE_CANARY,
    contains_observation_canary,
)
from atestframework.adapt.errors import (
    BaselineError,
    ClassifiedLifecycleError,
    CommunicationsError,
)
from atestframework.adapt.mcp.exchange import McpError, McpErrorKind
from atestframework.adapt.mcp.failure_contract import (
    MARKER_HELD,
    MARKER_NOT_ATTEMPTED,
    MARKER_UNCERTAIN,
    MARKER_UNSUPPORTED,
)
from atestframework.adapt.mcp.simulated import (
    McpToolDescriptor,
    SimulatedMcpExchange,
    SimulatedScenario,
    default_baseline_payload,
)
from atestframework.adapt.observation import (
    ISOLATED_FAKEAMIGA_PROVENANCE_SOURCE,
    OFFLINE_MCP_PROVENANCE_SOURCE,
    ObservationError,
)
from atestframework.adapt.simulated import SimulatedAdapter
from atestframework.disposition.store import DispositionStore, TargetDisposition
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.model.load import load_test_definition, load_test_file
from atestframework.orchestrate.queue import QueueState, SequentialQueue
from atestframework.results.types import (
    CleanupDisposition,
    FunctionalVerdict,
    InfrastructureOutcome,
)
from atestframework.validate import ValidationError

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE_RAM = ROOT / "examples" / "tests" / "observe_directory_listing_ram_pass.json"

CANARY_ENTRY = "CANARY_ENTRY_NAME_SECRET"
CANARY_LISTING = "CANARY_RAW_LISTING_SECRET"


def _binding(**overrides) -> TargetBinding:
    base = dict(
        framework_target_id="sim-target",
        machine_selector="Box",
        expected_roster_id="id-box",
    )
    base.update(overrides)
    return TargetBinding(**base)


def _observe_def(**overrides):
    base = {
        "id": "t.observe.isolated",
        "description": "offline isolated observation",
        "environment": "cli_without_workbench",
        "required_capabilities": ["obs.directory_listing", "sim.baseline"],
        "resources": {"min_free_bytes": 0, "max_scratch_bytes": 0},
        "safety": {"write_scope": "none"},
        "prepare": [],
        "execute": [
            {
                "op": "observe_directory_listing",
                "path": "RAM:",
                "recursive": False,
            }
        ],
        "assertions": [
            {"kind": "observation_path_equals", "value": "RAM:"},
            {"kind": "observation_recursive_equals", "value": False},
            {"kind": "observation_empty_directory_equals", "value": False},
            {"kind": "observation_entry_count_equals", "value": 1},
        ],
        "evidence": [
            {"kind": "directory_listing_observation"},
            {"kind": "baseline"},
        ],
        "cleanup": [],
        "cleanup_verify": [],
    }
    base.update(overrides)
    return load_test_definition(base)


def _adapter(store: DispositionStore, scenario: SimulatedScenario | None = None, **bind_kw):
    scen = scenario or SimulatedScenario(
        require_machine_selector="Box",
        list_payload="DIR          0 2026-11-02 10:00:00 T",
    )
    return IsolatedAmigentObservationAdapter(
        exchange=SimulatedMcpExchange(scen),
        binding=_binding(**bind_kw),
    )


def _load_evidence(store: DispositionStore, run_id: str) -> dict[str, dict]:
    evid = store.runs / run_id / "evidence"
    out = {}
    for path in evid.glob("*.json"):
        out[path.name] = json.loads(path.read_text(encoding="utf-8"))
    return out


def _blob(evidence: dict[str, dict]) -> str:
    return json.dumps(evidence, sort_keys=True)


def test_ram_example_passes_on_simulated_adapter(store):
    defn = load_test_file(EXAMPLE_RAM)
    result = LifecycleRunner(store, SimulatedAdapter()).run(defn)
    assert result.functional == FunctionalVerdict.PASS
    assert result.infrastructure == InfrastructureOutcome.COMPLETED
    evid = _load_evidence(store, result.run_id)
    obs = evid["05_directory_listing_observation.json"]["payload"]
    assert obs["path"] == "RAM:"
    assert obs["entry_count"] == 1
    assert obs["provenance_source"] == "simulated_adapter"


def test_offline_provider_pass_and_provenance(store):
    adapter = _adapter(store)
    result = LifecycleRunner(store, adapter, target_id=adapter.framework_target_id).run(
        _observe_def()
    )
    assert result.functional == FunctionalVerdict.PASS
    assert result.infrastructure == InfrastructureOutcome.COMPLETED
    assert result.cleanup == CleanupDisposition.CLEANUP_NOT_REQUIRED
    evid = _load_evidence(store, result.run_id)
    obs = evid["05_directory_listing_observation.json"]["payload"]
    assert obs["provenance_source"] == OFFLINE_MCP_PROVENANCE_SOURCE
    assert obs["provenance_tier"] == "simulated_verification"
    assert obs["entry_count"] == 1
    assert set(evid["05_execute.json"]["payload"]) == {
        "phase",
        "operation",
        "observation",
    }
    assert adapter.ops.tool_calls == ["amiga_baseline", "amiga_list"]
    assert adapter.ops.tool_call_args == [
        {"machine": "Box"},
        {"machine": "Box", "path": "RAM:", "recursive": False},
    ]
    blob = _blob(evid)
    assert '"entry_names"' not in blob
    assert '"formatted_listing"' not in blob
    assert '"raw_listing"' not in blob


def test_functional_fail_against_valid_observation(store):
    adapter = _adapter(store)
    result = LifecycleRunner(store, adapter, target_id=adapter.framework_target_id).run(
        _observe_def(
            assertions=[{"kind": "observation_entry_count_equals", "value": 99}]
        )
    )
    assert result.functional == FunctionalVerdict.FAIL
    assert result.infrastructure == InfrastructureOutcome.COMPLETED
    evid = _load_evidence(store, result.run_id)
    assert evid["05_directory_listing_observation.json"]["payload"]["entry_count"] == 1


def test_empty_listing(store):
    adapter = _adapter(
        store,
        SimulatedScenario(require_machine_selector="Box", list_payload=""),
    )
    result = LifecycleRunner(store, adapter, target_id=adapter.framework_target_id).run(
        _observe_def(
            assertions=[
                {"kind": "observation_empty_directory_equals", "value": True},
                {"kind": "observation_entry_count_equals", "value": 0},
            ]
        )
    )
    assert result.functional == FunctionalVerdict.PASS
    obs = _load_evidence(store, result.run_id)["05_directory_listing_observation.json"][
        "payload"
    ]
    assert obs["empty_directory"] is True
    assert obs["entry_count"] == 0


def test_malformed_unparsed_integrity(store):
    adapter = _adapter(
        store,
        SimulatedScenario(
            require_machine_selector="Box",
            list_payload="NOT A VALID LISTING LINE",
        ),
    )
    result = LifecycleRunner(store, adapter, target_id=adapter.framework_target_id).run(
        _observe_def()
    )
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert result.infrastructure == InfrastructureOutcome.SETUP_FAILED
    assert result.tainted
    assert any("observation_host_processing_failed" in m for m in result.messages)
    assert store.load_target("sim-target").disposition != TargetDisposition.CLEAN


def test_comms_loss_hold_blocks_further_requests(store):
    scen = SimulatedScenario(
        require_machine_selector="Box",
        list_payload="DIR          0 2026-11-02 10:00:00 T",
        baseline_interrupted=True,
    )
    adapter = IsolatedAmigentObservationAdapter(
        exchange=SimulatedMcpExchange(scen),
        binding=_binding(),
    )
    result = LifecycleRunner(store, adapter, target_id=adapter.framework_target_id).run(
        _observe_def()
    )
    assert result.tainted or result.infrastructure in {
        InfrastructureOutcome.COMMUNICATIONS_LOST,
        InfrastructureOutcome.INTERRUPTED,
    }
    joined = " ".join(result.messages)
    assert OBSERVATION_PROVIDER_ERROR_CANARY not in joined
    assert "AMIGENT_TESTING_ERR" not in joined
    # Hold must refuse further provider ops.
    before = adapter.exchange.request_count()
    with pytest.raises(Exception, match="observation_held|hold|communications"):
        adapter.ops.observe_ram_list()
    assert adapter.ops.ordinary_requests_after_hold >= 1
    assert adapter.exchange.request_count() == before


def test_stage5_persist_failure_and_queue_suspend(state_dir):
    store = DispositionStore(state_dir)
    adapter = _adapter(store)
    adapter.transfer_fail_after = 3  # baseline, prepare, execute; obs fails
    result = LifecycleRunner(store, adapter, target_id=adapter.framework_target_id).run(
        _observe_def()
    )
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert result.infrastructure in {
        InfrastructureOutcome.EVIDENCE_TRANSFER_FAILED,
        InfrastructureOutcome.HOST_PERSISTENCE_FAILED,
    }
    assert result.tainted
    assert store.load_target("sim-target").disposition != TargetDisposition.CLEAN
    q = SequentialQueue(store, SimulatedAdapter())
    q.enqueue(_observe_def(id="pending"))
    assert q.run() == []
    assert q.state == QueueState.SUSPENDED


def test_privacy_canaries_absent_from_evidence(store):
    adapter = _adapter(
        store,
        SimulatedScenario(
            require_machine_selector="Box",
            list_payload=f"DIR          0 2026-11-02 10:00:00 {CANARY_ENTRY}\n{CANARY_LISTING}",
        ),
    )
    # Unparsed extra line → integrity failure; still check no canary leak.
    result = LifecycleRunner(store, adapter, target_id=adapter.framework_target_id).run(
        _observe_def()
    )
    evid = _load_evidence(store, result.run_id)
    blob = _blob(evid)
    assert CANARY_ENTRY not in blob
    assert CANARY_LISTING not in blob
    assert not contains_observation_canary(evid)
    assert not contains_observation_canary(result.messages)


def test_refuse_wrong_path_at_validation():
    with pytest.raises(ValidationError):
        _observe_def(
            execute=[
                {
                    "op": "observe_directory_listing",
                    "path": "SYS:",
                    "recursive": False,
                }
            ]
        )


def test_refuse_recursive_at_validation():
    with pytest.raises(ValidationError, match="recursive"):
        _observe_def(
            execute=[
                {
                    "op": "observe_directory_listing",
                    "path": "RAM:",
                    "recursive": True,
                }
            ]
        )


def test_refuse_mutating_prepare_on_observation_test():
    with pytest.raises(ValidationError):
        _observe_def(
            prepare=[{"op": "mkdir", "path": "RAM:atest/x/"}],
            safety={"write_scope": "none"},
        )


def test_refuse_list_before_baseline_sequence(store):
    adapter = _adapter(store)
    with pytest.raises(Exception, match="baseline"):
        adapter.ops.observe_ram_list()


def test_example_json_loads():
    defn = load_test_file(EXAMPLE_RAM)
    assert defn.execute[0].args["path"] == "RAM:"


def test_isolated_source_constant_distinct():
    assert OFFLINE_MCP_PROVENANCE_SOURCE != ISOLATED_FAKEAMIGA_PROVENANCE_SOURCE
    assert OFFLINE_MCP_PROVENANCE_SOURCE != "simulated_adapter"


def test_mismatched_roster_identity_stops_before_list(store):
    payload = default_baseline_payload()
    payload["target"]["id"] = "wrong-roster"
    adapter = _adapter(
        store,
        SimulatedScenario(
            require_machine_selector="Box",
            baseline_payload=payload,
            list_payload="DIR          0 2026-11-02 10:00:00 T",
        ),
    )
    result = LifecycleRunner(store, adapter, target_id=adapter.framework_target_id).run(
        _observe_def()
    )
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert result.infrastructure == InfrastructureOutcome.SETUP_FAILED
    assert result.tainted
    assert any("observation_identity_uncertain" in m for m in result.messages)
    assert "AMIGENT_TESTING_ERR" not in " ".join(result.messages)
    assert adapter.ops.tool_calls == ["amiga_baseline"]
    assert adapter.ops._list_allowance == 1  # list never consumed
    assert store.load_target("sim-target").disposition != TargetDisposition.CLEAN
    with pytest.raises(CommunicationsError, match="observation_held"):
        adapter.ops.observe_ram_list()
    # Reconstructed ordinary path must remain refused (queue suspend).
    q = SequentialQueue(store, SimulatedAdapter())
    q.enqueue(_observe_def(id="after-identity-hold"))
    assert q.run() == []
    assert q.state == QueueState.SUSPENDED


def test_wrong_framework_target_binding_blocked(store):
    adapter = _adapter(store)
    result = LifecycleRunner(store, adapter, target_id="other-target").run(_observe_def())
    assert result.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert adapter.contact_count == 0
    assert adapter.ops.tool_calls == []


def test_refuse_workspace_path_at_adapter_scope(store):
    """RAM:atest/... may pass host validation but isolated adapter refuses it."""
    defn = _observe_def(
        execute=[
            {
                "op": "observe_directory_listing",
                "path": "RAM:atest/fixture/",
                "recursive": False,
            }
        ],
        assertions=[{"kind": "observation_path_equals", "value": "RAM:atest/fixture/"}],
    )
    adapter = _adapter(store)
    result = LifecycleRunner(store, adapter, target_id=adapter.framework_target_id).run(
        defn
    )
    assert result.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert adapter.contact_count == 0
    assert "path=RAM:" in " ".join(result.messages) or "RAM:atest" in " ".join(
        result.messages
    )


def test_incompatible_assessment_cached_no_bypass(store):
    tools = (
        McpToolDescriptor(name="amiga_list", input_schema={"type": "object"}),
    )
    scen = SimulatedScenario(
        require_machine_selector="Box",
        tools=tools,
        testing_mode=True,
        read_only_mode=True,
    )
    exchange = SimulatedMcpExchange(scen)
    adapter = IsolatedAmigentObservationAdapter(
        exchange=exchange,
        binding=_binding(),
    )
    with pytest.raises(BaselineError, match="compatibility|incompatible|cached"):
        adapter.capture_baseline()
    requests_after_first = exchange.request_count()
    assert adapter.ops._compatibility is not None
    assert adapter.ops._compatibility.compatible is False
    with pytest.raises(BaselineError, match="cached|compatibility|incompatible"):
        adapter.capture_baseline()
    # Second attempt must not re-contact the provider for tools/list.
    assert exchange.request_count() == requests_after_first


def test_consumed_baseline_allowance_not_reusable(store):
    scen = SimulatedScenario(
        require_machine_selector="Box",
        baseline_error=(
            f"{MARKER_UNSUPPORTED} AMIGENT_TESTING: amiga_baseline is outside "
            "the testing-compatible server scope"
        ),
        baseline_error_kind=McpErrorKind.TOOL_ERROR,
    )
    adapter = _adapter(store, scen)
    with pytest.raises(
        (BaselineError, CommunicationsError, LifecycleBridgeError, ClassifiedLifecycleError)
    ):
        adapter.ops.capture_baseline()
    assert adapter.ops._baseline_allowance == 0
    with pytest.raises(LifecycleBridgeError, match="already consumed"):
        adapter.ops.capture_baseline()


def test_refuse_previously_consumed_simulated_session(store):
    scen = SimulatedScenario(
        require_machine_selector="Box",
        list_payload="DIR          0 2026-11-02 10:00:00 T",
    )
    exchange = SimulatedMcpExchange(scen)
    exchange.initialize()
    with pytest.raises(LifecycleBridgeError, match="previously consumed"):
        IsolatedAmigentObservationAdapter(exchange=exchange, binding=_binding())


def test_refuse_rebinding_same_exchange(store):
    adapter = _adapter(store)
    with pytest.raises(LifecycleBridgeError, match="already bound"):
        IsolatedAmigentObservationAdapter(
            exchange=adapter.exchange, binding=_binding()
        )


def test_post_dir_communications_loss_rehearsal(store):
    def _list_interrupt(_args):
        raise McpError(
            f"{MARKER_UNCERTAIN} {OBSERVATION_PROVIDER_ERROR_CANARY} mid-list",
            interrupted=True,
            error_kind=McpErrorKind.INTERRUPTED,
        )

    scen = SimulatedScenario(
        require_machine_selector="Box",
        list_payload="DIR          0 2026-11-02 10:00:00 T",
        call_handlers={"amiga_list": _list_interrupt},
    )
    adapter = _adapter(store, scen)
    result = LifecycleRunner(store, adapter, target_id=adapter.framework_target_id).run(
        _observe_def()
    )
    assert result.tainted
    assert result.infrastructure in {
        InfrastructureOutcome.COMMUNICATIONS_LOST,
        InfrastructureOutcome.INTERRUPTED,
    }
    assert adapter.ops.tool_calls == ["amiga_baseline", "amiga_list"]
    assert OBSERVATION_PROVIDER_ERROR_CANARY not in " ".join(result.messages)
    assert any("observation_" in m for m in result.messages)
    before = adapter.exchange.request_count()
    with pytest.raises(CommunicationsError, match="observation_held"):
        adapter.ops.observe_ram_list()
    assert adapter.exchange.request_count() == before
    q = SequentialQueue(store, SimulatedAdapter())
    q.enqueue(_observe_def(id="after-loss"))
    assert q.run() == []
    assert q.state == QueueState.SUSPENDED


@pytest.mark.parametrize(
    "marker,kind,category_substr",
    [
        (MARKER_HELD, McpErrorKind.TOOL_ERROR, "observation_held"),
        (MARKER_UNCERTAIN, McpErrorKind.TOOL_ERROR, "observation_uncertain_completion"),
        (MARKER_NOT_ATTEMPTED, McpErrorKind.TOOL_ERROR, "observation_not_attempted"),
        (
            "AMIGENT_TESTING_ERR=held AMIGENT_TESTING_ERR=uncertain_completion",
            McpErrorKind.TOOL_ERROR,
            "observation_conflicting_markers",
        ),
        (
            "AMIGENT_TESTING_ERR=held!",
            McpErrorKind.TOOL_ERROR,
            "observation_malformed_or_ambiguous",
        ),
        (
            f"AMIGENT_READ_ONLY: amiga_exec is not offered by this server",
            McpErrorKind.TOOL_ERROR,
            "observation_ordinary_refusal",
        ),
    ],
)
def test_failure_matrix_public_categories(store, marker, kind, category_substr):
    def _list_fail(_args):
        # Ordinary refusal marker must match the exact READ_ONLY grammar.
        text = (
            marker
            if category_substr == "observation_ordinary_refusal"
            else f"{marker} {OBSERVATION_PROVIDER_ERROR_CANARY}"
        )
        raise McpError(text, error_kind=kind)

    scen = SimulatedScenario(
        require_machine_selector="Box",
        call_handlers={"amiga_list": _list_fail},
    )
    adapter = _adapter(store, scen)
    result = LifecycleRunner(store, adapter, target_id=adapter.framework_target_id).run(
        _observe_def()
    )
    joined = " ".join(result.messages)
    assert category_substr in joined
    assert OBSERVATION_PROVIDER_ERROR_CANARY not in joined
    assert "AMIGENT_TESTING_ERR" not in joined


def test_adversarial_traceback_redacts_provider_text(store):
    def _list_fail(_args):
        raise McpError(
            f"{MARKER_HELD} secret={OBSERVATION_PROVIDER_ERROR_CANARY} "
            f"listing={OBSERVATION_SENSITIVE_CANARY}",
            error_kind=McpErrorKind.TOOL_ERROR,
        )

    scen = SimulatedScenario(
        require_machine_selector="Box",
        call_handlers={"amiga_list": _list_fail},
    )
    adapter = _adapter(store, scen)
    try:
        adapter.ops.capture_baseline()
        adapter.ops.observe_ram_list()
        raise AssertionError("expected failure")
    except ClassifiedLifecycleError as exc:
        rendered = "".join(
            traceback.format_exception(type(exc), exc, exc.__traceback__)
        )
        assert OBSERVATION_PROVIDER_ERROR_CANARY not in rendered
        assert OBSERVATION_SENSITIVE_CANARY not in rendered
        assert "observation_held" in str(exc)
        assert exc.__cause__ is None
        assert getattr(exc, "__suppress_context__", False) is True
        assert exc.classification.refuse_further_ordinary_ops is True


def test_held_not_matched_by_substring_alone(store):
    """'held' substring outside marker grammar must not trigger terminal hold."""
    def _list_fail(_args):
        raise McpError(
            f"tool failed: connection was withheld temporarily {OBSERVATION_PROVIDER_ERROR_CANARY}",
            error_kind=McpErrorKind.TOOL_ERROR,
        )

    scen = SimulatedScenario(
        require_machine_selector="Box",
        call_handlers={"amiga_list": _list_fail},
    )
    adapter = _adapter(store, scen)
    result = LifecycleRunner(store, adapter, target_id=adapter.framework_target_id).run(
        _observe_def()
    )
    # Conservative ambiguous classification — not ordinary substring hold.
    assert any("observation_communications_loss" in m or "observation_unknown" in m
               for m in result.messages)
    assert OBSERVATION_PROVIDER_ERROR_CANARY not in " ".join(result.messages)


def test_silent_session_reset_refused(store):
    adapter = _adapter(store)
    with pytest.raises(LifecycleBridgeError, match="one bridge/exchange"):
        adapter.ops.reset_session()


def test_recovery_checks_not_claimed_verified(store):
    adapter = _adapter(store)
    checks = adapter.perform_recovery_checks()
    assert checks.get("ok") is False
    assert checks.get("verified") is False


def test_malformed_list_response_public_message(store):
    def _list_bad(_args):
        return {"content": [{"type": "text", "text": "x"}], "isError": "not-bool"}

    scen = SimulatedScenario(
        require_machine_selector="Box",
        call_handlers={"amiga_list": _list_bad},
    )
    adapter = _adapter(store, scen)
    result = LifecycleRunner(store, adapter, target_id=adapter.framework_target_id).run(
        _observe_def()
    )
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    joined = " ".join(result.messages)
    assert OBSERVATION_PROVIDER_ERROR_CANARY not in joined
    assert "not-bool" not in joined
