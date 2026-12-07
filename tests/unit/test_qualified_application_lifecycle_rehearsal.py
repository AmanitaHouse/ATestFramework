"""Offline gate for ADR-0015 bounded qualified lifecycle adoption."""

from __future__ import annotations

from dataclasses import replace

import pytest

from atestframework.adapt.application_ready_baseline import (
    APPLICATION_READY_ADMISSION_SCHEMA,
    ApplicationReadyBaselineAdmission,
    ApplicationReadyBaselineError,
)
from atestframework.adapt.simulated import SimulatedAdapter
from atestframework.qualification_profile import (
    AMIGAOS31_A4000_DISPOSABLE_PROFILE,
    UNIDENTIFIED_ALLOCATION_CLASSIFICATION,
    assess_application_reclamation,
    assess_initialisation,
    assess_qualification_cycles,
)
from atestframework.qualification_rehearsal import (
    QualifiedApplicationLifecycleRehearsal,
    RehearsalHalt,
    clean_framework_resource_observation,
    default_rehearsal_identity,
    run_offline_rehearsal,
)

COLD = {"total_free": 5_000_000, "chip_free": 2_000_000, "fast_free": 3_000_000}
AFTER_INIT = {
    "total_free": 4_998_640,
    "chip_free": 1_998_960,
    "fast_free": 2_999_680,
}
STABLE_ENDS = [dict(AFTER_INIT) for _ in range(5)]
OBSERVED_AT = "2026-12-08T00:00:00Z"


def _clean(count: int = 5):
    return [clean_framework_resource_observation() for _ in range(count)]


def _prepared(*, adapter=None) -> QualifiedApplicationLifecycleRehearsal:
    rehearsal = QualifiedApplicationLifecycleRehearsal(
        default_rehearsal_identity(),
        adapter=adapter,
    )
    assert rehearsal.initialise(COLD, AFTER_INIT)["verdict"] == "ACCEPT"
    assert rehearsal.qualify(AFTER_INIT, STABLE_ENDS, _clean())["verdict"] == "ACCEPT"
    rehearsal.establish_application_ready_baseline(
        AFTER_INIT,
        cold_baseline=COLD,
        observed_at=OBSERVED_AT,
    )
    return rehearsal


def test_profile_pre_registers_exact_route_and_classification():
    profile = AMIGAOS31_A4000_DISPOSABLE_PROFILE
    assert [op["operation"] for op in profile.permitted_operations] == [
        "open_workbench_execute_command_requester",
        "open_shell",
        "run_command",
        "close_shell",
    ]
    assert [op["arguments"] for op in profile.permitted_operations] == [
        {"menu_path": "Workbench/Execute command..."},
        {"requester_text": "NewShell"},
        {"command": "C:Avail"},
        {"command": "EndShell"},
    ]
    assert profile.unidentified_allocation_classification == (
        "Owner unidentified; stability demonstrated where supported; legitimacy not established."
    )


def test_stable_first_use_signature_followed_by_five_cycles_is_accepted():
    initialisation = assess_initialisation(COLD, AFTER_INIT)
    assert initialisation["verdict"] == "ACCEPT"
    assert initialisation["branch"] == "reference_signature"
    assert initialisation["retained"] == {
        "total_free": 1360,
        "chip_free": 1040,
        "fast_free": 320,
    }
    qualification = assess_qualification_cycles(AFTER_INIT, STABLE_ENDS)
    assert qualification["verdict"] == "ACCEPT"
    assert qualification["stability"]["cycles_supplied"] == 5
    assert qualification["classification"] == UNIDENTIFIED_ALLOCATION_CLASSIFICATION


def test_unexpected_initialisation_retention_is_rejected():
    wrong = {"total_free": 4_999_000, "chip_free": 1_999_500, "fast_free": 2_999_500}
    result = assess_initialisation(COLD, wrong)
    assert result["verdict"] == "REJECT"
    assert result["reference_signature_is_reclaim_allowance"] is False


def test_apolloos_like_repeated_53208_loss_is_negative_qualification_regression():
    ends = []
    current = dict(AFTER_INIT)
    for _ in range(5):
        current = {
            "total_free": current["total_free"] - 53_208,
            "chip_free": current["chip_free"] - 40_000,
            "fast_free": current["fast_free"] - 13_208,
        }
        ends.append(current)
    result = assess_qualification_cycles(AFTER_INIT, ends)
    assert result["verdict"] == "REJECT"
    assert any("53208" in failure for failure in result["stability"]["failures"])


def test_small_cumulative_losses_beyond_64_are_rejected():
    ends = [
        {
            "total_free": AFTER_INIT["total_free"] - 20 * index,
            "chip_free": AFTER_INIT["chip_free"],
            "fast_free": AFTER_INIT["fast_free"] - 20 * index,
        }
        for index in range(1, 6)
    ]
    result = assess_qualification_cycles(AFTER_INIT, ends)
    assert result["verdict"] == "REJECT"
    assert any("cumulative total_free" in failure for failure in result["stability"]["failures"])


@pytest.mark.parametrize(
    "field, end",
    [
        (
            "chip_free",
            {
                "total_free": AFTER_INIT["total_free"],
                "chip_free": AFTER_INIT["chip_free"] - 65,
                "fast_free": AFTER_INIT["fast_free"] + 65,
            },
        ),
        (
            "fast_free",
            {
                "total_free": AFTER_INIT["total_free"],
                "chip_free": AFTER_INIT["chip_free"] + 65,
                "fast_free": AFTER_INIT["fast_free"] - 65,
            },
        ),
    ],
)
def test_individual_chip_or_fast_failure_is_rejected(field, end):
    result = assess_qualification_cycles(AFTER_INIT, [end, *STABLE_ENDS[1:]])
    assert result["verdict"] == "REJECT"
    assert any(field in failure for failure in result["stability"]["failures"])


def test_incomplete_qualification_measurements_are_rejected():
    result = assess_qualification_cycles(AFTER_INIT, [*STABLE_ENDS[:4], None])
    assert result["verdict"] == "REJECT"
    assert result["stability"]["verdict"] == "INCOMPLETE"


def test_fewer_than_five_completed_cycles_are_rejected():
    result = assess_qualification_cycles(AFTER_INIT, STABLE_ENDS[:4])
    assert result["verdict"] == "REJECT"
    assert "fewer than 5" in result["reason"]


def test_retained_framework_owned_resource_refuses_qualification():
    observations = _clean()
    observations[3]["framework_windows"] = ["Execute a File"]
    rehearsal = QualifiedApplicationLifecycleRehearsal(default_rehearsal_identity())
    rehearsal.initialise(COLD, AFTER_INIT)
    rehearsal.qualify(AFTER_INIT, STABLE_ENDS, observations)
    report = rehearsal.report()
    assert report["qualification"]["framework_resources"]["verdict"] == "REJECT"
    assert report["disposition"]["outcome"] == "TAINTED"


def test_fabricated_qualification_evidence_is_refused():
    rehearsal = QualifiedApplicationLifecycleRehearsal(default_rehearsal_identity())
    rehearsal.initialise(COLD, AFTER_INIT)
    rehearsal.qualify(AFTER_INIT, STABLE_ENDS, _clean())
    fabricated = dict(rehearsal.qualification_evidence)
    fabricated["content_digest"] = "0" * 64
    with pytest.raises(ApplicationReadyBaselineError, match="digest"):
        rehearsal.establish_application_ready_baseline(
            AFTER_INIT,
            cold_baseline=COLD,
            observed_at=OBSERVED_AT,
            qualification_evidence=fabricated,
        )
    assert rehearsal.disposition == "TAINTED"


def test_fabricated_baseline_admission_is_refused():
    rehearsal = _prepared()
    fabricated_record = dict(rehearsal.baseline_record)
    fabricated_record["content_digest"] = "0" * 64
    fabricated = ApplicationReadyBaselineAdmission(
        schema=APPLICATION_READY_ADMISSION_SCHEMA,
        record=fabricated_record,
    )
    result = rehearsal.run_application(AFTER_INIT, admission=fabricated)
    assert result["verdict"] == "REJECT"
    assert "not genuine" in result["reason"]


@pytest.mark.parametrize(
    "field, value",
    [
        ("target_id", "wrong-target"),
        ("objective_id", "wrong-objective"),
        ("route_id", "wrong-route"),
        ("boot_id", "wrong-boot"),
        ("session_id", "wrong-session"),
    ],
)
def test_incorrect_bound_identity_refuses_application(field, value):
    rehearsal = _prepared()
    rehearsal.identity = replace(rehearsal.identity, **{field: value})
    result = rehearsal.run_application(AFTER_INIT)
    assert result["verdict"] == "REJECT"
    assert field in result["reason"]
    assert rehearsal.disposition == "TAINTED"


def test_qualification_invalidation_stops_application():
    rehearsal = _prepared()
    rehearsal.invalidate_qualification()
    with pytest.raises(RehearsalHalt, match="mandatory TAINTED hold"):
        rehearsal.run_application(AFTER_INIT)


def test_application_ready_baseline_cannot_be_reused_or_replaced():
    rehearsal = _prepared()
    with pytest.raises(ApplicationReadyBaselineError, match="already established"):
        rehearsal.establish_application_ready_baseline(
            AFTER_INIT,
            cold_baseline=COLD,
            observed_at=OBSERVED_AT,
        )
    assert rehearsal.disposition == "TAINTED"


def test_application_reclamation_failure_after_successful_qualification():
    rehearsal = _prepared()
    final = {
        "total_free": AFTER_INIT["total_free"] - 65,
        "chip_free": AFTER_INIT["chip_free"],
        "fast_free": AFTER_INIT["fast_free"] - 65,
    }
    result = rehearsal.run_application(final)
    assert result["verdict"] == "REJECT"
    assert result["initialisation_signature_subtracted"] is False
    assert rehearsal.disposition == "TAINTED"


def test_attempt_to_continue_after_mandatory_target_hold_is_refused():
    rehearsal = QualifiedApplicationLifecycleRehearsal(default_rehearsal_identity())
    rehearsal.initialise(
        COLD,
        {"total_free": 4_999_000, "chip_free": 1_999_500, "fast_free": 2_999_500},
    )
    with pytest.raises(RehearsalHalt, match="mandatory TAINTED hold"):
        rehearsal.qualify(AFTER_INIT, STABLE_ENDS, _clean())


def test_cold_start_failure_remains_visible_beside_qualified_application_success():
    report = run_offline_rehearsal(
        identity=default_rehearsal_identity(),
        cold=COLD,
        after_initialisation=AFTER_INIT,
        cycle_ends=STABLE_ENDS,
        framework_resource_observations=_clean(),
        application_ready=AFTER_INIT,
        application_final=AFTER_INIT,
        observed_at=OBSERVED_AT,
        cold_start_comparison={"verdict": "REJECT", "delta_bytes": 1360},
    )
    assert report["cold_start_comparison"]["verdict"] == "REJECT"
    assert report["application"]["verdict"] == "ACCEPT"
    assert report["cold_start_result_remains_independent"] is True
    assert report["unconditional_reclamation_claimed"] is False


class _ExceptionalAdapter(SimulatedAdapter):
    def execute(self, ops, *, max_scratch_bytes):
        raise RuntimeError("exceptional simulated execution")


def test_exceptional_application_execution_is_objective_failure_with_teardown():
    report = run_offline_rehearsal(
        identity=default_rehearsal_identity(),
        cold=COLD,
        after_initialisation=AFTER_INIT,
        cycle_ends=STABLE_ENDS,
        framework_resource_observations=_clean(),
        application_ready=AFTER_INIT,
        application_final=AFTER_INIT,
        observed_at=OBSERVED_AT,
        adapter=_ExceptionalAdapter(),
    )
    assert report["application"]["verdict"] == "REJECT"
    assert report["teardown"]["verified"] is True
    assert report["disposition"]["objective_verdict"] == "REJECT"


def test_teardown_failure_is_objective_failure():
    report = run_offline_rehearsal(
        identity=default_rehearsal_identity(),
        cold=COLD,
        after_initialisation=AFTER_INIT,
        cycle_ends=STABLE_ENDS,
        framework_resource_observations=_clean(),
        application_ready=AFTER_INIT,
        application_final=AFTER_INIT,
        observed_at=OBSERVED_AT,
        teardown_verified=False,
    )
    assert report["application"]["verdict"] == "ACCEPT"
    assert report["teardown"]["verdict"] == "REJECT"
    assert report["disposition"]["outcome"] == "TAINTED"
    assert report["disposition"]["objective_verdict"] == "REJECT"


def test_explicit_zero_retention_initialisation_branch():
    result = assess_initialisation(COLD, COLD)
    assert result["verdict"] == "ACCEPT"
    assert result["branch"] == "zero_retention"
    assert result["retained"] == {"total_free": 0, "chip_free": 0, "fast_free": 0}


def test_arithmetic_application_ready_baseline_is_refused():
    rehearsal = QualifiedApplicationLifecycleRehearsal(default_rehearsal_identity())
    rehearsal.initialise(COLD, AFTER_INIT)
    rehearsal.qualify(AFTER_INIT, STABLE_ENDS, _clean())
    derived = dict(AFTER_INIT)
    derived["derived_from"] = "cold minus 1360"
    with pytest.raises(ApplicationReadyBaselineError, match="arithmetic"):
        rehearsal.establish_application_ready_baseline(
            derived,
            cold_baseline=COLD,
            observed_at=OBSERVED_AT,
        )


def test_application_assessment_never_subtracts_initialisation_signature():
    rehearsal = _prepared()
    final = {
        "total_free": COLD["total_free"],
        "chip_free": COLD["chip_free"],
        "fast_free": COLD["fast_free"],
    }
    result = assess_application_reclamation(rehearsal.baseline_record, final)
    assert result["verdict"] == "REJECT"
    assert result["delta"]["total_free"] == 1360
    assert result["initialisation_signature_subtracted"] is False


def test_positive_end_to_end_offline_path_uses_simulated_avail_lifecycle():
    report = run_offline_rehearsal(
        identity=default_rehearsal_identity(),
        cold=COLD,
        after_initialisation=AFTER_INIT,
        cycle_ends=STABLE_ENDS,
        framework_resource_observations=_clean(),
        application_ready=AFTER_INIT,
        application_final={
            "total_free": AFTER_INIT["total_free"] - 32,
            "chip_free": AFTER_INIT["chip_free"] - 16,
            "fast_free": AFTER_INIT["fast_free"] - 16,
        },
        observed_at=OBSERVED_AT,
        adapter=SimulatedAdapter(),
        cold_start_comparison={"verdict": "REJECT", "delta_bytes": 1360},
    )
    assert report["initialisation_accounting"]["verdict"] == "ACCEPT"
    assert report["qualification"]["verdict"] == "ACCEPT"
    assert report["application"]["verdict"] == "ACCEPT"
    assert report["application"]["execution"]["command"] == "C:Avail"
    assert report["application"]["execution"]["return_code"] == 0
    assert report["application"]["delta"]["total_free"] == -32
    assert report["cold_start_comparison"]["delta_bytes"] == 1360
    assert report["teardown"]["verified"] is True
    assert report["disposition"]["objective_verdict"] == "ACCEPT"
    assert report["offline_rehearsal_only"] is True
    assert report["live_environment_qualified"] is False


def test_qualified_application_ready_admission_accepts_exact_64_byte_boundary():
    final = {
        "total_free": AFTER_INIT["total_free"] - 64,
        "chip_free": AFTER_INIT["chip_free"] - 32,
        "fast_free": AFTER_INIT["fast_free"] - 32,
    }
    report = run_offline_rehearsal(
        identity=default_rehearsal_identity(run_id="offline-exact-64"),
        cold=COLD,
        after_initialisation=AFTER_INIT,
        cycle_ends=STABLE_ENDS,
        framework_resource_observations=_clean(),
        application_ready=AFTER_INIT,
        application_final=final,
        observed_at=OBSERVED_AT,
        adapter=SimulatedAdapter(),
        cold_start_comparison={"verdict": "REJECT", "delta_bytes": 1360},
    )
    assert report["initialisation_accounting"]["verdict"] == "ACCEPT"
    assert report["qualification"]["verdict"] == "ACCEPT"
    assert report["application"]["verdict"] == "ACCEPT"
    assert report["application"]["delta"] == {
        "total_free": -64,
        "chip_free": -32,
        "fast_free": -32,
    }
    assert report["disposition"]["objective_verdict"] == "ACCEPT"
