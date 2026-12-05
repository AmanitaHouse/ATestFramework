"""Regression: NewShell reclaim oracle (within 512 B) and diagnostic evidence."""

from __future__ import annotations

import json
from pathlib import Path

from atestframework.newshell_reclaim import (
    DEFECT_CLASSIFICATION,
    DEFECT_ID,
    DIAGNOSTIC_APOLLOOS_IDLE_SHELL_ROUTE_BYTES,
    DIAGNOSTIC_APOLLOOS_NEWSHELL_ENDSHELL_BYTES,
    DIAGNOSTIC_APOLLOOS_WARM_ALL_STEP_BYTES,
    RECLAIM_SLACK_BYTES,
    ReclaimSample,
    classify_defect_status,
    diagnostic_quantum_match,
    near_zero,
    process_terminated_with_window,
    reclaim_oracle_fail_reason,
    reclaim_oracle_pass,
    reference_reclaims,
)

FIXTURE = (
    Path(__file__).resolve().parents[2]
    / "docs"
    / "discovery"
    / "fixtures"
    / "phase3-apolloos-native-coverage"
    / "newshell_reclaim_defect.json"
)


def test_oracle_requires_reclaim_within_slack() -> None:
    assert RECLAIM_SLACK_BYTES == 512
    assert reclaim_oracle_pass([0, -100, 200, -512, 512])
    assert not reclaim_oracle_pass([-53208])
    assert not reclaim_oracle_pass([-513])
    assert reclaim_oracle_fail_reason([-53208]) is not None
    assert reclaim_oracle_fail_reason([0, -50]) is None


def test_diagnostic_quantum_is_evidence_only() -> None:
    assert DIAGNOSTIC_APOLLOOS_NEWSHELL_ENDSHELL_BYTES == -53208
    assert DIAGNOSTIC_APOLLOOS_IDLE_SHELL_ROUTE_BYTES == -53896
    assert DIAGNOSTIC_APOLLOOS_WARM_ALL_STEP_BYTES == -55152
    assert DEFECT_ID == "newshell_endshell_unreclaimed_53208"
    assert DEFECT_CLASSIFICATION == "apolloos_defect_candidate"
    # Oracle must not treat the defect quantum as a pass.
    assert not reclaim_oracle_pass([DIAGNOSTIC_APOLLOOS_NEWSHELL_ENDSHELL_BYTES])
    assert diagnostic_quantum_match([DIAGNOSTIC_APOLLOOS_NEWSHELL_ENDSHELL_BYTES] * 3)


def test_fixture_oracle_and_diagnostic_roles() -> None:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert data["defect_id"] == DEFECT_ID
    assert data["classification"] == DEFECT_CLASSIFICATION
    assert data["regression_status"] == "known_failing"
    assert data["reproduction_is_not_pass"] is True
    assert data["reclaim_slack_bytes"] == RECLAIM_SLACK_BYTES
    assert data["reclaim_slack_inflated"] is False
    assert data["oracle"]["require_reclaim_within_bytes"] == RECLAIM_SLACK_BYTES
    assert data["oracle"]["diagnostic_quantum_not_pass"] is True

    apollo = data["apolloos_physical"]["newshell_endshell_deltas_bytes"]
    apollo_cli = data["apolloos_physical"]["newcli_endcli_deltas_bytes"]
    # Known failing: ApolloOS fails reclaim oracle; quantum is diagnostic only.
    assert not reclaim_oracle_pass(apollo)
    assert not reclaim_oracle_pass(apollo_cli)
    assert diagnostic_quantum_match(apollo)
    assert diagnostic_quantum_match(apollo_cli)
    assert data["apolloos_physical"]["reclaim_oracle_pass"] is False
    assert data["apolloos_physical"]["diagnostic_quantum_match"] is True
    assert data["apolloos_physical"]["process_termination"] == "unverified"
    assert data["apolloos_physical"]["environment_versions"]["kickstart"] == "51.51"
    assert data["mitigation"]["framework_shell_title"] == "ATEST-FW"

    ref_shell = data["disposable_amigaos_31_reference"]["newshell_endshell_deltas_bytes"]
    ref_cli = data["disposable_amigaos_31_reference"]["newcli_endcli_deltas_bytes"]
    assert reclaim_oracle_pass(ref_shell)
    assert reclaim_oracle_pass(ref_cli)
    assert reference_reclaims(ref_shell)

    assert (
        classify_defect_status(apollo_deltas=apollo, reference_deltas=ref_shell)
        == DEFECT_CLASSIFICATION
    )


def test_controls_and_process_status() -> None:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    apollo = data["apolloos_physical"]
    assert all(d == 0 for d in apollo["soft_prep_deltas_bytes"])
    assert all(d == 0 for d in apollo["stage_delete_only_deltas_bytes"])
    assert apollo["window_gone_after_endshell"] is True
    assert apollo["process_termination"] == "unverified"

    ref = data["disposable_amigaos_31_reference"]
    samples = [
        ReclaimSample(
            delta_bytes=d,
            window_gone=wg,
            process_task_still_listed=ps,
        )
        for d, wg, ps in zip(
            ref["newshell_endshell_deltas_bytes"],
            ref["window_gone"],
            ref["process_task_still_listed"],
            strict=True,
        )
    ]
    assert process_terminated_with_window(samples)
    assert all(near_zero(s.delta_bytes) for s in samples)


def test_near_zero_bound() -> None:
    assert near_zero(-512)
    assert near_zero(512)
    assert not near_zero(-513)
    assert not near_zero(-53208)
