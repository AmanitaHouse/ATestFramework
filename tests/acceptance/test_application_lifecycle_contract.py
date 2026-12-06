"""Positive and negative regressions for DAEMON_LIFECYCLE_ACCEPTANCE_CONTRACT."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest

from atestframework.adapt.simulated import (
    LIFECYCLE_SCENARIO_CLEANUP_FAIL,
    LIFECYCLE_SCENARIO_CRASH_AFTER_PROTOCOL,
    LIFECYCLE_SCENARIO_CRASH_DURING_CLEANUP,
    LIFECYCLE_SCENARIO_EXCESSIVE_TOLERANCE,
    LIFECYCLE_SCENARIO_FABRICATED_UNBOUND,
    LIFECYCLE_SCENARIO_MISSING_HEALTH,
    LIFECYCLE_SCENARIO_OK,
    LIFECYCLE_SCENARIO_OMIT_OWNED_PATHS,
    LIFECYCLE_SCENARIO_PORT_CLOSED_WITHOUT_ORDERLY,
    LIFECYCLE_SCENARIO_WRONG_BASELINE,
    SimulatedAdapter,
)
from atestframework.disposition.store import TargetDisposition
from atestframework.extensions import clear_extensions, register_assertion, register_operation
from atestframework.lifecycle.application_lifecycle import (
    EvidenceProvenance,
    LifecycleEvidenceBinding,
    VerificationStage,
    seal_lifecycle_objective_authorisation,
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


def _haystack(result) -> str:
    stage_details = " ".join((s.detail or "") for s in result.stages)
    return " ".join(
        [result.taint_reason or "", stage_details, *result.messages]
    ).lower()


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
    assert expect_substr.lower() in _haystack(result)
    assert store.load_target("sim-target").disposition == disposition


def test_fabricated_unbound_lifecycle_evidence_refused(store):
    adapter = SimulatedAdapter(lifecycle_scenario=LIFECYCLE_SCENARIO_FABRICATED_UNBOUND)
    runner = LifecycleRunner(store, adapter)
    result = runner.run(
        _lifecycle_def(
            execute=[
                {
                    "op": "observe_application_lifecycle",
                    "scenario": LIFECYCLE_SCENARIO_FABRICATED_UNBOUND,
                }
            ],
        )
    )
    assert result.functional == FunctionalVerdict.FAIL
    assert result.tainted
    assert "mismatch" in _haystack(result) or "unbound" in _haystack(result)
    # Dimension separation: infrastructure completed the host path.
    assert result.infrastructure in {
        InfrastructureOutcome.COMPLETED,
        InfrastructureOutcome.NOT_ATTEMPTED,
    }


def test_crash_during_or_after_cleanup(store):
    adapter = SimulatedAdapter(lifecycle_scenario=LIFECYCLE_SCENARIO_CRASH_DURING_CLEANUP)
    runner = LifecycleRunner(store, adapter)
    result = runner.run(
        _lifecycle_def(
            execute=[
                {
                    "op": "observe_application_lifecycle",
                    "scenario": LIFECYCLE_SCENARIO_CRASH_DURING_CLEANUP,
                }
            ],
        )
    )
    assert result.functional == FunctionalVerdict.FAIL
    assert result.tainted
    assert "software failure" in _haystack(result) or "crash" in _haystack(result)
    assert store.load_target("sim-target").disposition == TargetDisposition.TAINTED
    # Cleanup dimension remains distinct from functional FAIL.
    assert result.cleanup in {
        CleanupDisposition.CLEANUP_FAILED,
        CleanupDisposition.CLEAN,
        CleanupDisposition.UNCERTAIN,
    }


def test_omitted_owned_paths_fail_closed(store):
    adapter = SimulatedAdapter(lifecycle_scenario=LIFECYCLE_SCENARIO_OMIT_OWNED_PATHS)
    runner = LifecycleRunner(store, adapter)
    result = runner.run(
        _lifecycle_def(
            execute=[
                {
                    "op": "observe_application_lifecycle",
                    "scenario": LIFECYCLE_SCENARIO_OMIT_OWNED_PATHS,
                }
            ],
        )
    )
    assert result.functional == FunctionalVerdict.FAIL
    assert "omitted" in _haystack(result)
    assert store.load_target("sim-target").disposition == TargetDisposition.UNKNOWN


def test_incorrect_baseline_and_excessive_tolerance(store):
    adapter = SimulatedAdapter(lifecycle_scenario=LIFECYCLE_SCENARIO_WRONG_BASELINE)
    runner = LifecycleRunner(store, adapter)
    wrong = runner.run(
        _lifecycle_def(
            execute=[
                {
                    "op": "observe_application_lifecycle",
                    "scenario": LIFECYCLE_SCENARIO_WRONG_BASELINE,
                }
            ],
        )
    )
    assert wrong.functional == FunctionalVerdict.FAIL
    assert "baseline" in _haystack(wrong)

    adapter2 = SimulatedAdapter(
        lifecycle_scenario=LIFECYCLE_SCENARIO_EXCESSIVE_TOLERANCE,
        lifecycle_auth_max_tolerance=0,
    )
    runner2 = LifecycleRunner(store, adapter2)
    # Fresh store target already tainted from prior run — use new store via fixture pattern.
    from atestframework.disposition.store import DispositionStore

    store2 = DispositionStore(Path(store.root).parent / "life-tol")
    runner2 = LifecycleRunner(store2, adapter2)
    excess = runner2.run(
        _lifecycle_def(
            execute=[
                {
                    "op": "observe_application_lifecycle",
                    "scenario": LIFECYCLE_SCENARIO_EXCESSIVE_TOLERANCE,
                }
            ],
        )
    )
    assert excess.functional == FunctionalVerdict.FAIL
    assert "tolerance" in _haystack(excess)


def test_missing_lifecycle_authorisation_blocked(store):
    adapter = SimulatedAdapter(seal_lifecycle_authorisation_ok=False)
    runner = LifecycleRunner(store, adapter)
    result = runner.run(_lifecycle_def())
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert result.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert "authorisation" in _haystack(result)


def test_mismatched_lifecycle_authorisation_target(store):
    adapter = SimulatedAdapter(lifecycle_auth_target_id="other-target")
    runner = LifecycleRunner(store, adapter)
    result = runner.run(_lifecycle_def())
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert result.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert "target" in _haystack(result)


def test_mismatched_lifecycle_authorisation_test_id(store):
    adapter = SimulatedAdapter(lifecycle_auth_test_id="not.this.test")
    runner = LifecycleRunner(store, adapter)
    result = runner.run(_lifecycle_def())
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert result.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED


def test_explicit_authorisation_ops_mismatch(store):
    auth = seal_lifecycle_objective_authorisation(
        objective_id="objective.lifecycle.sim",
        target_id="sim-target",
        session_id="session.lifecycle.sim",
        test_id="lifecycle.contract.sample",
        permitted_operations=[
            {"op": "observe_application_lifecycle", "args": {"scenario": "other"}},
        ],
        fictional=True,
    )
    adapter = SimulatedAdapter()
    runner = LifecycleRunner(store, adapter)
    result = runner.run(_lifecycle_def(), lifecycle_authorisation=auth)
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert result.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert "not permitted" in _haystack(result)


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
            "resources": {"observed": False, "tolerance_bytes": 0},
            "provenance": EvidenceProvenance.SIMULATED.value,
            "verification_stage": VerificationStage.EXECUTE.value,
            "adapter_declared_success": True,
        },
        binding=LifecycleEvidenceBinding(
            run_id="r1",
            objective_id="o1",
            target_id="t1",
            session_id="s1",
            allow_simulated=True,
        ),
    )
    assert any("insufficient" in i or "not completed" in i for i in issues)
    assert any("target-health" in i for i in issues)
    assert any("unbound" in i or "mismatch" in i for i in issues)


def test_malformed_evidence_types_fail_closed():
    issues = validate_application_lifecycle_evidence(
        {
            "startup": {"completed": 1, "observer": "x"},
            "readiness": {"completed": True, "observer": "x"},
            "execution": {"completed": True, "observer": "x"},
            "shutdown": {"completed": True, "observer": "x"},
            "reclamation": {"completed": True, "observer": "x"},
            "target_health": {
                "observed": True,
                "healthy": True,
                "software_failure_detected": False,
            },
            "termination": {
                "observed": True,
                "classification": "ORDERLY",
                "orderly_shutdown_acknowledged": True,
                "listen_port_open": False,
            },
            "filesystem": {"observed": True, "owned_paths": [], "still_present": []},
            "resources": {
                "observed": True,
                "baseline_free_bytes": True,
                "final_free_bytes": 1,
                "tolerance_bytes": 0,
            },
            "provenance": EvidenceProvenance.SIMULATED.value,
            "verification_stage": VerificationStage.EXECUTE.value,
            "run_id": "r",
            "objective_id": "o",
            "target_id": "t",
            "session_id": "s",
        },
        binding=LifecycleEvidenceBinding(
            run_id="r",
            objective_id="o",
            target_id="t",
            session_id="s",
            allow_simulated=True,
        ),
    )
    assert any("malformed" in i for i in issues)


def test_consumer_registered_ops_under_lifecycle_capability(store):
    """Objective-scoped admission of consumer-defined ops/assertions (generic).

    Trusted consumer extensions remain outside any sandbox guarantee.
    """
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


@dataclass
class _NonFictionalLifecycleAdapter(SimulatedAdapter):
    """Harness double for non-fictional lifecycle admission regressions."""

    def probe_capabilities(self):
        from atestframework.adapt.protocol import CapabilitySet

        base = super().probe_capabilities()
        return CapabilitySet(
            capabilities=base.capabilities,
            environment=base.environment,
            fictional=False,
        )

    def physical_contact_allowed(self) -> bool:
        return True

    def read_resources(self):
        snap = super().read_resources()
        snap.verified = True
        return snap


def test_non_fictional_requires_external_authorisation(store):
    adapter = _NonFictionalLifecycleAdapter(lifecycle_observed_provenance=True)
    runner = LifecycleRunner(store, adapter)
    blocked = runner.run(_lifecycle_def())
    assert blocked.functional == FunctionalVerdict.NOT_EXECUTED
    assert blocked.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert "externally supplied" in _haystack(blocked)

    auth = seal_lifecycle_objective_authorisation(
        objective_id="objective.lifecycle.live",
        target_id="sim-target",
        session_id="session.lifecycle.live",
        test_id="lifecycle.contract.sample",
        permitted_execute=[
            {
                "op": "observe_application_lifecycle",
                "args": {"scenario": LIFECYCLE_SCENARIO_OK},
            }
        ],
        fictional=False,
    )
    from atestframework.disposition.store import DispositionStore

    store2 = DispositionStore(Path(store.root).parent / "life-nf")
    adapter2 = _NonFictionalLifecycleAdapter(lifecycle_observed_provenance=True)
    runner2 = LifecycleRunner(store2, adapter2)
    ok = runner2.run(_lifecycle_def(), lifecycle_authorisation=auth)
    assert ok.functional == FunctionalVerdict.PASS
    assert not ok.tainted


def test_omitted_paths_fail_in_execute_and_final_bundles(store):
    adapter = SimulatedAdapter(lifecycle_scenario=LIFECYCLE_SCENARIO_OMIT_OWNED_PATHS)
    runner = LifecycleRunner(store, adapter)
    result = runner.run(
        _lifecycle_def(
            execute=[
                {
                    "op": "observe_application_lifecycle",
                    "scenario": LIFECYCLE_SCENARIO_OMIT_OWNED_PATHS,
                }
            ],
        )
    )
    assert result.functional == FunctionalVerdict.FAIL
    assert "omitted" in _haystack(result)


def test_unsupported_observed_provenance_without_artefacts(store):
    # Fictional authorisation must refuse OBSERVED provenance claims.
    adapter = SimulatedAdapter(lifecycle_observed_provenance=True)
    runner = LifecycleRunner(store, adapter)
    result = runner.run(_lifecycle_def())
    assert result.functional == FunctionalVerdict.FAIL
    assert "observed provenance" in _haystack(result)

    issues = validate_application_lifecycle_evidence(
        {
            "startup": {"completed": True, "observer": "x"},
            "readiness": {"completed": True, "observer": "x"},
            "execution": {"completed": True, "observer": "x"},
            "shutdown": {"completed": True, "observer": "x"},
            "reclamation": {"completed": True, "observer": "x"},
            "target_health": {
                "observed": True,
                "healthy": True,
                "software_failure_detected": False,
                "observer": "x",
            },
            "termination": {
                "observed": True,
                "classification": "ORDERLY",
                "orderly_shutdown_acknowledged": True,
                "listen_port_open": False,
                "observer": "x",
            },
            "filesystem": {
                "observed": True,
                "owned_paths": ["RAM:atest/lifecycle-session/"],
                "still_present": [],
                "observer": "x",
            },
            "resources": {
                "observed": True,
                "baseline_free_bytes": 1,
                "final_free_bytes": 1,
                "tolerance_bytes": 0,
                "observer": "x",
            },
            "provenance": EvidenceProvenance.OBSERVED.value,
            "verification_stage": VerificationStage.EXECUTE.value,
            "run_id": "r",
            "objective_id": "o",
            "target_id": "t",
            "session_id": "s",
            "session_owned_paths": ["RAM:atest/lifecycle-session/"],
            "observation_artefacts": [],
        },
        binding=LifecycleEvidenceBinding(
            run_id="r",
            objective_id="o",
            target_id="t",
            session_id="s",
            allow_simulated=False,
        ),
        authoritative_owned_paths=["RAM:atest/lifecycle-session/"],
        framework_baseline_free_bytes=1,
    )
    assert any("artefact" in i for i in issues)


def test_failed_final_evidence_persistence_refuses_success(store):
    adapter = SimulatedAdapter(lifecycle_block_final_persist=True)
    runner = LifecycleRunner(store, adapter)
    result = runner.run(_lifecycle_def())
    assert result.functional == FunctionalVerdict.FAIL
    assert result.tainted
    assert "not durably persisted" in _haystack(result)
    assert result.infrastructure in {
        InfrastructureOutcome.EVIDENCE_TRANSFER_FAILED,
        InfrastructureOutcome.HOST_PERSISTENCE_FAILED,
        InfrastructureOutcome.COMPLETED,
    }
