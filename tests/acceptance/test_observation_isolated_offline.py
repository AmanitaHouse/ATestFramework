"""Offline acceptance for IsolatedAmigentObservationAdapter (SimulatedMcpExchange)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from atestframework.adapt.amigent.binding import TargetBinding
from atestframework.adapt.amigent.lifecycle_adapter import IsolatedAmigentObservationAdapter
from atestframework.adapt.mcp.simulated import SimulatedMcpExchange, SimulatedScenario
from atestframework.adapt.observation import (
    ISOLATED_FAKEAMIGA_PROVENANCE_SOURCE,
    OFFLINE_MCP_PROVENANCE_SOURCE,
)
from atestframework.adapt.simulated import SimulatedAdapter
from atestframework.disposition.store import DispositionStore, TargetDisposition
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.model.load import load_test_definition, load_test_file
from atestframework.orchestrate.queue import QueueState, SequentialQueue
from atestframework.results.types import (
    CleanupDisposition,
    EvidenceCompleteness,
    FunctionalVerdict,
    InfrastructureOutcome,
)
from atestframework.validate import ValidationError

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE_RAM = ROOT / "examples" / "tests" / "observe_directory_listing_ram_pass.json"

CANARY_ENTRY = "CANARY_ENTRY_NAME_SECRET"
CANARY_LISTING = "CANARY_RAW_LISTING_SECRET"


def _binding() -> TargetBinding:
    return TargetBinding(
        framework_target_id="sim-target",
        machine_selector="Box",
        expected_roster_id="id-box",
    )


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


def _adapter(store: DispositionStore, scenario: SimulatedScenario | None = None):
    scen = scenario or SimulatedScenario(
        require_machine_selector="Box",
        list_payload="DIR          0 2026-11-02 10:00:00 T",
    )
    return IsolatedAmigentObservationAdapter(
        exchange=SimulatedMcpExchange(scen),
        binding=_binding(),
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
    result = LifecycleRunner(store, adapter).run(_observe_def())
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
    blob = _blob(evid)
    assert '"entry_names"' not in blob
    assert '"formatted_listing"' not in blob
    assert '"raw_listing"' not in blob


def test_functional_fail_against_valid_observation(store):
    adapter = _adapter(store)
    result = LifecycleRunner(store, adapter).run(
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
    result = LifecycleRunner(store, adapter).run(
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
    result = LifecycleRunner(store, adapter).run(_observe_def())
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert result.infrastructure == InfrastructureOutcome.SETUP_FAILED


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
    result = LifecycleRunner(store, adapter).run(_observe_def())
    assert result.tainted or result.infrastructure in {
        InfrastructureOutcome.COMMUNICATIONS_LOST,
        InfrastructureOutcome.INTERRUPTED,
    }
    # Hold must refuse further provider ops.
    with pytest.raises(Exception, match="hold|communications"):
        adapter.ops.observe_ram_list()
    assert adapter.ops.ordinary_requests_after_hold >= 1


def test_stage5_persist_failure_and_queue_suspend(state_dir):
    store = DispositionStore(state_dir)
    adapter = _adapter(store)
    adapter.transfer_fail_after = 3  # baseline, prepare, execute; obs fails
    result = LifecycleRunner(store, adapter).run(_observe_def())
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
    result = LifecycleRunner(store, adapter).run(_observe_def())
    evid = _load_evidence(store, result.run_id)
    blob = _blob(evid)
    assert CANARY_ENTRY not in blob
    assert CANARY_LISTING not in blob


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
