from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
import threading
from pathlib import Path

import pytest

from atestframework.adapt.errors import AdapterError
from atestframework.adapt.protocol import TargetAdapter
from atestframework.adapt.simulated import SimulatedAdapter, SimulatedFault
from atestframework.disposition.store import (
    DispositionStore,
    OverlappingExecutionError,
    TargetDisposition,
)
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.model.load import load_test_definition, load_test_file
from atestframework.orchestrate.queue import QueueState, SequentialQueue
from atestframework.persist import set_fsync_hook
from atestframework.results.types import (
    CleanupDisposition,
    FunctionalVerdict,
    InfrastructureOutcome,
)
from atestframework.validate import ValidationError, validate_test_definition
from conftest import make_test

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "examples" / "tests" / "echo_pass.json"


def mutating(**kwargs):
    base = dict(
        required_capabilities=[
            "sim.echo", "sim.filesystem", "sim.baseline", "sim.cleanup",
        ],
        safety={"write_scope": "ram_volatile"},
        prepare=[{"op": "mkdir", "path": "RAM:atest/t/"}],
        cleanup=[{"op": "rmdir", "path": "RAM:atest/t/"}],
        cleanup_verify=[
            {"kind": "path_absent", "path": "RAM:atest/t/"},
            {"kind": "memory_restored"},
        ],
    )
    base.update(kwargs)
    return make_test(**base)


def test_at01_valid_minimal_lifecycle(runner, store):
    result = runner.run(make_test())
    assert result.functional == FunctionalVerdict.PASS
    assert result.infrastructure == InfrastructureOutcome.COMPLETED
    assert result.cleanup == CleanupDisposition.CLEANUP_NOT_REQUIRED
    stages = {s.stage: s.status for s in result.stages}
    assert stages[9] == "completed"
    assert (store.runs / result.run_id / "result.json").exists()
    data = json.loads((store.runs / result.run_id / "result.json").read_text())
    assert any(s["stage"] == 9 and s["status"] == "completed" for s in data["stages"])


def test_at02_missing_capability_fails_closed(runner):
    result = runner.run(make_test(
        required_capabilities=["sim.echo", "sim.baseline", "sim.missing"],
    ))
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert result.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert any(s.stage == 1 and s.status == "failed" for s in result.stages)


def test_at03_resource_gate_fail_at_stage_2(runner, adapter):
    adapter.free_bytes = 1000
    adapter.reserve_bytes = 900
    result = runner.run(make_test(resources={"min_free_bytes": 500, "max_scratch_bytes": 0}))
    assert result.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert any(s.stage == 2 and s.status == "failed" for s in result.stages)
    assert any(s.stage == 1 and s.status == "completed" for s in result.stages)


def test_r22_zero_adapter_calls_when_tainted(store, adapter):
    store.mark_tainted("sim-target", "prior")
    before = adapter.contact_count
    runner = LifecycleRunner(store, adapter)
    result = runner.run(make_test())
    assert adapter.contact_count == before
    assert result.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED


def test_distinct_historical_blocked_attempt_records(store, adapter):
    store.mark_tainted("sim-target", "prior")
    runner = LifecycleRunner(store, adapter)
    r1 = runner.run(make_test(id="blocked.one"))
    r2 = runner.run(make_test(id="blocked.two"))
    assert r1.run_id != r2.run_id
    assert (store.runs / r1.run_id / "result.json").exists()
    assert (store.runs / r2.run_id / "result.json").exists()


def test_at04_assertion_failure_independent_dimensions(runner):
    result = runner.run(mutating(
        execute=[{"op": "echo", "text": "nope"}],
        assertions=[{"kind": "output_equals", "value": "yes"}],
    ))
    assert result.functional == FunctionalVerdict.FAIL
    assert result.infrastructure == InfrastructureOutcome.COMPLETED
    assert result.cleanup == CleanupDisposition.CLEAN


def test_at05_link_drop_at_execute_taints(runner, adapter):
    adapter.inject(SimulatedFault.COMMS_STAGE_5)
    result = runner.run(mutating())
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
    result = runner.run(mutating())
    assert result.infrastructure == InfrastructureOutcome.COMMUNICATIONS_LOST
    assert any(s.stage == stage and s.status == "failed" for s in result.stages)
    assert result.tainted


def test_at06_cleanup_withheld_taints(runner, adapter):
    adapter.inject(SimulatedFault.CLEANUP_UNSAFE)
    result = runner.run(mutating())
    assert result.functional == FunctionalVerdict.PASS
    assert result.cleanup == CleanupDisposition.CLEANUP_WITHHELD
    assert result.tainted


def test_functional_pass_with_failed_cleanup(runner, adapter):
    adapter.inject(SimulatedFault.CLEANUP_FAIL)
    result = runner.run(mutating())
    assert result.functional == FunctionalVerdict.PASS
    assert result.cleanup == CleanupDisposition.CLEANUP_FAILED
    assert result.tainted


def test_functional_pass_then_comms_during_cleanup(runner, adapter):
    adapter.inject(SimulatedFault.COMMS_STAGE_8)
    result = runner.run(mutating())
    assert result.functional == FunctionalVerdict.PASS
    assert result.infrastructure == InfrastructureOutcome.COMMUNICATIONS_LOST
    assert result.cleanup == CleanupDisposition.UNCERTAIN
    assert result.tainted


def test_at07_durable_disposition_survives_restart(state_dir, adapter):
    store1 = DispositionStore(state_dir)
    runner1 = LifecycleRunner(store1, adapter)
    adapter.inject(SimulatedFault.COMMS_STAGE_5)
    r1 = runner1.run(mutating())
    assert r1.tainted
    store2 = DispositionStore(state_dir)
    runner2 = LifecycleRunner(store2, SimulatedAdapter())
    r2 = runner2.run(make_test())
    assert r2.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert store2.load_target("sim-target").disposition != TargetDisposition.CLEAN


def test_incomplete_run_detection_on_restart(state_dir):
    store = DispositionStore(state_dir)
    run_id = store.begin_execution("sim-target", "t.crash")
    # Simulate abandoned holder (dead PID).
    meta = store.in_progress / "sim-target.json"
    data = json.loads(meta.read_text(encoding="utf-8"))
    data["pid"] = 1_000_000_001
    meta.write_text(json.dumps(data), encoding="utf-8")
    store2 = DispositionStore(state_dir)
    found = store2.detect_incomplete()
    assert found and found[0]["run_id"] == run_id
    assert found[0]["holder"] == "abandoned"
    assert store2.load_target("sim-target").disposition == TargetDisposition.UNKNOWN


def test_result_write_failure_preserves_incomplete(runner, adapter, store):
    adapter.inject(SimulatedFault.RESULT_WRITE_FAIL)
    result = runner.run(make_test())
    assert result.infrastructure == InfrastructureOutcome.HOST_PERSISTENCE_FAILED
    assert (store.in_progress / "sim-target.lock").exists()
    assert not (store.runs / result.run_id / "result.json").exists()


def test_completion_record_failure_preserves_incomplete(runner, adapter, store):
    store.fail_completion_record = True
    result = runner.run(make_test())
    assert result.infrastructure == InfrastructureOutcome.HOST_PERSISTENCE_FAILED
    assert (store.in_progress / "sim-target.lock").exists()
    assert (store.runs / result.run_id / "result.json").exists()


def test_injected_fsync_failure(runner, store):
    import os as _os
    calls = {"n": 0}

    def boom(fd):
        calls["n"] += 1
        # Allow exclusive acquisition / marker writes; fail later persistence.
        if calls["n"] <= 3:
            _os.fsync(fd)
            return
        raise OSError(5, "injected fsync failure")

    set_fsync_hook(boom)
    try:
        result = runner.run(make_test())
        assert result.infrastructure == InfrastructureOutcome.HOST_PERSISTENCE_FAILED
        assert (store.in_progress / "sim-target.lock").exists()
    finally:
        set_fsync_hook(None)


def test_simultaneous_execution_acquisition(store):
    errors: list[BaseException] = []
    ok: list[str] = []

    def worker():
        try:
            rid = store.begin_execution("sim-target", "race")
            ok.append(rid)
        except BaseException as e:  # noqa: BLE001
            errors.append(e)

    t1 = threading.Thread(target=worker)
    t2 = threading.Thread(target=worker)
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    assert len(ok) == 1
    assert any(isinstance(e, OverlappingExecutionError) for e in errors)


def test_subprocess_interrupt_and_restart_detection(tmp_path):
    state = tmp_path / "state"
    ready = tmp_path / "ready.txt"
    script = tmp_path / "crash_runner.py"
    script.write_text(textwrap.dedent(f"""
        import os, sys, time
        sys.path.insert(0, {str(ROOT / "src")!r})
        from pathlib import Path
        from atestframework.adapt.simulated import SimulatedAdapter
        from atestframework.disposition.store import DispositionStore
        from atestframework.lifecycle.runner import LifecycleRunner
        from atestframework.model.load import load_test_definition

        store = DispositionStore(Path({str(state)!r}))
        ready = Path({str(ready)!r})

        class Boom(SimulatedAdapter):
            def execute(self, ops, *, max_scratch_bytes):
                # Progressive evidence from earlier stages must already be on disk.
                runs = list((store.runs).iterdir())
                assert runs, "run dir missing before crash"
                ev = runs[0] / "evidence"
                assert (ev / "03_baseline.json").exists()
                assert (ev / "04_prepare.json").exists()
                ready.write_text("ready", encoding="utf-8")
                os._exit(99)

        runner = LifecycleRunner(store, Boom())
        defn = load_test_definition({{
            "id": "crash",
            "description": "c",
            "environment": "cli_without_workbench",
            "required_capabilities": [
                "sim.echo", "sim.baseline", "sim.filesystem", "sim.cleanup"
            ],
            "resources": {{"min_free_bytes": 1, "max_scratch_bytes": 4096}},
            "safety": {{"write_scope": "ram_volatile"}},
            "prepare": [{{"op": "mkdir", "path": "RAM:atest/crash/"}}],
            "execute": [{{"op": "echo", "text": "x"}}],
            "assertions": [{{"kind": "always_pass"}}],
            "evidence": [{{"kind": "stdout"}}],
            "cleanup": [{{"op": "rmdir", "path": "RAM:atest/crash/"}}],
            "cleanup_verify": [
                {{"kind": "path_absent", "path": "RAM:atest/crash/"}},
                {{"kind": "memory_restored"}},
            ],
        }})
        runner.run(defn)
    """), encoding="utf-8")
    proc = subprocess.run([sys.executable, str(script)], check=False)
    assert proc.returncode == 99
    assert ready.exists()
    store = DispositionStore(state)
    # Host model: PID liveness is best-effort; Windows may reuse PIDs. Force the
    # interrupted child's marker to a dead PID before abandoned detection.
    meta = store.in_progress / "sim-target.json"
    assert meta.exists()
    data = json.loads(meta.read_text(encoding="utf-8"))
    data["pid"] = 1_000_000_001
    meta.write_text(json.dumps(data), encoding="utf-8")
    found = store.detect_incomplete()
    assert found
    assert found[0]["holder"] == "abandoned"
    assert store.load_target("sim-target").disposition == TargetDisposition.UNKNOWN
    run_dirs = list(store.runs.iterdir())
    assert run_dirs
    assert (run_dirs[0] / "evidence" / "03_baseline.json").exists()
    assert (run_dirs[0] / "evidence" / "04_prepare.json").exists()


def test_at08_sequential_queue_two_tests(store, adapter):
    q = SequentialQueue(store, adapter)
    q.enqueue(make_test(id="a"), make_test(id="b"))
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


def test_target_wide_queue_suspend_preserves_pending(store, adapter):
    store.mark_tainted("sim-target", "prior taint")
    q = SequentialQueue(store, adapter)
    q.enqueue(make_test(id="first"), make_test(id="second"))
    results = q.run()
    assert results == []
    assert q.state == QueueState.SUSPENDED
    assert all(e.status == "pending" for e in q.entries)


def test_suspended_queue_refuses_run(store, adapter):
    adapter.inject(SimulatedFault.CLEANUP_UNSAFE)
    q = SequentialQueue(store, adapter)
    q.enqueue(mutating(id="first"), make_test(id="second"))
    q.run()
    assert q.state == QueueState.SUSPENDED
    assert q.entries[1].status == "pending"
    with pytest.raises(RuntimeError, match="suspended"):
        q.run()


def test_failed_recovery_verification_blocks_resume(store, adapter):
    adapter.inject(SimulatedFault.CLEANUP_UNSAFE)
    q = SequentialQueue(store, adapter)
    q.enqueue(mutating(id="dirty"), make_test(id="next"))
    q.run()
    # Leave owned artefacts — recovery must fail.
    evidence = adapter.perform_recovery_checks()
    assert evidence["ok"] is False
    store.record_recovery_verification("sim-target", evidence, verified=False)
    store.record_operator_confirmation("sim-target", True)
    with pytest.raises(PermissionError):
        store.clear_taint("sim-target")
    with pytest.raises(PermissionError):
        q.authorised_resume()


def test_queue_authorised_resume_after_recovery(store, adapter):
    adapter.inject(SimulatedFault.CLEANUP_UNSAFE)
    q = SequentialQueue(store, adapter)
    q.enqueue(mutating(id="dirty"), make_test(id="next"))
    q.run()
    assert q.state == QueueState.SUSPENDED
    adapter.clear_faults()
    # Restore operational state for recovery checks.
    for p in list(adapter.owned_paths):
        adapter._reclaim_owned_under(p if p.endswith("/") else p)
    adapter.owned_paths.clear()
    adapter.allocations.clear()
    adapter.scratch_used_bytes = 0
    if adapter.baseline:
        adapter.free_bytes = adapter.baseline.free_bytes
    adapter.allocation_stopped = False
    evidence = adapter.perform_recovery_checks()
    assert evidence["ok"] is True
    assert evidence["infrastructure_restored"] is True
    store.record_recovery_verification("sim-target", evidence, verified=True)
    store.record_operator_confirmation("sim-target", True)
    store.clear_taint("sim-target")
    results = q.authorised_resume()
    assert any(r.test_id == "next" for r in results)


def test_queue_reconstruction_preserves_pending(store, adapter):
    adapter.inject(SimulatedFault.CLEANUP_UNSAFE)
    q = SequentialQueue(store, adapter)
    q.enqueue(mutating(id="dirty"), make_test(id="next"))
    q.run()
    q2 = SequentialQueue.load(store, adapter)
    assert q2.entries[1].status == "pending"
    assert q2.state == QueueState.SUSPENDED


def test_at09_exec_refused_validation():
    with pytest.raises(ValidationError, match="Area C"):
        make_test(execute=[{"op": "exec"}])


def test_at10_progressive_evidence_on_disk(runner, store):
    result = runner.run(make_test())
    assert list((store.runs / result.run_id / "evidence").glob("*.json"))
    assert (store.runs / result.run_id / "evidence_index.json").exists()


def test_evidence_failure_mid_stage_halts(runner, adapter):
    adapter.inject(SimulatedFault.EVIDENCE_TRANSFER_FAIL)
    result = runner.run(mutating())
    assert result.infrastructure == InfrastructureOutcome.EVIDENCE_TRANSFER_FAILED
    stages = {s.stage: s.status for s in result.stages}
    assert stages.get(4) == "failed" or stages.get(5) in {None, "skipped", "failed"}


def test_evidence_lost_on_reboot(runner, adapter, store):
    from atestframework.evidence.bundle import EvidenceBundle, EvidenceStatus
    adapter.inject(SimulatedFault.LOSE_EVIDENCE_ON_REBOOT)
    result = runner.run(make_test())
    assert result.infrastructure == InfrastructureOutcome.COMMUNICATIONS_LOST
    bundle = EvidenceBundle(store.runs / result.run_id)
    # Re-read index from disk written during the run.
    index = json.loads((store.runs / result.run_id / "evidence_index.json").read_text())
    assert any(e["status"] == EvidenceStatus.LOST.value for e in index)


def test_cleanup_refuses_foreign_artefacts(store):
    adapter = SimulatedAdapter(foreign_paths={"RAM:atest/foreign/"})
    adapter.paths.add("RAM:atest/foreign/")
    runner = LifecycleRunner(store, adapter)
    result = runner.run(mutating(
        cleanup=[{"op": "rmdir", "path": "RAM:atest/foreign/"}],
        cleanup_verify=[{"kind": "memory_restored"}],
    ))
    assert "RAM:atest/foreign/" in adapter.paths
    assert result.cleanup in {
        CleanupDisposition.CLEANUP_FAILED,
        CleanupDisposition.CLEANUP_WITHHELD,
    } or result.tainted


def test_foreign_create_collision_refused(runner, adapter):
    adapter.foreign_paths.add("RAM:atest/pre/")
    adapter.paths.add("RAM:atest/pre/")
    result = runner.run(mutating(
        prepare=[{"op": "mkdir", "path": "RAM:atest/pre/"}],
        cleanup=[{"op": "rmdir", "path": "RAM:atest/t/"}],
    ))
    assert "RAM:atest/pre/" not in adapter.owned_paths
    assert result.infrastructure == InfrastructureOutcome.SETUP_FAILED or result.tainted


def test_sibling_prefix_deletion_isolation(adapter):
    from atestframework.model.types import Operation
    adapter.prepare(
        (
            Operation(op="mkdir", args={"path": "RAM:atest/a/", "bytes": 100}),
            Operation(op="mkdir", args={"path": "RAM:atest/ab/", "bytes": 200}),
        ),
        max_scratch_bytes=4096,
    )
    adapter.cleanup((Operation(op="rmdir", args={"path": "RAM:atest/a/"}),))
    assert "RAM:atest/ab/" in adapter.owned_paths
    assert adapter.allocations.get("RAM:atest/ab/") == 200
    assert "RAM:atest/a/" not in adapter.owned_paths


def test_exact_resource_allocation_and_reclamation(adapter):
    from atestframework.model.types import Operation
    before = adapter.free_bytes
    adapter.prepare(
        (Operation(op="mkdir", args={"path": "RAM:atest/n/", "bytes": 123}),),
        max_scratch_bytes=1000,
    )
    assert adapter.allocations["RAM:atest/n/"] == 123
    assert adapter.scratch_used_bytes == 123
    assert adapter.free_bytes == before - 123
    adapter.cleanup((Operation(op="rmdir", args={"path": "RAM:atest/n/"}),))
    assert adapter.scratch_used_bytes == 0
    assert adapter.free_bytes == before
    assert not adapter.allocations


def test_zero_scratch_budget_blocks_allocation(runner):
    result = runner.run(mutating(
        resources={"min_free_bytes": 100, "max_scratch_bytes": 0},
        prepare=[{"op": "mkdir", "path": "RAM:atest/t/", "bytes": 1}],
    ))
    assert result.infrastructure == InfrastructureOutcome.RESOURCE_BREACH


def test_dirty_baseline_memory_prevents_clean(runner, adapter):
    result = runner.run(mutating(
        execute=[
            {"op": "echo", "text": "ok"},
            {"op": "consume_memory", "bytes": 1000},
        ],
        cleanup=[{"op": "rmdir", "path": "RAM:atest/t/"}],
        cleanup_verify=[{"kind": "memory_restored"}],
    ))
    assert result.cleanup == CleanupDisposition.CLEANUP_FAILED
    assert result.tainted


def test_ordinary_resource_budget_without_injected_breach(runner, adapter):
    result = runner.run(mutating(
        resources={"min_free_bytes": 100, "max_scratch_bytes": 100},
        prepare=[{"op": "mkdir", "path": "RAM:atest/t/", "bytes": 200}],
    ))
    assert result.infrastructure == InfrastructureOutcome.RESOURCE_BREACH
    assert result.tainted


def test_negative_allocation_refused(runner):
    with pytest.raises(ValidationError):
        mutating(prepare=[{"op": "mkdir", "path": "RAM:atest/t/", "bytes": -1}])


def test_non_ram_destination_refused():
    with pytest.raises(ValidationError, match="workspace|volume"):
        mutating(prepare=[{"op": "mkdir", "path": "SYS:Prefs/"}])


def test_invalid_programmatic_definition_and_ambiguous_path():
    with pytest.raises(ValidationError):
        load_test_definition({
            "id": "bad",
            "description": "d",
            "environment": "cli_without_workbench",
            "required_capabilities": ["sim.echo", "sim.baseline"],
            "safety": {"write_scope": "none", "mystery": 1},
            "execute": [{"op": "echo", "text": "x"}],
            "assertions": [{"kind": "always_pass"}],
        })
    with pytest.raises(ValidationError, match="ambiguous|empty|volume|control"):
        load_test_definition({
            "id": "bad2",
            "description": "d",
            "environment": "cli_without_workbench",
            "required_capabilities": [
                "sim.echo", "sim.baseline", "sim.filesystem", "sim.cleanup",
            ],
            "safety": {"write_scope": "ram_volatile"},
            "resources": {"min_free_bytes": 1, "max_scratch_bytes": 10},
            "prepare": [{"op": "mkdir", "path": "RAM:atest/foo/../../bar/"}],
            "execute": [{"op": "echo", "text": "x"}],
            "assertions": [{"kind": "always_pass"}],
            "cleanup": [{"op": "rmdir", "path": "RAM:atest/foo/../../bar/"}],
            "cleanup_verify": [{"kind": "memory_restored"}],
        })


def test_recovery_confirmation_alone_insufficient(store):
    store.mark_tainted("sim-target", "test")
    store.record_operator_confirmation("sim-target", True)
    with pytest.raises(PermissionError, match="verification"):
        store.clear_taint("sim-target")


def test_recovery_requires_evidence_and_confirmation(store, adapter):
    store.mark_tainted("sim-target", "test")
    evidence = adapter.perform_recovery_checks()
    store.record_recovery_verification("sim-target", evidence, verified=True)
    store.record_operator_confirmation("sim-target", True)
    store.clear_taint("sim-target")
    assert store.load_target("sim-target").disposition == TargetDisposition.CLEAN


def test_terminate_without_recovery_preserves_taint(store, adapter):
    adapter.inject(SimulatedFault.CLEANUP_UNSAFE)
    q = SequentialQueue(store, adapter)
    q.enqueue(mutating(id="first"), make_test(id="second"))
    q.run()
    q.terminate_without_recovery()
    assert q.entries[1].status == "skipped_terminated"
    assert store.load_target("sim-target").disposition != TargetDisposition.CLEAN


def test_runner_uses_adapter_contract(store):
    class Stub:
        def __init__(self):
            self.calls = []
            from atestframework.adapt.protocol import CapabilitySet, ResourceSnapshot, BaselineSnapshot
            self._caps = CapabilitySet(
                frozenset({"sim.echo", "sim.baseline", "sim.filesystem", "sim.cleanup"}),
                "cli_without_workbench", True,
            )
            self._res = ResourceSnapshot(8_000_000, 1_000_000)
            self._base = BaselineSnapshot(8_000_000, (), (), "cli_without_workbench")

        def probe_capabilities(self):
            self.calls.append("probe")
            return self._caps

        def read_resources(self):
            self.calls.append("resources")
            return self._res

        def capture_baseline(self):
            self.calls.append("baseline")
            return self._base

        def prepare(self, ops, *, max_scratch_bytes):
            self.calls.append("prepare")
            return {}

        def execute(self, ops, *, max_scratch_bytes):
            self.calls.append("execute")
            return {"output": "ok"}

        def signal_stage(self, stage):
            self.calls.append(f"stage{stage}")

        def fetch_evidence(self, kinds):
            self.calls.append("evidence")
            return {"stdout": "ok"}

        def cleanup(self, ops):
            self.calls.append("cleanup")
            return {}

        def cleanup_safe(self):
            return True, ""

        def state_view(self):
            from atestframework.adapt.protocol import AdapterStateView
            return AdapterStateView(8_000_000, (), (), "ok", 0)

        def verify_cleanup(self, baseline):
            return True, []

        def transfer_ok(self):
            return True

        def host_persist_ok(self):
            return True

        def result_write_ok(self):
            return True

        def perform_recovery_checks(self):
            return {
                "ok": True,
                "operational_ok": True,
                "infrastructure_restored": True,
            }

    stub = Stub()
    assert isinstance(stub, TargetAdapter)
    runner = LifecycleRunner(store, stub)  # type: ignore[arg-type]
    result = runner.run(make_test())
    assert result.functional == FunctionalVerdict.PASS
    assert "probe" in stub.calls and "resources" in stub.calls


def test_no_network_via_socket_guard(runner, adapter, monkeypatch):
    opened = []

    class BoomSocket:
        def __init__(self, *a, **k):
            opened.append(True)
            raise AssertionError("network socket opened")

    monkeypatch.setattr("socket.socket", BoomSocket)
    runner.run(make_test())
    assert opened == []


def test_cli_evidence_survives_exit(tmp_path):
    state = tmp_path / "host-state"
    test = tmp_path / "t.json"
    test.write_text(json.dumps({
        "id": "cli.sample",
        "description": "cli",
        "environment": "cli_without_workbench",
        "required_capabilities": ["sim.echo", "sim.baseline"],
        "resources": {"min_free_bytes": 1, "max_scratch_bytes": 0},
        "safety": {"write_scope": "none"},
        "prepare": [],
        "execute": [{"op": "echo", "text": "ok"}],
        "assertions": [{"kind": "output_equals", "value": "ok"}],
        "evidence": [{"kind": "stdout"}],
        "cleanup": [],
        "cleanup_verify": [],
    }), encoding="utf-8")
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src")
    proc = subprocess.run(
        [sys.executable, "-m", "atestframework.cli", str(test), "--state-dir", str(state)],
        cwd=str(ROOT), env=env, capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0
    runs = list((state / "runs").iterdir())
    assert runs
    assert (runs[0] / "result.json").exists()


def test_cli_unsuccessful_evidence_survives(tmp_path):
    state = tmp_path / "host-state"
    test = tmp_path / "t.json"
    test.write_text(json.dumps({
        "id": "cli.fail",
        "description": "cli",
        "environment": "cli_without_workbench",
        "required_capabilities": ["sim.echo", "sim.baseline"],
        "resources": {"min_free_bytes": 1, "max_scratch_bytes": 0},
        "safety": {"write_scope": "none"},
        "prepare": [],
        "execute": [{"op": "echo", "text": "x"}],
        "assertions": [{"kind": "always_fail"}],
        "evidence": [{"kind": "stdout"}],
        "cleanup": [],
        "cleanup_verify": [],
    }), encoding="utf-8")
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src")
    proc = subprocess.run(
        [sys.executable, "-m", "atestframework.cli", str(test), "--state-dir", str(state)],
        cwd=str(ROOT), env=env, capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 2
    assert list((state / "runs").iterdir())


def test_example_json_runs(runner):
    defn = load_test_file(EXAMPLE)
    result = runner.run(defn)
    assert result.functional == FunctionalVerdict.PASS


def test_failed_baseline_prevents_prepare(runner, adapter):
    adapter.inject(SimulatedFault.BASELINE_FAIL)
    result = runner.run(mutating())
    assert result.infrastructure == InfrastructureOutcome.SETUP_FAILED
    assert any(s.stage == 4 and s.status == "skipped" for s in result.stages)


def test_overlapping_execution_refused(store):
    store.begin_execution("sim-target", "a")
    with pytest.raises(OverlappingExecutionError):
        store.begin_execution("sim-target", "b")


def test_invalid_target_id_refused(store):
    with pytest.raises(ValueError, match="target_id"):
        store.begin_execution("../evil", "t")


def test_active_marker_not_cleared_by_recovery(store, adapter):
    store.begin_execution("sim-target", "live")
    store.mark_tainted("sim-target", "x")
    evidence = adapter.perform_recovery_checks()
    # Force verified flags even if operational state unclean.
    evidence = {
        **evidence,
        "ok": True,
        "operational_ok": True,
        "infrastructure_restored": True,
        "comms_clear": True,
        "reserve_ok": True,
        "verification_complete": True,
    }
    store.record_recovery_verification("sim-target", evidence, verified=True)
    store.record_operator_confirmation("sim-target", True)
    with pytest.raises(PermissionError, match="active"):
        store.clear_taint("sim-target")
    assert (store.in_progress / "sim-target.lock").exists()


def test_taint_persist_fails_while_result_succeeds(runner, adapter, store):
    """Durable taint failure must retain exclusion even if result.json is written."""
    store.fail_taint_persist = True
    adapter.inject(SimulatedFault.CLEANUP_UNSAFE)
    result = runner.run(mutating())
    assert result.tainted
    assert result.disposition_persist_failed
    assert result.infrastructure == InfrastructureOutcome.HOST_PERSISTENCE_FAILED
    assert (store.runs / result.run_id / "result.json").exists()
    assert (store.in_progress / "sim-target.lock").exists()
    assert not store.is_execution_fully_complete("sim-target", result.run_id)
    # Target record was not durably tainted, but exclusion blocks further runs.
    with pytest.raises(OverlappingExecutionError):
        store.begin_execution("sim-target", "next")


def test_completion_failure_not_mistaken_for_success(runner, adapter, store):
    store.fail_completion_record = True
    result = runner.run(make_test())
    assert (store.runs / result.run_id / "result.json").exists()
    data = json.loads((store.runs / result.run_id / "result.json").read_text())
    assert data["infrastructure"] == InfrastructureOutcome.HOST_PERSISTENCE_FAILED.value
    assert data["stages"][-1]["status"] == "failed"
    assert not store.is_execution_fully_complete("sim-target", result.run_id)
    marker = json.loads((store.runs / result.run_id / "marker.json").read_text())
    assert marker.get("status") != "completed"


def test_lock_without_metadata_refuses_recovery_removal(store, adapter):
    lock = store.in_progress / "sim-target.lock"
    fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    os.close(fd)
    assert store.marker_holder_state("sim-target") == "incomplete_metadata"
    store.detect_incomplete()
    assert store.load_target("sim-target").disposition == TargetDisposition.UNKNOWN
    evidence = adapter.perform_recovery_checks()
    store.record_recovery_verification("sim-target", evidence, verified=True)
    store.record_operator_confirmation("sim-target", True)
    with pytest.raises(PermissionError, match="complete holder metadata"):
        store.clear_taint("sim-target")
    assert lock.exists()


def test_queue_reload_preserves_completed_results(store, adapter):
    q = SequentialQueue(store, adapter)
    q.enqueue(make_test(id="first"), make_test(id="second"))
    results = q.run()
    assert len(results) == 2
    q2 = SequentialQueue.load(store, adapter)
    assert len(q2.results) == 2
    assert q2.results[0].test_id == "first"
    assert q2.results[1].test_id == "second"
    assert q2.results[0].functional == FunctionalVerdict.PASS
    # Subsequent save must not drop history.
    q2._persist()
    q3 = SequentialQueue.load(store, adapter)
    assert len(q3.results) == 2


def test_queue_interruption_during_first_entry(tmp_path):
    state = tmp_path / "state"
    script = tmp_path / "qcrash.py"
    script.write_text(textwrap.dedent(f"""
        import os, sys
        sys.path.insert(0, {str(ROOT / "src")!r})
        from pathlib import Path
        from atestframework.adapt.simulated import SimulatedAdapter
        from atestframework.disposition.store import DispositionStore
        from atestframework.model.load import load_test_definition
        from atestframework.orchestrate.queue import SequentialQueue

        def defn(tid, text):
            return load_test_definition({{
                "id": tid,
                "description": "c",
                "environment": "cli_without_workbench",
                "required_capabilities": ["sim.echo", "sim.baseline"],
                "resources": {{"min_free_bytes": 1, "max_scratch_bytes": 0}},
                "safety": {{"write_scope": "none"}},
                "prepare": [],
                "execute": [{{"op": "echo", "text": text}}],
                "assertions": [{{"kind": "always_pass"}}],
                "evidence": [],
                "cleanup": [],
                "cleanup_verify": [],
            }})

        class Boom(SimulatedAdapter):
            def execute(self, ops, *, max_scratch_bytes):
                os._exit(77)

        store = DispositionStore(Path({str(state)!r}))
        q = SequentialQueue(store, Boom())
        q.enqueue(defn("q.first", "x"), defn("q.second", "y"))
        q.run()
    """), encoding="utf-8")
    proc = subprocess.run([sys.executable, str(script)], check=False)
    assert proc.returncode == 77
    data = json.loads((state / "queue.json").read_text(encoding="utf-8"))
    # RUNNING was persisted before execution; not idle.
    assert data["state"] == "running"
    q = SequentialQueue.load(DispositionStore(state), SimulatedAdapter())
    assert q.state == QueueState.INCOMPLETE
    assert q.entries[1].status == "pending"


def test_recovery_refused_when_checks_fail(store, adapter):
    q = SequentialQueue(store, adapter)
    q.enqueue(make_test(id="pending"))
    q.state = QueueState.SUSPENDED
    q.suspend_reason = "test"
    # Insufficient reserve.
    adapter.free_bytes = adapter.reserve_bytes - 1
    evidence = adapter.perform_recovery_checks()
    assert evidence["reserve_ok"] is False
    assert evidence["ok"] is False
    with pytest.raises(PermissionError, match="reserve|recovery"):
        q.authorised_resume()
    # Unresolved communications fault.
    adapter.free_bytes = 8 * 1024 * 1024
    adapter.inject(SimulatedFault.COMMS_STAGE_5)
    evidence2 = adapter.perform_recovery_checks()
    assert evidence2["comms_clear"] is False
    with pytest.raises(PermissionError, match="communications|recovery"):
        q.authorised_resume()
    # Missing required verification fields.
    store.record_recovery_verification(
        "sim-target",
        {"ok": True, "operational_ok": True, "infrastructure_restored": True},
        verified=True,
    )
    assert store.load_target("sim-target").recovery_verified is False
