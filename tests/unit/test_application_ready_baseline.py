"""Focused integrity checks for sealed application-ready baseline hand-off."""

from __future__ import annotations

from copy import deepcopy

import pytest

from atestframework.adapt.application_ready_baseline import (
    ApplicationReadyBaselineError,
    build_application_ready_record,
    build_qualification_evidence_record,
    build_qualified_environment_admission,
    validate_qualified_environment_admission,
)
from atestframework.qualification_profile import (
    PROFILE_ID,
    PROFILE_OPERATING_SYSTEM,
    PROFILE_ROUTE_ID,
)

IDENTITY = {
    "run_id": "qualification-run",
    "objective_id": "QUALIFIED_APPLICATION_LIFECYCLE_ACCEPTANCE",
    "target_id": "amigaos31-a4000-qualified-1",
    "operating_system": PROFILE_OPERATING_SYSTEM,
    "route_id": PROFILE_ROUTE_ID,
    "boot_id": "managed-session-1",
    "session_id": "managed-session-1",
}
COLD = {"total_free": 5_000_000, "chip_free": 2_000_000, "fast_free": 3_000_000}
READY = {"total_free": 4_998_640, "chip_free": 1_998_960, "fast_free": 2_999_680}


def _cold_provenance():
    return {
        "schema": "atestframework.live_baseline_admission.v1",
        "run_id": IDENTITY["run_id"],
        "target_id": IDENTITY["target_id"],
        "session_id": IDENTITY["session_id"],
        "objective_id": IDENTITY["objective_id"],
        "free_bytes": COLD["total_free"],
        "markers": {
            "live_current_run_observation": True,
            "live_baseline_provenance_tier": "observed",
            "live_baseline_provenance_source": "registered_disposable_current_run",
            "live_baseline_run_id": IDENTITY["run_id"],
            "live_baseline_session_id": IDENTITY["session_id"],
            "live_baseline_target_id": IDENTITY["target_id"],
            "live_baseline_observer": "sysinfo.total_free",
            "live_baseline_observed_at_utc": "2026-12-08T00:00:00Z",
            "live_baseline_artefact_id": "cold-baseline-artefact",
            "live_baseline_content_digest": "a" * 64,
        },
    }


def _qualification():
    accepted = {"verdict": "ACCEPT"}
    return build_qualification_evidence_record(
        evidence_id="qualification-run:qualification",
        profile_id=PROFILE_ID,
        initialisation=accepted,
        qualification=accepted,
        framework_resources=accepted,
        **IDENTITY,
    )


def test_qualified_environment_admission_integrity_and_fresh_baseline():
    evidence = _qualification()
    admission = build_qualified_environment_admission(
        qualification_evidence=evidence,
        cold_baseline=COLD,
        cold_baseline_provenance=_cold_provenance(),
        profile_id=PROFILE_ID,
    )
    checked = validate_qualified_environment_admission(
        admission, profile_id=PROFILE_ID
    )
    record = build_application_ready_record(
        READY,
        profile_id=PROFILE_ID,
        qualification_evidence=checked["qualification_evidence"],
        cold_baseline=checked["cold_baseline"],
        observed_at="2026-12-08T00:00:00Z",
        **IDENTITY,
    )
    assert record["reading"] == READY
    assert record["cold_baseline"] == COLD
    assert record["qualification_evidence_digest"] == evidence["content_digest"]


def test_qualified_environment_admission_digest_tampering_is_refused():
    admission = build_qualified_environment_admission(
        qualification_evidence=_qualification(),
        cold_baseline=COLD,
        cold_baseline_provenance=_cold_provenance(),
        profile_id=PROFILE_ID,
    )
    damaged = deepcopy(admission)
    damaged["cold_baseline"]["total_free"] -= 1
    with pytest.raises(ApplicationReadyBaselineError, match="digest"):
        validate_qualified_environment_admission(damaged, profile_id=PROFILE_ID)


def test_qualified_environment_admission_refuses_substituted_cold_provenance():
    provenance = _cold_provenance()
    provenance["session_id"] = "other-session"
    with pytest.raises(ApplicationReadyBaselineError, match="session_id"):
        build_qualified_environment_admission(
            qualification_evidence=_qualification(),
            cold_baseline=COLD,
            cold_baseline_provenance=provenance,
            profile_id=PROFILE_ID,
        )
