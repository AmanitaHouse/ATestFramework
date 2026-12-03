from __future__ import annotations

import json
from pathlib import Path

import pytest

from atestframework.adapt.simulated import SimulatedAdapter, SimulatedFault
from atestframework.disposition.store import DispositionStore, TargetDisposition
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.model.load import load_test_file
from atestframework.orchestrate.queue import QueueState, SequentialQueue
from atestframework.results.types import (
    CleanupDisposition,
    FunctionalVerdict,
    InfrastructureOutcome,
)
from conftest import make_test

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "examples" / "tests" / "echo_pass.json"


def test_at01_valid_minimal_lifecycle(runner, store):
    result = runner.run(make_test())
    assert result.functional == FunctionalVerdict.PASS
    assert result.infrastructure == InfrastructureOutcome.COMPLETED
    assert result.cleanup == CleanupDisposition.CLEANUP_NOT_REQUIRED
    stages = {s.stage: s.status for s in result.stages}
    assert stages[9] == "completed"
    assert (store.runs / result.run_id / "result.json").exists()


def test_at02_missing_capability_fails_closed(runner):
    result = runner.run(make_test(required_capabilities=["sim.missing"]))
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert result.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert result.cleanup == CleanupDisposition.CLEANUP_NOT_REQUIRED
    assert not result.tainted


def test_at03_resource_gate_fail(runner, adapter):
    adapter.free_bytes = 1000
    adapter.reserve_bytes = 900
    result = runner.run(make_test(resources={"min_free_bytes": 500}))
    assert result.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert result.functional == FunctionalVerdict.NOT_EXECUTED


def test_at04_assertion_failure_independent_dimensions(runner):
    result = runner.run(make_test(
        execute=[{"op": "echo", "text": "nope"}],
        assertions=[{"kind": "output_equals", "value": "yes"}],
        prepare=[{"op": "mkdir", "path": "RAM:t/"}],
        cleanup=[{"op": "rmdir", "path": "RAM:t/"}],
        cleanup_verify=[{"kind": "path_absent", "path": "RAM:t/"}],
    ))
    assert result.functional == FunctionalVerdict.FAIL
    assert result.infrastructure == InfrastructureOutcome.COMPLETED
    assert result.cleanup == CleanupDisposition.CLEAN


def test_at05_link_drop_at_execute_taints(runner, adapter):
    adapter.inject(SimulatedFault.COMMS_STAGE_5)
    result = runner.run(make_test(
        prepare=[{"op": "mkdir", "path": "RAM:t/"}],
        cleanup=[{"op": "rmdir", "path": "RAM:t/"}],
    ))
    assert result.infrastructure == InfrastructureOutcome.COMMUNICATIONS_LOST
    assert result.tainted
    assert result.cleanup == CleanupDisposition.CLEANUP_WITHHELD


@pytest.mark.parametrize("fault,stage", [
    (SimulatedFault.COMMS_STAGE_1, 1),
    (SimulatedFault.COMMS_STAGE_2, 2),
    (SimulatedFault.COMMS_STAGE_3, 3),
    (SimulatedFault.COMMS_STAGE_4, 4),
    (SimulatedFault.COMMS_STAGE_5, 5),
    (SimulatedFault.COMMS_STAGE_6, 6),
    (SimulatedFault.COMMS_STAGE_7, 7),
    (SimulatedFault.COMMS_STAGE_8, 8),
])
def test_comms_loss_every_target_stage(store, fault, stage):
    adapter = SimulatedAdapter()
    adapter.inject(fault)
    runner = LifecycleRunner(store, adapter)
    result = runner.run(make_test(
        prepare=[{"op": "mkdir", "path": "RAM:t/"}],
        cleanup=[{"op": "rmdir", "path": "RAM:t/"}],
        cleanup_verify=[{"kind": "path_absent", "path": "RAM:t/"}],
    ))
    assert result.infrastructure == InfrastructureOutcome.COMMUNICATIONS_LOST
    failed = [s for s in result.stages if s.stage == stage and s.status == "failed"]
    assert failed, f"expected stage {stage} failed"
    assert result.tainted


def test_at06_cleanup_withheld_taints(runner, adapter):
    adapter.inject(SimulatedFault.CLEANUP_UNSAFE)
    result = runner.run(make_test(
        prepare=[{"op": "mkdir", "path": "RAM:t/"}],
        cleanup=[{"op": "rmdir", "path": "RAM:t/"}],
    ))
    assert result.functional == FunctionalVerdict.PASS
    assert result.cleanup == CleanupDisposition.CLEANUP_WITHHELD
    assert result.tainted


def test_functional_pass_with_failed_cleanup(runner, adapter):
    adapter.inject(SimulatedFault.CLEANUP_FAIL)
    result = runner.run(make_test(
        prepare=[{"op": "mkdir", "path": "RAM:t/"}],
        cleanup=[{"op": "rmdir", "path": "RAM:t/"}],
    ))
    assert result.functional == FunctionalVerdict.PASS
    assert result.cleanup == CleanupDisposition.CLEANUP_FAILED
    assert result.tainted


def test_functional_pass_then_comms_during_cleanup(runner, adapter):
    adapter.inject(SimulatedFault.COMMS_STAGE_8)
    result = runner.run(make_test(
        prepare=[{"op": "mkdir", "path": "RAM:t/"}],
        cleanup=[{"op": "rmdir", "path": "RAM:t/"}],
    ))
    assert result.functional == FunctionalVerdict.PASS
    assert result.infrastructure == InfrastructureOutcome.COMMUNICATIONS_LOST
    assert result.cleanup == CleanupDisposition.UNCERTAIN
    assert result.tainted


def test_at07_durable_disposition_survives_restart(state_dir, adapter):
    store1 = DispositionStore(state_dir)
    runner1 = LifecycleRunner(store1, adapter)
    adapter.inject(SimulatedFault.COMMS_STAGE_5)
    r1 = runner1.run(make_test(prepare=[{"op": "mkdir", "path": "RAM:t/"}]))
    assert r1.tainted

    store2 = DispositionStore(state_dir)
    runner2 = LifecycleRunner(store2, SimulatedAdapter())
    r2 = runner2.run(make_test())
    assert r2.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert "disposition" in " ".join(r2.messages).lower() or "TAINTED" in str(
        store2.load_target("sim-target").disposition
    )


def test_incomplete_run_detection_on_restart(state_dir):
    store = DispositionStore(state_dir)
    run_id = store.begin_execution("sim-target", "t.crash")
    # Simulate host process death: leave in_progress marker, no complete_execution.
    assert (store.in_progress / "sim-target.json").exists()

    store2 = DispositionStore(state_dir)
    found = store2.detect_incomplete()
    assert found and found[0]["run_id"] == run_id
    rec = store2.load_target("sim-target")
    assert rec.disposition == TargetDisposition.UNKNOWN
    assert run_id in rec.incomplete_run_ids


def test_at08_sequential_queue_two_tests(store, adapter):
    q = SequentialQueue(store, adapter)
    q.enqueue(make_test(id="a"), make_test(id="b", execute=[{"op": "echo", "text": "ok"}],
                                           assertions=[{"kind": "output_equals", "value": "ok"}]))
    results = q.run()
    assert len(results) == 2
    assert all(r.functional == FunctionalVerdict.PASS for r in results)


def test_sequential_continue_after_assertion_failure(store, adapter):
    q = SequentialQueue(store, adapter)
    q.enqueue(
        make_test(id="fail", assertions=[{"kind": "always_fail"}]),
        make_test(id="pass2"),
    )
    results = q.run()
    assert len(results) == 2
    assert results[0].functional == FunctionalVerdict.FAIL
    assert results[1].functional == FunctionalVerdict.PASS
    assert q.state == QueueState.IDLE


def test_at09_exec_refused_validation():
    from atestframework.validate import ValidationError, validate_test_definition
    with pytest.raises(ValidationError, match="Area C"):
        validate_test_definition(make_test(execute=[{"op": "exec"}]))


def test_at10_progressive_evidence_on_disk(runner, store):
    result = runner.run(make_test())
    evid = list((store.runs / result.run_id / "evidence").glob("*.json"))
    assert evid
    assert (store.runs / result.run_id / "evidence_index.json").exists()


def test_failed_baseline_prevents_prepare(runner, adapter):
    adapter.inject(SimulatedFault.BASELINE_FAIL)
    result = runner.run(make_test(prepare=[{"op": "mkdir", "path": "RAM:t/"}]))
    assert result.infrastructure == InfrastructureOutcome.SETUP_FAILED
    skipped = [s for s in result.stages if s.stage == 4 and s.status == "skipped"]
    assert skipped
    assert "RAM:t/" not in adapter.paths


def test_resource_breach_baseline(runner, adapter):
    adapter.inject(SimulatedFault.RESOURCE_BREACH_BASELINE)
    result = runner.run(make_test())
    assert result.infrastructure == InfrastructureOutcome.RESOURCE_BREACH
    assert result.tainted


def test_resource_breach_execute(runner, adapter):
    adapter.inject(SimulatedFault.RESOURCE_BREACH_EXECUTE)
    result = runner.run(make_test(prepare=[{"op": "mkdir", "path": "RAM:t/"}]))
    assert result.infrastructure == InfrastructureOutcome.RESOURCE_BREACH
    assert result.tainted


def test_evidence_transfer_failure_taints_and_withholds_cleanup(runner, adapter):
    adapter.inject(SimulatedFault.EVIDENCE_TRANSFER_FAIL)
    result = runner.run(make_test(
        prepare=[{"op": "mkdir", "path": "RAM:t/"}],
        cleanup=[{"op": "rmdir", "path": "RAM:t/"}],
    ))
    assert result.infrastructure == InfrastructureOutcome.EVIDENCE_TRANSFER_FAILED
    assert result.cleanup == CleanupDisposition.CLEANUP_WITHHELD
    assert result.tainted
    # Unpersisted target paths must remain (not deleted).
    assert any(p.startswith("RAM:t") for p in adapter.paths)


def test_host_persist_failure(runner, adapter):
    adapter.inject(SimulatedFault.HOST_PERSIST_FAIL)
    result = runner.run(make_test())
    assert result.tainted
    assert result.infrastructure in {
        InfrastructureOutcome.HOST_PERSISTENCE_FAILED,
        InfrastructureOutcome.EVIDENCE_TRANSFER_FAILED,
    }


def test_recovery_confirmation_alone_insufficient(store):
    store.mark_tainted("sim-target", "test")
    store.record_operator_confirmation("sim-target", True)
    with pytest.raises(PermissionError, match="verification"):
        store.clear_taint("sim-target")


def test_recovery_requires_verification_and_confirmation(store, adapter):
    store.mark_tainted("sim-target", "test")
    store.record_recovery_verification("sim-target", True, "operator inspected")
    store.record_operator_confirmation("sim-target", True)
    store.clear_taint("sim-target")
    assert store.load_target("sim-target").disposition == TargetDisposition.CLEAN
    runner = LifecycleRunner(store, adapter)
    result = runner.run(make_test())
    assert result.functional == FunctionalVerdict.PASS


def test_queue_suspend_authorised_retry_and_terminate(store, adapter):
    q = SequentialQueue(store, adapter)
    q.enqueue(
        make_test(id="first"),
        make_test(id="second"),
    )
    # Force suspend after first by injecting cleanup withhold on first run only.
    adapter.inject(SimulatedFault.CLEANUP_UNSAFE)
    q.entries[0].test = make_test(
        id="first",
        prepare=[{"op": "mkdir", "path": "RAM:t/"}],
        cleanup=[{"op": "rmdir", "path": "RAM:t/"}],
    )
    results = q.run()
    assert len(results) == 1
    assert q.state == QueueState.SUSPENDED
    assert q.entries[1].status == "pending"

    # Retry without recovery must fail.
    with pytest.raises(PermissionError):
        q.authorised_retry(make_test(id="retry"))

    # Terminate without recovery: pending not classified as failures.
    q.terminate_without_recovery()
    assert q.state == QueueState.TERMINATED
    assert q.entries[1].status == "skipped_terminated"
    assert store.load_target("sim-target").disposition != TargetDisposition.CLEAN


def test_queue_authorised_retry_after_recovery(store, adapter):
    adapter.inject(SimulatedFault.CLEANUP_UNSAFE)
    q = SequentialQueue(store, adapter)
    q.enqueue(make_test(
        id="dirty",
        prepare=[{"op": "mkdir", "path": "RAM:t/"}],
        cleanup=[{"op": "rmdir", "path": "RAM:t/"}],
    ))
    q.run()
    assert q.state == QueueState.SUSPENDED

    adapter.clear_faults()
    store.record_recovery_verification("sim-target", True)
    store.record_operator_confirmation("sim-target", True)
    store.clear_taint("sim-target")
    retry = q.authorised_retry(make_test(id="retry-distinct"))
    assert retry.run_id != q.results[0].run_id
    assert retry.functional == FunctionalVerdict.PASS


def test_no_network_activity(adapter, runner):
    runner.run(make_test())
    assert adapter.network_attempted is False


def test_example_json_runs(runner):
    defn = load_test_file(EXAMPLE)
    result = runner.run(defn)
    assert result.functional == FunctionalVerdict.PASS
    assert result.infrastructure == InfrastructureOutcome.COMPLETED


def test_unknown_capability_and_write_effect_fail_closed(runner):
    r1 = runner.run(make_test(required_capabilities=["nope"]))
    assert r1.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    from atestframework.validate import ValidationError, validate_test_definition
    with pytest.raises(ValidationError):
        validate_test_definition(make_test(safety={"write_scope": "disk"}))


def test_new_runner_does_not_silently_reset_clean(state_dir, adapter):
    store = DispositionStore(state_dir)
    store.mark_tainted("sim-target", "prior")
    store2 = DispositionStore(state_dir)
    assert store2.load_target("sim-target").disposition == TargetDisposition.TAINTED
