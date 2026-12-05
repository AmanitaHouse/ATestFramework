"""Regression: NewShell/EndShell unreclaimed-memory defect constants and fixtures."""

from __future__ import annotations

import json
from pathlib import Path

from atestframework.newshell_reclaim import (
    APOLLOOS_IDLE_SHELL_ROUTE_QUANTUM_BYTES,
    APOLLOOS_NEWSHELL_ENDSHELL_QUANTUM_BYTES,
    APOLLOOS_WARM_ALL_STEP_QUANTUM_BYTES,
    DEFECT_CLASSIFICATION,
    DEFECT_ID,
    RECLAIM_SLACK_BYTES,
    ReclaimSample,
    apolloos_quantum_match,
    classify_vs_reference,
    near_zero,
    process_terminated_with_window,
    reference_reclaims,
    within_slack,
)

FIXTURE = (
    Path(__file__).resolve().parents[2]
    / "docs"
    / "discovery"
    / "fixtures"
    / "phase3-apolloos-native-coverage"
    / "newshell_reclaim_defect.json"
)


def test_quantum_constants_stable() -> None:
    assert APOLLOOS_NEWSHELL_ENDSHELL_QUANTUM_BYTES == -53208
    assert APOLLOOS_IDLE_SHELL_ROUTE_QUANTUM_BYTES == -53896
    assert APOLLOOS_WARM_ALL_STEP_QUANTUM_BYTES == -55152
    assert RECLAIM_SLACK_BYTES == 512
    assert DEFECT_ID == "newshell_endshell_unreclaimed_53208"
    assert DEFECT_CLASSIFICATION == "apolloos_defect_candidate"


def test_fixture_encodes_apollo_vs_reference() -> None:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert data["defect_id"] == DEFECT_ID
    assert data["classification"] == DEFECT_CLASSIFICATION
    assert data["reclaim_slack_bytes"] == RECLAIM_SLACK_BYTES
    assert data["reclaim_slack_inflated"] is False

    apollo = data["apolloos_physical"]["newshell_endshell_deltas_bytes"]
    assert apolloos_quantum_match(apollo)
    assert all(d == APOLLOOS_NEWSHELL_ENDSHELL_QUANTUM_BYTES for d in apollo)

    ref_shell = data["disposable_amigaos_31_reference"]["newshell_endshell_deltas_bytes"]
    ref_cli = data["disposable_amigaos_31_reference"]["newcli_endcli_deltas_bytes"]
    assert reference_reclaims(ref_shell)
    assert reference_reclaims(ref_cli)
    assert not apolloos_quantum_match(ref_shell)

    assert (
        classify_vs_reference(apollo_deltas=apollo, reference_deltas=ref_shell)
        == DEFECT_CLASSIFICATION
    )


def test_controls_rule_out_staging_and_prep() -> None:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    apollo = data["apolloos_physical"]
    assert all(d == 0 for d in apollo["soft_prep_deltas_bytes"])
    assert all(d == 0 for d in apollo["stage_delete_only_deltas_bytes"])
    assert apollo["window_gone_after_endshell"] is True


def test_reference_process_terminates_with_window() -> None:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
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


def test_slack_helpers() -> None:
    assert within_slack(-53208, APOLLOOS_NEWSHELL_ENDSHELL_QUANTUM_BYTES)
    assert not within_slack(-55152, APOLLOOS_NEWSHELL_ENDSHELL_QUANTUM_BYTES)
    assert near_zero(-512)
    assert not near_zero(-53208)
