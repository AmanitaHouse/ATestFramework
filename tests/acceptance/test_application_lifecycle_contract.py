"""Positive and negative regressions for DAEMON_LIFECYCLE_ACCEPTANCE_CONTRACT."""

from __future__ import annotations

import pytest

from atestframework.adapt.simulated import (
    LIFECYCLE_SCENARIO_CLEANUP_FAIL,
    LIFECYCLE_SCENARIO_CRASH_AFTER_PROTOCOL,
    LIFECYCLE_SCENARIO_MISSING_HEALTH,
    LIFECYCLE_SCENARIO_OK,
    LIFECYCLE_SCENARIO_PORT_CLOSED_WITHOUT_ORDERLY,
    SimulatedAdapter,
)
from atestframework.disposition.store import TargetDisposition
from atestframework.extensions import clear_extensions, register_assertion, register_operation
from atestframework.lifecycle.application_lifecycle import (
    validate_application_lifecycle_evidence,
)
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.results.types import (
    CleanupDisposition,
    FunctionalVerdict,
    InfrastructureOutcome,
)
from atestframework.validate import ValidationError, validate_test_definition
from conftest import make_test


def _lifecycle_def(**overrides):
    base = dict(
        id="lifecycle.contract.sample",
        description="application lifecycle contract sample",
        required_capabilities=[
            "lifecycle.application",
            "sim.echo",
            "sim.baseline",
            "sim.cleanup",
            "sim.filesystem",
        ],
        safety={"write_scope": "ram_volatile"},
        resources={"min_free_bytes": 100, "max_scratch_bytes": 65536},
        prepare=[],
        execute=[{"op": "observe_application_lifecycle", "scenario": LIFECYCLE_SCENARIO_OK}],
        assertions=[{"kind": "output_equals", "value": "LIFECYCLE_PROTOCOL_OK"}],
        evidence=[
            {"kind": "stdout"},
            {"kind": "application_lifecycle"},
            {"kind": "baseline"},
        ],
        cleanup=[],
        cleanup_verify=[],
    )
    base.update(overrides)
    return make_test(**base)


def test_definition_allows_empty_cleanup_for_lifecycle():
    defn = _lifecycle_def()
    validate_test_definition(defn)
    assert defn.cleanup == ()
    assert defn.cleanup_verify == ()


def test_lifecycle_refuses_micro_app_mix():
    with pytest.raises(ValidationError, match="cannot mix with confined micro-app"):
        validate_test_definition(
            _lifecycle_def(
                execute=[{"op": "observe_confined_shell_app"}],
            )
        )


def test_positive_orderly_lifecycle_pass(store):
    adapter = SimulatedAdapter()
    runner = LifecycleRunner(store, adapter)
    result = runner.run(_lifecycle_def())
    assert result.functional == FunctionalVerdict.PASS
    assert result.infrastructure == InfrastructureOutcome.COMPLETED
    assert result.cleanup == CleanupDisposition.CLEAN
    assert not result.tainted
    assert store.load_target("sim-target").disposition == TargetDisposition.CLEAN


@pytest.mark.parametrize(
    "scenario,expect_substr,disposition",
    [
        (
            LIFECYCLE_SCENARIO_CRASH_AFTER_PROTOCOL,
            "software failure",
            TargetDisposition.TAINTED,
        ),
        (
            LIFECYCLE_SCENARIO_PORT_CLOSED_WITHOUT_ORDERLY,
            "without orderly",
            TargetDisposition.TAINTED,
        ),
        (
            LIFECYCLE_SCENARIO_CLEANUP_FAIL,
            "still present",
            TargetDisposition.TAINTED,
        ),
        (
            LIFECYCLE_SCENARIO_MISSING_HEALTH,
            "target-health",
            TargetDisposition.UNKNOWN,
        ),
    ],
)
def test_negative_lifecycle_scenarios(store, scenario, expect_substr, disposition):
    adapter = SimulatedAdapter(lifecycle_scenario=scenario)
    runner = LifecycleRunner(store, adapter)
    result = runner.run(
        _lifecycle_def(
            execute=[{"op": "observe_application_lifecycle", "scenario": scenario}],
        )
    )
    assert result.functional == FunctionalVerdict.FAIL
    assert result.tainted
    stage6 = next(s for s in result.stages if s.stage == 6)
    haystack = " ".join(
        [
            result.taint_reason or "",
            stage6.detail or "",
            *result.messages,
        ]
    ).lower()
    assert expect_substr.lower() in haystack
    assert store.load_target("sim-target").disposition == disposition


def test_adapter_declared_success_insufficient_without_phases():
    issues = validate_application_lifecycle_evidence(
        {
            "startup": {"completed": False, "observer": "x"},
            "readiness": {"completed": False, "observer": "x"},
            "execution": {"completed": False, "observer": "x"},
            "shutdown": {"completed": False, "observer": "x"},
            "reclamation": {"completed": False, "observer": "x"},
            "target_health": {
                "observed": False,
                "healthy": False,
                "software_failure_detected": False,
            },
            "termination": {
                "observed": False,
                "classification": "UNKNOWN",
            },
            "filesystem": {"observed": False},
            "resources": {"observed": False},
            "adapter_declared_success": True,
        }
    )
    assert any("insufficient" in i or "not completed" in i for i in issues)
    assert any("target-health" in i for i in issues)


def test_consumer_registered_ops_under_lifecycle_capability(store):
    """Objective-scoped admission of consumer-defined ops/assertions (generic)."""
    clear_extensions()

    def _sim(adapter, op, *, phase, max_scratch_bytes, cleanup_mode, outputs):
        from atestframework.adapt.simulated import LIFECYCLE_SCENARIO_OK

        life = adapter._simulate_application_lifecycle(
            LIFECYCLE_SCENARIO_OK, max_scratch_bytes=max_scratch_bytes
        )
        adapter.last_lifecycle_evidence = life
        adapter.last_output = "CONSUMER_PROTOCOL_OK"
        adapter.last_rc = 0
        outputs.append(adapter.last_output)

    def _eval(spec, output, view, observation):
        return (output == "CONSUMER_PROTOCOL_OK", "consumer assertion")

    register_operation(
        "consumer_lifecycle_probe",
        capability="lifecycle.application",
        mutating=True,
        write_scope="ram_volatile",
        simulate=_sim,
    )
    register_assertion("consumer_lifecycle_ok", evaluate=_eval)
    try:
        adapter = SimulatedAdapter()
        runner = LifecycleRunner(store, adapter)
        result = runner.run(
            _lifecycle_def(
                execute=[{"op": "consumer_lifecycle_probe"}],
                assertions=[{"kind": "consumer_lifecycle_ok"}],
            )
        )
        assert result.functional == FunctionalVerdict.PASS
        assert not result.tainted
    finally:
        clear_extensions()


def test_empty_cleanup_list_still_runs_for_stateful_lifecycle(store):
    adapter = SimulatedAdapter()
    runner = LifecycleRunner(store, adapter)
    result = runner.run(_lifecycle_def(cleanup=[], cleanup_verify=[]))
    assert any(s.stage == 8 and s.status == "completed" for s in result.stages)
    assert result.cleanup == CleanupDisposition.CLEAN
