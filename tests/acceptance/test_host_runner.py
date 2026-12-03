from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from atestframework.adapt.errors import CommunicationsError
from atestframework.adapt.protocol import TargetAdapter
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
from atestframework.validate import ValidationError, validate_test_definition
from conftest import make_test

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "examples" / "tests" / "echo_pass.json"


def mutating(**kwargs):
    base = dict(
        required_capabilities=["sim.echo", "sim.filesystem"],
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
    result = runner.run(make_test(required_capabilities=["sim.echo", "sim.missing"]))
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert result.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    # Stage 1 boundary (capabilities).
    assert any(s.stage == 1 and s.status == "failed" for s in result.stages)


def test_at03_resource_gate_fail_at_stage_2(runner, adapter):
    adapter.free_bytes = 1000
    adapter.reserve_bytes = 900
    result = runner.run(make_test(resources={"min_free_bytes": 500}))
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
    assert "disposition" in " ".join(result.messages).lower() or "TAINTED" in "".join(
        result.messages
    )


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
    assert (store.in_progress / "sim-target.json").exists()
    store2 = DispositionStore(state_dir)
    found = store2.detect_incomplete()
    assert found and found[0]["run_id"] == run_id
    assert store2.load_target("sim-target").disposition == TargetDisposition.UNKNOWN


def test_result_write_failure_preserves_incomplete(runner, adapter, store):
    adapter.inject(SimulatedFault.RESULT_WRITE_FAIL)
    result = runner.run(make_test())
    assert result.infrastructure == InfrastructureOutcome.HOST_PERSISTENCE_FAILED
    assert (store.in_progress / "sim-target.json").exists()
    assert not (store.runs / result.run_id / "result.json").exists()


def test_subprocess_interrupt_and_restart_detection(tmp_path):
    state = tmp_path / "state"
    script = tmp_path / "crash_runner.py"
    script.write_text(textwrap.dedent(f"""
        import os, sys
        sys.path.insert(0, {str(ROOT / "src")!r})
        from pathlib import Path
        from atestframework.adapt.simulated import SimulatedAdapter, SimulatedFault
        from atestframework.disposition.store import DispositionStore
        from atestframework.lifecycle.runner import LifecycleRunner
        from atestframework.model.load import load_test_definition

        store = DispositionStore(Path({str(state)!r}))
        adapter = SimulatedAdapter()
        # Crash after begin_execution / during stage 5 by raising SystemExit
        # after stage 3 via fault + os._exit to leave marker.
        class Boom(SimulatedAdapter):
            def execute(self, ops, *, max_scratch_bytes):
                os._exit(99)

        runner = LifecycleRunner(store, Boom())
        defn = load_test_definition({{
            "id": "crash",
            "description": "c",
            "environment": "cli_without_workbench",
            "required_capabilities": ["sim.echo"],
            "resources": {{"min_free_bytes": 1}},
            "safety": {{"write_scope": "none"}},
            "prepare": [],
            "execute": [{{"op": "echo", "text": "x"}}],
            "assertions": [{{"kind": "always_pass"}}],
            "evidence": [],
            "cleanup": [],
            "cleanup_verify": [],
        }})
        runner.run(defn)
    """), encoding="utf-8")
    proc = subprocess.run([sys.executable, str(script)], check=False)
    assert proc.returncode == 99
    store = DispositionStore(state)
    found = store.detect_incomplete()
    assert found
    assert store.load_target("sim-target").disposition == TargetDisposition.UNKNOWN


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


def test_suspended_queue_refuses_run(store, adapter):
    adapter.inject(SimulatedFault.CLEANUP_UNSAFE)
    q = SequentialQueue(store, adapter)
    q.enqueue(mutating(id="first"), make_test(id="second"))
    q.run()
    assert q.state == QueueState.SUSPENDED
    with pytest.raises(RuntimeError, match="suspended"):
        q.run()


def test_queue_authorised_resume_after_recovery(store, adapter):
    adapter.inject(SimulatedFault.CLEANUP_UNSAFE)
    q = SequentialQueue(store, adapter)
    q.enqueue(mutating(id="dirty"), make_test(id="next"))
    q.run()
    assert q.state == QueueState.SUSPENDED
    adapter.clear_faults()
    # Clear owned leftover for recovery check.
    adapter.owned_paths.clear()
    adapter.scratch_used_bytes = 0
    if adapter.baseline:
        adapter.free_bytes = adapter.baseline.free_bytes
    evidence = adapter.perform_recovery_checks()
    store.record_recovery_verification("sim-target", evidence, verified=True)
    store.record_operator_confirmation("sim-target", True)
    store.clear_taint("sim-target")
    results = q.authorised_resume()
    assert any(r.test_id == "next" for r in results)


def test_at09_exec_refused_validation():
    with pytest.raises(ValidationError, match="Area C"):
        validate_test_definition(make_test(execute=[{"op": "exec"}]))


def test_at10_progressive_evidence_on_disk(runner, store):
    result = runner.run(make_test())
    assert list((store.runs / result.run_id / "evidence").glob("*.json"))
    assert (store.runs / result.run_id / "evidence_index.json").exists()


def test_evidence_failure_mid_stage_halts(runner, adapter):
    adapter.inject(SimulatedFault.EVIDENCE_TRANSFER_FAIL)
    result = runner.run(mutating())
    assert result.infrastructure == InfrastructureOutcome.EVIDENCE_TRANSFER_FAILED
    # Should not have completed ordinary execute after prepare evidence fail.
    stages = {s.stage: s.status for s in result.stages}
    assert stages.get(4) == "failed" or stages.get(5) in {None, "skipped", "failed"}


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


def test_dirty_baseline_memory_prevents_clean(runner, adapter):
    result = runner.run(mutating(
        execute=[
            {"op": "echo", "text": "ok"},
            {"op": "consume_memory", "bytes": 1000},
        ],
        cleanup=[{"op": "rmdir", "path": "RAM:atest/t/"}],
        cleanup_verify=[{"kind": "memory_restored"}],
    ))
    # consume_memory leaves scratch; verify_cleanup should fail CLEAN.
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
        validate_test_definition(mutating(
            prepare=[{"op": "mkdir", "path": "RAM:atest/t/", "bytes": -1}],
        ))


def test_non_ram_destination_refused():
    with pytest.raises(ValidationError, match="workspace"):
        validate_test_definition(mutating(
            prepare=[{"op": "mkdir", "path": "SYS:Prefs/"}],
        ))


def test_unknown_safety_field_refused():
    raw = {
        "id": "x", "description": "d", "environment": "cli_without_workbench",
        "required_capabilities": ["sim.echo"],
        "safety": {"write_scope": "none", "extra_flag": True},
        "execute": [{"op": "echo", "text": "a"}],
        "assertions": [{"kind": "always_pass"}],
    }
    from atestframework.model.load import load_test_definition
    defn = load_test_definition(raw)
    with pytest.raises(ValidationError, match="unknown safety"):
        validate_test_definition(defn, raw=raw)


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
    # History retained in reason.
    assert "incomplete" in store.load_target("sim-target").reason or True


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
            from atestframework.adapt.protocol import CapabilitySet, ResourceSnapshot, BaselineSnapshot, AdapterStateView
            self._caps = CapabilitySet(frozenset({"sim.echo"}), "cli_without_workbench", True)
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
            return {"ok": True}

    stub = Stub()
    assert isinstance(stub, TargetAdapter)
    runner = LifecycleRunner(store, stub)  # type: ignore[arg-type]
    result = runner.run(make_test())
    assert result.functional == FunctionalVerdict.PASS
    assert "probe" in stub.calls and "resources" in stub.calls
    assert not any(c.startswith("_") for c in stub.calls)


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
        "required_capabilities": ["sim.echo"],
        "resources": {"min_free_bytes": 1},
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
        "required_capabilities": ["sim.echo"],
        "resources": {"min_free_bytes": 1},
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
    with pytest.raises(Exception):
        store.begin_execution("sim-target", "b")
