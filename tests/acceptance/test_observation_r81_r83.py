"""R81–R83: authoritative observation, strict semantics, evidence isolation."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from atestframework.adapt.observation import ObservationError
from atestframework.adapt.simulated import SimulatedAdapter, SimulatedFault
from atestframework.disposition.store import DispositionStore, TargetDisposition
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.model.load import load_test_definition
from atestframework.orchestrate.queue import QueueState, SequentialQueue
from atestframework.results.types import (
    CleanupDisposition,
    EvidenceCompleteness,
    FunctionalVerdict,
    InfrastructureOutcome,
)
from atestframework.validate import ValidationError


def _observe_def(**overrides):
    base = {
        "id": "t.observe.listing",
        "description": "simulated directory observation",
        "environment": "cli_without_workbench",
        "required_capabilities": ["obs.directory_listing", "sim.baseline"],
        "resources": {"min_free_bytes": 0, "max_scratch_bytes": 0},
        "safety": {"write_scope": "none"},
        "prepare": [],
        "execute": [
            {
                "op": "observe_directory_listing",
                "path": "RAM:atest/fixture/",
                "recursive": False,
            }
        ],
        "assertions": [
            {"kind": "observation_path_equals", "value": "RAM:atest/fixture/"},
            {"kind": "observation_recursive_equals", "value": False},
            {"kind": "observation_empty_directory_equals", "value": False},
            {"kind": "observation_entry_count_equals", "value": 2},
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


def _load_evidence(store: DispositionStore, run_id: str) -> dict[str, dict]:
    evid = store.runs / run_id / "evidence"
    out = {}
    for path in evid.glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        out[path.name] = data
    return out


def _blob(evidence: dict[str, dict]) -> str:
    return json.dumps(evidence)


# --- R81 ---


def test_r81_assertions_use_snapshot_not_mutable_adapter_cache(store):
    adapter = SimulatedAdapter()
    runner = LifecycleRunner(store, adapter)

    original_execute = adapter.execute

    def execute_and_poison(ops, *, max_scratch_bytes):
        result = original_execute(ops, max_scratch_bytes=max_scratch_bytes)
        # Poison adapter cache after execute returns; runner must ignore this.
        adapter.last_observation = {
            "observation_kind": "directory_listing",
            "path": "RAM:atest/fixture/",
            "recursive": False,
            "empty_directory": False,
            "entry_count": 99,
            "unparsed_line_count": 0,
            "provenance_tier": "simulated",
            "provenance_source": "simulated_adapter",
            "contents_sensitivity": "operational_local",
            "raw_listing_redacted": True,
            "interpretation_limits": list(
                result["observation"]["interpretation_limits"]
            ),
        }
        return result

    adapter.execute = execute_and_poison  # type: ignore[method-assign]
    result = runner.run(_observe_def())
    assert result.functional == FunctionalVerdict.PASS
    assert result.infrastructure == InfrastructureOutcome.COMPLETED
    evid = _load_evidence(store, result.run_id)
    obs = evid["05_directory_listing_observation.json"]["payload"]
    assert obs["entry_count"] == 2
    retrieved = evid["07_retrieved.json"]["payload"]["directory_listing_observation"]
    assert retrieved["entry_count"] == 2


def test_r81_stage7_ignores_poisoned_fetch_observation(store):
    adapter = SimulatedAdapter()
    runner = LifecycleRunner(store, adapter)
    original_fetch = adapter.fetch_evidence

    def fetch_poison(kinds):
        payload = original_fetch(kinds)
        payload["directory_listing_observation"] = {
            "observation_kind": "directory_listing",
            "path": "RAM:atest/fixture/",
            "recursive": False,
            "empty_directory": False,
            "entry_count": 77,
            "unparsed_line_count": 0,
            "provenance_tier": "simulated",
            "provenance_source": "simulated_adapter",
            "contents_sensitivity": "operational_local",
            "raw_listing_redacted": True,
            "interpretation_limits": adapter.last_observation["interpretation_limits"]
            if adapter.last_observation
            else [],
        }
        return payload

    adapter.fetch_evidence = fetch_poison  # type: ignore[method-assign]
    result = runner.run(_observe_def())
    assert result.functional == FunctionalVerdict.PASS
    evid = _load_evidence(store, result.run_id)
    retrieved = evid["07_retrieved.json"]["payload"]["directory_listing_observation"]
    assert retrieved["entry_count"] == 2


def test_r81_missing_observation_not_complete_evidence(store):
    adapter = SimulatedAdapter()
    adapter.inject(SimulatedFault.OBSERVATION_MISSING)
    runner = LifecycleRunner(store, adapter)
    result = runner.run(_observe_def())
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert result.infrastructure == InfrastructureOutcome.SETUP_FAILED
    assert result.evidence_completeness != EvidenceCompleteness.COMPLETE


def test_r81_path_mismatch_between_payload_and_request(store):
    adapter = SimulatedAdapter()
    # Fixture under a different key than requested path binding will fail bind
    # when execute returns observation with wrong path.
    original_execute = adapter.execute

    def execute_wrong_path(ops, *, max_scratch_bytes):
        result = original_execute(ops, max_scratch_bytes=max_scratch_bytes)
        if isinstance(result.get("observation"), dict):
            result = dict(result)
            obs = dict(result["observation"])
            obs["path"] = "RAM:atest/other/"
            result["observation"] = obs
        return result

    adapter.execute = execute_wrong_path  # type: ignore[method-assign]
    runner = LifecycleRunner(store, adapter)
    result = runner.run(_observe_def())
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert result.infrastructure == InfrastructureOutcome.SETUP_FAILED


# --- R82 ---


def test_r82_recursive_true_rejected_at_validation():
    with pytest.raises(ValidationError, match="recursive=false only"):
        load_test_definition(
            {
                "id": "bad-rec",
                "description": "d",
                "environment": "cli_without_workbench",
                "required_capabilities": ["obs.directory_listing", "sim.baseline"],
                "resources": {"min_free_bytes": 0, "max_scratch_bytes": 0},
                "safety": {"write_scope": "none"},
                "execute": [
                    {
                        "op": "observe_directory_listing",
                        "path": "RAM:atest/fixture/",
                        "recursive": True,
                    }
                ],
                "assertions": [
                    {"kind": "observation_entry_count_equals", "value": 2},
                ],
                "evidence": [{"kind": "directory_listing_observation"}],
            }
        )


def test_r82_observation_assertion_without_op_rejected():
    with pytest.raises(ValidationError, match="require observe_directory_listing"):
        load_test_definition(
            {
                "id": "bad-assert",
                "description": "d",
                "environment": "cli_without_workbench",
                "required_capabilities": ["sim.echo", "sim.baseline"],
                "resources": {"min_free_bytes": 0, "max_scratch_bytes": 0},
                "safety": {"write_scope": "none"},
                "execute": [{"op": "echo", "text": "x"}],
                "assertions": [
                    {"kind": "observation_entry_count_equals", "value": 2},
                ],
                "evidence": [{"kind": "stdout"}],
            }
        )


def test_r82_unrelated_stdout_evidence_rejected_on_observation_test():
    with pytest.raises(ValidationError, match="unrelated evidence"):
        _observe_def(evidence=[
            {"kind": "directory_listing_observation"},
            {"kind": "stdout"},
        ])


def test_r82_unparsed_listing_is_integrity_not_functional_fail(store):
    adapter = SimulatedAdapter()
    adapter.directory_listing_fixtures["RAM:atest/fixture/"] = {
        "empty_directory": False,
        "entry_count": 2,
        "unparsed_line_count": 1,
    }
    runner = LifecycleRunner(store, adapter)
    result = runner.run(_observe_def())
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert result.infrastructure == InfrastructureOutcome.SETUP_FAILED
    assert "incomplete/unparsed" in " ".join(result.messages) or any(
        "integrity" in (s.detail or "") for s in result.stages
    )


def test_r82_malformed_fixture_types_integrity_failure(store):
    adapter = SimulatedAdapter()
    adapter.directory_listing_fixtures["RAM:atest/fixture/"] = {
        "empty_directory": False,
        "entry_count": "2",  # must not coerce
        "unparsed_line_count": 0,
    }
    runner = LifecycleRunner(store, adapter)
    result = runner.run(_observe_def())
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert result.infrastructure == InfrastructureOutcome.SETUP_FAILED


def test_r82_missing_fixture_integrity_failure(store):
    adapter = SimulatedAdapter()
    adapter.directory_listing_fixtures = {}
    runner = LifecycleRunner(store, adapter)
    result = runner.run(_observe_def())
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert result.infrastructure == InfrastructureOutcome.SETUP_FAILED


def test_r82_functional_mismatch_distinct_from_integrity(store):
    adapter = SimulatedAdapter()
    runner = LifecycleRunner(store, adapter)
    result = runner.run(
        _observe_def(
            assertions=[
                {"kind": "observation_entry_count_equals", "value": 99},
            ]
        )
    )
    assert result.functional == FunctionalVerdict.FAIL
    assert result.infrastructure == InfrastructureOutcome.COMPLETED
    assert result.cleanup == CleanupDisposition.CLEANUP_NOT_REQUIRED


# --- R83 ---


def test_r83_prepare_evidence_has_no_prior_observation(store):
    adapter = SimulatedAdapter()
    runner = LifecycleRunner(store, adapter)
    first = runner.run(_observe_def(id="t.obs.one"))
    assert first.functional == FunctionalVerdict.PASS
    # Leave a poisoned observation cache as if a buggy adapter retained it.
    from atestframework.adapt.observation import DEFAULT_INTERPRETATION_LIMITS

    adapter.last_observation = {
        "observation_kind": "directory_listing",
        "path": "RAM:atest/fixture/",
        "recursive": False,
        "empty_directory": False,
        "entry_count": 2,
        "unparsed_line_count": 0,
        "provenance_tier": "simulated",
        "provenance_source": "simulated_adapter",
        "contents_sensitivity": "operational_local",
        "raw_listing_redacted": True,
        "interpretation_limits": list(DEFAULT_INTERPRETATION_LIMITS),
    }
    adapter.last_output = "stale-output-should-not-appear-as-observation"
    second = runner.run(_observe_def(id="t.obs.two"))
    assert second.functional == FunctionalVerdict.PASS
    evid = _load_evidence(store, second.run_id)
    prepare = evid["04_prepare.json"]["payload"]
    assert "observation" not in prepare
    blob = _blob(evid)
    assert '"entry_names"' not in blob
    assert "stale-output-should-not-appear-as-observation" not in blob


def test_r83_sequential_success_then_missing_inspects_all_evidence(store):
    adapter = SimulatedAdapter()
    runner = LifecycleRunner(store, adapter)
    ok = runner.run(_observe_def(id="t.obs.ok"))
    assert ok.functional == FunctionalVerdict.PASS
    ok_evid = _load_evidence(store, ok.run_id)
    assert ok_evid["05_directory_listing_observation.json"]["payload"]["entry_count"] == 2

    adapter.inject(SimulatedFault.OBSERVATION_MISSING)
    bad = runner.run(_observe_def(id="t.obs.missing"))
    assert bad.functional == FunctionalVerdict.NOT_EXECUTED
    bad_evid = _load_evidence(store, bad.run_id)
    # Must not carry forward the prior run's observation as satisfied evidence.
    assert "05_directory_listing_observation.json" not in bad_evid
    assert bad.evidence_completeness != EvidenceCompleteness.COMPLETE


def test_r83_nested_malformed_observation_excluded_from_public_evidence(store):
    adapter = SimulatedAdapter()
    adapter.inject(SimulatedFault.OBSERVATION_MALFORMED)
    runner = LifecycleRunner(store, adapter)
    result = runner.run(_observe_def())
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    evid = _load_evidence(store, result.run_id)
    blob = _blob(evid)
    assert '"entry_names"' not in blob
    assert '"raw_listing"' not in blob
    assert "05_directory_listing_observation.json" not in evid


def test_r83_stage5_observation_persist_failure(store):
    adapter = SimulatedAdapter()
    # Transfers: baseline, prepare, execute succeed; observation (4th) fails.
    adapter.transfer_fail_after = 3
    runner = LifecycleRunner(store, adapter)
    result = runner.run(_observe_def())
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert result.infrastructure in {
        InfrastructureOutcome.EVIDENCE_TRANSFER_FAILED,
        InfrastructureOutcome.HOST_PERSISTENCE_FAILED,
    }
    assert result.tainted
    evid = _load_evidence(store, result.run_id)
    # Execute may be present; authoritative observation must not be durable success.
    assert "05_directory_listing_observation.json" not in evid


def test_r83_comms_still_taints_and_suspends_queue(state_dir):
    store = DispositionStore(state_dir)
    adapter = SimulatedAdapter()
    adapter.inject(SimulatedFault.COMMS_STAGE_6)
    result = LifecycleRunner(store, adapter).run(_observe_def())
    assert result.tainted
    assert store.load_target("sim-target").disposition != TargetDisposition.CLEAN
    q = SequentialQueue(store, SimulatedAdapter())
    q.enqueue(_observe_def(id="pending"))
    assert q.run() == []
    assert q.state == QueueState.SUSPENDED
