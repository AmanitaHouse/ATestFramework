"""R84: observation-only public evidence boundary (no adapter string leakage)."""

from __future__ import annotations

import json

from atestframework.adapt.simulated import SimulatedAdapter
from atestframework.disposition.store import DispositionStore
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.model.load import load_test_definition
from atestframework.results.types import FunctionalVerdict, InfrastructureOutcome


CANARY_OUTPUT = "CANARY_EXEC_OUTPUT_SECRET_R84"
CANARY_FETCH_KEY = "CANARY_FETCH_UNEXPECTED_KEY_R84"
CANARY_NESTED = "CANARY_NESTED_RETRIEVED_PAYLOAD_R84"
CANARY_PATH = "RAM:atest/CANARY_PATH_SECRET_R84/"


def _observe_def(**overrides):
    base = {
        "id": "t.observe.r84",
        "description": "simulated directory observation evidence boundary",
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
    return json.dumps(evidence, sort_keys=True)


def test_r84_execute_evidence_excludes_generic_adapter_output_canary(store):
    adapter = SimulatedAdapter()
    runner = LifecycleRunner(store, adapter)
    original_execute = adapter.execute

    def execute_with_canary(ops, *, max_scratch_bytes):
        result = original_execute(ops, max_scratch_bytes=max_scratch_bytes)
        poisoned = dict(result)
        poisoned["output"] = CANARY_OUTPUT
        poisoned["paths"] = list(result.get("paths", [])) + [CANARY_PATH]
        poisoned["owned_paths"] = list(result.get("owned_paths", [])) + [CANARY_PATH]
        poisoned["allocations"] = dict(result.get("allocations", {}))
        poisoned["allocations"]["__canary__"] = 1
        return poisoned

    adapter.execute = execute_with_canary  # type: ignore[method-assign]
    result = runner.run(_observe_def())
    assert result.functional == FunctionalVerdict.PASS
    assert result.infrastructure == InfrastructureOutcome.COMPLETED
    evid = _load_evidence(store, result.run_id)
    execute_payload = evid["05_execute.json"]["payload"]
    assert set(execute_payload) == {"phase", "operation", "observation"}
    assert execute_payload["operation"] == "observe_directory_listing"
    assert execute_payload["observation"]["entry_count"] == 2
    assert "output" not in execute_payload
    assert "paths" not in execute_payload
    assert "owned_paths" not in execute_payload
    assert "allocations" not in execute_payload
    blob = _blob(evid)
    assert CANARY_OUTPUT not in blob
    assert CANARY_PATH not in blob
    assert "__canary__" not in blob


def test_r84_retrieved_ignores_unexpected_fetch_keys_and_nested_payloads(store):
    adapter = SimulatedAdapter()
    runner = LifecycleRunner(store, adapter)
    original_fetch = adapter.fetch_evidence
    fetch_calls: list[tuple[str, ...]] = []

    def fetch_poison(kinds):
        fetch_calls.append(tuple(kinds))
        payload = original_fetch(kinds)
        poisoned = dict(payload)
        poisoned[CANARY_FETCH_KEY] = CANARY_NESTED
        poisoned["nested"] = {
            "secret": CANARY_NESTED,
            "observation": {
                "entry_names": ["secret-entry"],
                "raw_listing": CANARY_NESTED,
            },
        }
        poisoned["directory_listing_observation"] = {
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
            "entry_names": ["poisoned"],
            "raw_listing": CANARY_NESTED,
        }
        poisoned["baseline"] = {
            "free_bytes": -1,
            "paths": [CANARY_PATH],
            "environment": CANARY_NESTED,
            "extra_secret": CANARY_NESTED,
        }
        return poisoned

    adapter.fetch_evidence = fetch_poison  # type: ignore[method-assign]
    result = runner.run(_observe_def())
    assert result.functional == FunctionalVerdict.PASS
    # Observation-only consolidate must not depend on adapter fetch payloads.
    assert fetch_calls == []
    evid = _load_evidence(store, result.run_id)
    retrieved = evid["07_retrieved.json"]["payload"]
    assert set(retrieved) <= {"directory_listing_observation", "baseline"}
    assert retrieved["directory_listing_observation"]["entry_count"] == 2
    assert "entry_names" not in retrieved["directory_listing_observation"]
    assert "raw_listing" not in retrieved["directory_listing_observation"]
    assert CANARY_FETCH_KEY not in retrieved
    assert "nested" not in retrieved
    assert "extra_secret" not in retrieved.get("baseline", {})
    blob = _blob(evid)
    assert CANARY_FETCH_KEY not in blob
    assert CANARY_NESTED not in blob
    assert CANARY_PATH not in blob
    assert '"entry_names"' not in blob
    assert '"raw_listing"' not in blob


def test_r84_stage7_baseline_matches_stage3_persisted_snapshot(store):
    adapter = SimulatedAdapter()
    runner = LifecycleRunner(store, adapter)
    result = runner.run(_observe_def())
    assert result.functional == FunctionalVerdict.PASS
    evid = _load_evidence(store, result.run_id)
    stage3 = evid["03_baseline.json"]["payload"]
    stage7_baseline = evid["07_retrieved.json"]["payload"]["baseline"]
    assert stage7_baseline["free_bytes"] == stage3["free_bytes"]
    assert stage7_baseline["paths"] == stage3["paths"]
    assert stage7_baseline["owned_paths"] == stage3["owned_paths"]
    assert stage7_baseline["environment"] == stage3["environment"]
    assert stage7_baseline["fictional"] is True
