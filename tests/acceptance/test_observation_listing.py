"""Phase 3 host-only structured directory-listing observation (simulated)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from atestframework.adapt.simulated import SimulatedAdapter, SimulatedFault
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
EXAMPLE = ROOT / "examples" / "tests" / "observe_directory_listing_pass.json"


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


def _evidence_payloads(store: DispositionStore, run_id: str) -> list[dict]:
    evid = store.runs / run_id / "evidence"
    payloads = []
    for path in sorted(evid.glob("*.json")):
        payloads.append(json.loads(path.read_text(encoding="utf-8")))
    return payloads


def _assert_no_sensitive_bodies(payloads: list[dict]) -> None:
    blob = json.dumps(payloads)
    for banned in (
        '"entry_names"',
        '"formatted_listing"',
        '"raw_listing"',
        "amiga_list",
        "tools/call",
    ):
        assert banned not in blob


def test_matching_observation_functional_pass(store):
    adapter = SimulatedAdapter()
    runner = LifecycleRunner(store, adapter)
    result = runner.run(_observe_def())
    assert result.functional == FunctionalVerdict.PASS
    assert result.infrastructure == InfrastructureOutcome.COMPLETED
    assert result.cleanup == CleanupDisposition.CLEANUP_NOT_REQUIRED
    assert not result.tainted
    payloads = _evidence_payloads(store, result.run_id)
    _assert_no_sensitive_bodies(payloads)
    obs_files = [
        p for p in payloads if p.get("name") == "directory_listing_observation"
    ]
    assert obs_files
    assert obs_files[0]["payload"]["entry_count"] == 2
    assert obs_files[0]["payload"]["raw_listing_redacted"] is True


def test_non_matching_observation_functional_fail(store):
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
    assert not result.tainted
    assert "observation_entry_count_equals" in (
        next(s.detail for s in result.stages if s.stage == 6)
    )


def test_missing_capability_blocked_before_execution(store):
    adapter = SimulatedAdapter(
        capabilities=frozenset({"sim.baseline", "sim.echo", "sim.filesystem", "sim.cleanup"})
    )
    before = adapter.contact_count
    runner = LifecycleRunner(store, adapter)
    result = runner.run(_observe_def())
    # Stage 1 probes capabilities then blocks — no execute contact beyond probe/read.
    assert result.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert "obs.directory_listing" in " ".join(result.messages)
    assert adapter.last_observation is None
    # Contact may include stage 1 probe only (and possibly nothing else).
    assert adapter.contact_count >= before
    assert not any(s.stage == 5 and s.status == "completed" for s in result.stages)


def test_missing_observation_no_fabricated_verdict(store):
    adapter = SimulatedAdapter()
    adapter.inject(SimulatedFault.OBSERVATION_MISSING)
    runner = LifecycleRunner(store, adapter)
    result = runner.run(_observe_def())
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert result.infrastructure == InfrastructureOutcome.SETUP_FAILED
    assert result.cleanup == CleanupDisposition.CLEANUP_NOT_REQUIRED


def test_malformed_observation_no_fabricated_verdict(store):
    adapter = SimulatedAdapter()
    adapter.inject(SimulatedFault.OBSERVATION_MALFORMED)
    runner = LifecycleRunner(store, adapter)
    result = runner.run(_observe_def())
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert result.infrastructure == InfrastructureOutcome.SETUP_FAILED
    payloads = _evidence_payloads(store, result.run_id)
    _assert_no_sensitive_bodies(payloads)


def test_comms_loss_before_assertion_taints_and_blocks_queue(state_dir):
    store = DispositionStore(state_dir)
    adapter = SimulatedAdapter()
    adapter.inject(SimulatedFault.COMMS_STAGE_6)
    runner = LifecycleRunner(store, adapter)
    result = runner.run(_observe_def())
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert result.infrastructure == InfrastructureOutcome.COMMUNICATIONS_LOST
    assert result.tainted
    assert store.load_target("sim-target").disposition != TargetDisposition.CLEAN

    q = SequentialQueue(store, SimulatedAdapter())
    q.enqueue(_observe_def(id="pending.after.comms"))
    queued = q.run()
    assert queued == []
    assert q.state == QueueState.SUSPENDED

    blocked = LifecycleRunner(store, SimulatedAdapter()).run(
        _observe_def(id="t.observe.after_taint")
    )
    assert blocked.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED


def test_evidence_persistence_failure_conservative(store):
    adapter = SimulatedAdapter()
    adapter.inject(SimulatedFault.HOST_PERSIST_FAIL)
    runner = LifecycleRunner(store, adapter)
    result = runner.run(_observe_def())
    assert result.infrastructure == InfrastructureOutcome.HOST_PERSISTENCE_FAILED
    assert result.tainted


def test_sequential_runs_cannot_reuse_stale_observation(store):
    adapter = SimulatedAdapter()
    # First run: force a non-default fixture count, then clear fixtures mid-way.
    adapter.directory_listing_fixtures["RAM:atest/fixture/"] = {
        "empty_directory": False,
        "entry_count": 2,
        "unparsed_line_count": 0,
    }
    runner = LifecycleRunner(store, adapter)
    first = runner.run(_observe_def(id="t.observe.first"))
    assert first.functional == FunctionalVerdict.PASS
    assert adapter.last_observation is not None
    assert adapter.last_observation["entry_count"] == 2

    # Second run expects a different count; stale 2 must not satisfy it.
    adapter.directory_listing_fixtures["RAM:atest/fixture/"] = {
        "empty_directory": False,
        "entry_count": 5,
        "unparsed_line_count": 0,
    }
    second = runner.run(
        _observe_def(
            id="t.observe.second",
            assertions=[
                {"kind": "observation_entry_count_equals", "value": 5},
            ],
        )
    )
    assert second.functional == FunctionalVerdict.PASS
    assert adapter.last_observation["entry_count"] == 5
    assert first.run_id != second.run_id


def test_non_mutating_success_requires_no_cleanup(store):
    adapter = SimulatedAdapter()
    runner = LifecycleRunner(store, adapter)
    result = runner.run(_observe_def())
    assert result.cleanup == CleanupDisposition.CLEANUP_NOT_REQUIRED
    assert any(s.stage == 8 and s.status == "skipped" for s in result.stages)
    assert adapter.owned_paths == set()
    assert adapter.scratch_used_bytes == 0


def test_example_json_and_cli_invocation(tmp_path):
    defn = load_test_file(EXAMPLE)
    assert defn.id == "example.sim.observe_directory_listing_pass"
    state = tmp_path / "cli-state"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "atestframework.cli",
            str(EXAMPLE),
            "--state-dir",
            str(state),
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    payload = json.loads(proc.stdout)
    assert payload["functional"] == "PASS"
    assert payload["infrastructure"] == "COMPLETED"
    assert payload["cleanup"] == "CLEANUP_NOT_REQUIRED"
    run_id = payload["run_id"]
    evid = state / "runs" / run_id / "evidence"
    assert evid.is_dir()
    files = list(evid.glob("*directory_listing_observation*.json"))
    assert files
    body = json.loads(files[0].read_text(encoding="utf-8"))
    assert body["payload"]["entry_count"] == 2
    assert "entries" not in json.dumps(body)


def test_validation_refuses_ami_gent_tool_names_and_bad_args():
    with pytest.raises(ValidationError, match="unknown operation"):
        load_test_definition(
            {
                "id": "bad",
                "description": "d",
                "environment": "cli_without_workbench",
                "required_capabilities": ["obs.directory_listing", "sim.baseline"],
                "resources": {"min_free_bytes": 0, "max_scratch_bytes": 0},
                "safety": {"write_scope": "none"},
                "execute": [{"op": "amiga_list", "path": "RAM:atest/fixture/"}],
                "assertions": [{"kind": "observation_entry_count_equals", "value": 2}],
                "evidence": [{"kind": "directory_listing_observation"}],
            }
        )
    with pytest.raises(ValidationError, match="recursive must be bool"):
        load_test_definition(
            {
                "id": "bad2",
                "description": "d",
                "environment": "cli_without_workbench",
                "required_capabilities": ["obs.directory_listing", "sim.baseline"],
                "resources": {"min_free_bytes": 0, "max_scratch_bytes": 0},
                "safety": {"write_scope": "none"},
                "execute": [
                    {
                        "op": "observe_directory_listing",
                        "path": "RAM:atest/fixture/",
                        "recursive": 0,
                    }
                ],
                "assertions": [{"kind": "observation_entry_count_equals", "value": 2}],
                "evidence": [{"kind": "directory_listing_observation"}],
            }
        )


def test_existing_mutating_echo_still_passes(store):
    """Observation defaults must not break Increment 1 mutating path."""
    from conftest import make_test

    adapter = SimulatedAdapter()
    runner = LifecycleRunner(store, adapter)
    result = runner.run(
        make_test(
            prepare=[{"op": "mkdir", "path": "RAM:atest/t/"}],
            execute=[{"op": "echo", "text": "hello"}],
            assertions=[{"kind": "output_equals", "value": "hello"}],
            cleanup=[{"op": "rmdir", "path": "RAM:atest/t/"}],
            cleanup_verify=[
                {"kind": "path_absent", "path": "RAM:atest/t/"},
                {"kind": "memory_restored"},
            ],
        )
    )
    assert result.functional == FunctionalVerdict.PASS
    assert result.infrastructure == InfrastructureOutcome.COMPLETED
    assert result.cleanup == CleanupDisposition.CLEAN
