"""Bounded AmigaOS 3.1 application-lifecycle qualification profile.

The profile records policy; it does not contact a target.  Its assessment
functions consume already captured observations and keep cold-start,
initialisation, qualification and application accounting separate.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Mapping, Sequence

from atestframework.adapt.amigent.environment_qualification import evaluate_stability
from atestframework.adapt.application_ready_baseline import (
    ApplicationReadyBaselineError,
    build_application_ready_record,
    validate_application_ready_record,
)
from atestframework.lifecycle.application_lifecycle import (
    ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
)

PROFILE_ID = "amigaos31-a4000-disposable-workbench-newshell-avail"
PROFILE_ROUTE_ID = "workbench-execute-command-newshell-avail-endshell"
PROFILE_OPERATING_SYSTEM = "AmigaOS 3.1"
REFERENCE_INITIALISATION_SIGNATURE = MappingProxyType(
    {"total_free": 1360, "chip_free": 1040, "fast_free": 320}
)
UNIDENTIFIED_ALLOCATION_CLASSIFICATION = (
    "Owner unidentified; stability demonstrated where supported; legitimacy not established."
)
RESOURCE_FIELDS = (
    "framework_files",
    "framework_directories",
    "framework_tasks",
    "framework_ports",
    "framework_cli_slots",
    "framework_windows",
)


@dataclass(frozen=True)
class QualificationProfile:
    """Pre-registered contract for one bounded operating-system route."""

    profile_id: str
    target_class: str
    operating_system: str
    route_id: str
    permitted_operations: tuple[Mapping[str, Any], ...]
    expected_initialisation: Mapping[str, Any]
    required_resource_observations: tuple[str, ...]
    framework_cleanup_requirements: tuple[str, ...]
    initialisation_acceptance: Mapping[str, Any]
    qualification_stability: Mapping[str, Any]
    application_ready_requirements: tuple[str, ...]
    stopping_conditions: tuple[str, ...]
    disposition_outcomes: Mapping[str, str]
    unidentified_allocation_classification: str


AMIGAOS31_A4000_DISPOSABLE_PROFILE = QualificationProfile(
    profile_id=PROFILE_ID,
    target_class="registered disposable A4000",
    operating_system=PROFILE_OPERATING_SYSTEM,
    route_id=PROFILE_ROUTE_ID,
    permitted_operations=(
        MappingProxyType(
            {
                "operation": "open_workbench_execute_command_requester",
                "arguments": {"menu_path": "Workbench/Execute command..."},
            }
        ),
        MappingProxyType(
            {
                "operation": "open_shell",
                "arguments": {"requester_text": "NewShell"},
            }
        ),
        MappingProxyType(
            {
                "operation": "run_command",
                "arguments": {"command": "C:Avail"},
            }
        ),
        MappingProxyType(
            {
                "operation": "close_shell",
                "arguments": {"command": "EndShell"},
            }
        ),
    ),
    expected_initialisation=MappingProxyType(
        {
            "cycles": 1,
            "reference_signature": dict(REFERENCE_INITIALISATION_SIGNATURE),
            "reference_signature_is_allowance": False,
            "explicit_branches": ("reference_signature", "zero_retention"),
            "classification": UNIDENTIFIED_ALLOCATION_CLASSIFICATION,
        }
    ),
    required_resource_observations=RESOURCE_FIELDS,
    framework_cleanup_requirements=(
        "Every framework-owned resource is absent after every cycle.",
        "The framework workspace is independently verified absent after cleanup.",
        "Unknown or incomplete ownership observations refuse qualification.",
    ),
    initialisation_acceptance=MappingProxyType(
        {
            "tolerance_bytes": ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
            "accepted_branches": ("reference_signature", "zero_retention"),
            "unexpected_or_incomplete": "REJECT",
            "unrestricted_budget": False,
        }
    ),
    qualification_stability=MappingProxyType(
        {
            "minimum_post_initialisation_cycles": 5,
            "tolerance_bytes": ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
            "fields": ("total_free", "chip_free", "fast_free"),
            "no_systematic_downward_drift": True,
            "complete_durable_evidence": True,
        }
    ),
    application_ready_requirements=(
        "Fresh live reading after passing qualification.",
        "Same target, operating system, route, boot and ManagedSession.",
        "Bound to digest-verified qualification evidence.",
        "Recorded beside the cold Stage 3 baseline and established once only.",
        "Never arithmetically derived from the cold baseline.",
    ),
    stopping_conditions=(
        "Unexpected or incomplete initialisation.",
        "Incomplete, short or unstable qualification.",
        "Retained or unobserved framework-owned resources.",
        "Invalid qualification or application-ready baseline evidence.",
        "TAINTED or RECOVERY_REQUIRED disposition.",
        "Unverified teardown.",
    ),
    disposition_outcomes=MappingProxyType(
        {
            "accepted": "CLEAN",
            "objective_failure": "TAINTED",
            "mandatory_hold": "TAINTED",
            "recovery_required": "RECOVERY_REQUIRED",
        }
    ),
    unidentified_allocation_classification=UNIDENTIFIED_ALLOCATION_CLASSIFICATION,
)
DEFAULT_PROFILE = AMIGAOS31_A4000_DISPOSABLE_PROFILE


def _profile_value(profile: Any, name: str) -> Any:
    if isinstance(profile, Mapping):
        return profile[name]
    return getattr(profile, name)


def _memory(value: Any) -> dict[str, int] | None:
    if not isinstance(value, Mapping):
        return None
    aliases = {
        "total_free": ("total_free", "total"),
        "chip_free": ("chip_free", "chip"),
        "fast_free": ("fast_free", "fast"),
    }
    result: dict[str, int] = {}
    for field, names in aliases.items():
        found = next((value[k] for k in names if k in value), None)
        if not isinstance(found, int) or isinstance(found, bool) or found < 0:
            return None
        result[field] = found
    if result["total_free"] != result["chip_free"] + result["fast_free"]:
        return None
    return result


def assess_initialisation(
    cold: Mapping[str, Any] | None,
    after_init: Mapping[str, Any] | None,
    *,
    profile: QualificationProfile | Mapping[str, Any] = DEFAULT_PROFILE,
) -> dict[str, Any]:
    """Assess one explicit initialisation cycle against pre-registered branches."""
    cold_mem = _memory(cold)
    after_mem = _memory(after_init)
    tolerance = int(_profile_value(profile, "initialisation_acceptance")["tolerance_bytes"])
    result: dict[str, Any] = {
        "profile_id": _profile_value(profile, "profile_id"),
        "verdict": "REJECT",
        "branch": None,
        "tolerance_bytes": tolerance,
        "classification": _profile_value(
            profile, "unidentified_allocation_classification"
        ),
        "reference_signature_is_reclaim_allowance": False,
    }
    if cold_mem is None or after_mem is None:
        result["reason"] = "initialisation readings are missing or incomplete"
        result["retained"] = None
        return result
    retained = {name: cold_mem[name] - after_mem[name] for name in cold_mem}
    result["cold"] = cold_mem
    result["after_initialisation"] = after_mem
    result["retained"] = retained
    expected = dict(
        _profile_value(profile, "expected_initialisation")["reference_signature"]
    )
    signature_reproducible = all(
        abs(retained[name] - int(expected[name])) <= tolerance for name in retained
    )
    zero_retention = all(abs(retained[name]) <= tolerance for name in retained)
    result["reference_signature"] = expected
    result["signature_reproducible"] = signature_reproducible
    result["zero_retention"] = zero_retention
    accepted_branches = set(
        _profile_value(profile, "initialisation_acceptance")["accepted_branches"]
    )
    if zero_retention and "zero_retention" in accepted_branches:
        result.update(verdict="ACCEPT", branch="zero_retention")
    elif signature_reproducible and "reference_signature" in accepted_branches:
        result.update(verdict="ACCEPT", branch="reference_signature")
    else:
        result["reason"] = (
            "initialisation retention matches neither the reference signature "
            "nor the explicit zero-retention branch"
        )
    return result


def assess_qualification_cycles(
    post_init_start: Mapping[str, Any] | None,
    cycle_ends: Sequence[Mapping[str, Any] | None],
    *,
    min_cycles: int = 5,
) -> dict[str, Any]:
    """Apply ADR-0015 stability with a mandatory five-cycle floor."""
    required = max(5, int(min_cycles))
    stability = evaluate_stability(
        _memory(post_init_start),
        [_memory(item) for item in cycle_ends],
        tolerance=ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
        min_cycles=required,
    )
    accepted = stability["verdict"] == "STABLE" and len(cycle_ends) >= required
    return {
        "verdict": "ACCEPT" if accepted else "REJECT",
        "minimum_cycles": required,
        "cycles_supplied": len(cycle_ends),
        "stability": stability,
        "classification": UNIDENTIFIED_ALLOCATION_CLASSIFICATION,
        "reason": "" if accepted else stability.get("reason", "qualification is unstable"),
    }


def _retained_resource_count(value: Any) -> int | None:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int) and value >= 0:
        return value
    if isinstance(value, (list, tuple, set, frozenset, dict)):
        return len(value)
    return None


def assess_framework_resources(
    cycle_observations: Sequence[Mapping[str, Any] | None],
    *,
    profile: QualificationProfile | Mapping[str, Any] = DEFAULT_PROFILE,
) -> dict[str, Any]:
    """Refuse incomplete or retained framework-owned resources after any cycle."""
    required = tuple(_profile_value(profile, "required_resource_observations"))
    failures: list[str] = []
    rows: list[dict[str, Any]] = []
    if not cycle_observations:
        failures.append("no framework resource observations")
    for index, observation in enumerate(cycle_observations, start=1):
        source: Any = observation
        if isinstance(observation, Mapping) and "framework_owned" in observation:
            source = observation["framework_owned"]
        counts: dict[str, int | None] = {}
        if not isinstance(source, Mapping):
            failures.append(f"cycle {index} framework resource observation is missing")
            source = {}
        for field in required:
            count = _retained_resource_count(source.get(field))
            counts[field] = count
            if count is None:
                failures.append(f"cycle {index} {field} observation is incomplete")
            elif count:
                failures.append(f"cycle {index} retained {field}: {count}")
        rows.append({"cycle": index, "retained_counts": counts})
    return {
        "verdict": "REJECT" if failures else "ACCEPT",
        "cycles": rows,
        "required_observations": list(required),
        "failures": failures,
        "independent_of_memory": True,
    }


def build_application_ready_baseline_record(
    observation: Mapping[str, Any],
    *,
    qualification_evidence: Mapping[str, Any],
    cold_baseline: Mapping[str, Any],
    observed_at: str,
    run_id: str,
    objective_id: str,
    target_id: str,
    operating_system: str,
    route_id: str,
    boot_id: str,
    session_id: str,
    profile: QualificationProfile | Mapping[str, Any] = DEFAULT_PROFILE,
) -> dict[str, Any]:
    """Build the once-only record; no initialisation amount is subtracted."""
    if operating_system != _profile_value(profile, "operating_system"):
        raise ApplicationReadyBaselineError("operating system does not match the profile")
    if route_id != _profile_value(profile, "route_id"):
        raise ApplicationReadyBaselineError("execution route does not match the profile")
    return build_application_ready_record(
        observation,
        profile_id=_profile_value(profile, "profile_id"),
        qualification_evidence=qualification_evidence,
        cold_baseline=cold_baseline,
        observed_at=observed_at,
        run_id=run_id,
        objective_id=objective_id,
        target_id=target_id,
        operating_system=operating_system,
        route_id=route_id,
        boot_id=boot_id,
        session_id=session_id,
    )


def assess_application_reclamation(
    app_ready: Mapping[str, Any],
    final: Mapping[str, Any] | None,
    *,
    tolerance: int = ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
) -> dict[str, Any]:
    """Measure only against the sealed application-ready reading."""
    if (
        not isinstance(tolerance, int)
        or isinstance(tolerance, bool)
        or not 0 <= tolerance <= ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES
    ):
        raise ValueError("application reclaim tolerance must be between 0 and 64 bytes")
    try:
        baseline_record = validate_application_ready_record(app_ready)
    except ApplicationReadyBaselineError as exc:
        return {"verdict": "REJECT", "reason": str(exc), "tolerance_bytes": tolerance}
    baseline = _memory(baseline_record["reading"])
    final_mem = _memory(final)
    if baseline is None or final_mem is None:
        return {
            "verdict": "REJECT",
            "reason": "final application reading is missing or incomplete",
            "tolerance_bytes": tolerance,
        }
    delta = {name: final_mem[name] - baseline[name] for name in baseline}
    failures = [
        f"{name} variation {delta[name]} exceeds {tolerance}"
        for name in delta
        if abs(delta[name]) > tolerance
    ]
    return {
        "verdict": "REJECT" if failures else "ACCEPT",
        "baseline_source": "sealed_application_ready_baseline",
        "baseline": baseline,
        "final": final_mem,
        "delta": delta,
        "tolerance_bytes": tolerance,
        "initialisation_signature_subtracted": False,
        "failures": failures,
    }


def build_combined_report(
    *,
    cold_start_comparison: Mapping[str, Any],
    initialisation: Mapping[str, Any],
    qualification: Mapping[str, Any],
    application: Mapping[str, Any],
    disposition: Mapping[str, Any],
    teardown: Mapping[str, Any],
) -> dict[str, Any]:
    """Keep every independent account visible in one stable report shape."""
    return {
        "schema": "atestframework.qualified_application_lifecycle_report.v1",
        "cold_start_comparison": dict(cold_start_comparison),
        "initialisation_accounting": dict(initialisation),
        "qualification": dict(qualification),
        "application": dict(application),
        "disposition": dict(disposition),
        "teardown": dict(teardown),
        "cold_start_result_remains_independent": True,
        "unconditional_reclamation_claimed": False,
    }
