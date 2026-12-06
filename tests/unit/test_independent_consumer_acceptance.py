"""Offline acceptance verdict for the independent consumer workflow.

Exercises the verdict against the retained indep-1 to indep-5 evidence copied
into ``docs/discovery/fixtures`` and against targeted mutations of the indep-5
evidence. No target is contacted.
"""

from __future__ import annotations

import copy
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "examples" / "amigaos31-independent-consumer"
FIXTURES = ROOT / "docs" / "discovery" / "fixtures" / "independent-disposable-target-admission"
RETAINED = FIXTURES / "retained-evidence"
INDEP5_RUN = "3134c1b5-f02f-4e1f-94c0-1ecff770e535"
INDEP5 = "amigaos31-a4000-indep-5"

sys.path.insert(0, str(EXAMPLE))
import acceptance  # noqa: E402
import workflow  # noqa: E402

EXPECTED = {
    "genuine-demo-287171bf-1.json": ("amigaos31-a4000-indep-1", acceptance.VERDICT_REJECTED),
    "genuine-demo-2c59118b-1.json": ("amigaos31-a4000-indep-2", acceptance.VERDICT_REJECTED),
    "genuine-demo-3f9cc9be-1.json": ("amigaos31-a4000-indep-3", acceptance.VERDICT_REJECTED),
    "genuine-demo-3f9cc9be-2.json": ("amigaos31-a4000-indep-3", acceptance.VERDICT_REJECTED),
    "genuine-demo-3f9cc9be-3.json": ("amigaos31-a4000-indep-4", acceptance.VERDICT_REJECTED),
    "genuine-demo-fafc3781.json": (INDEP5, acceptance.VERDICT_DEFECT_DETECTION),
}


def _summary(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _assess(summary: dict, disp: Path) -> dict:
    return acceptance.assess(summary, disposition_dir=disp)


@pytest.fixture
def indep5(tmp_path: Path) -> tuple[dict, Path]:
    disp = tmp_path / "disposition"
    shutil.copytree(RETAINED / INDEP5 / "disposition", disp)
    return _summary("genuine-demo-fafc3781.json"), disp


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_retained_summaries_reassess_to_expected_verdicts(name: str):
    machine_id, verdict = EXPECTED[name]
    summary = _summary(name)
    assert summary["registered_target"]["machine_id"] == machine_id
    result = _assess(summary, RETAINED / machine_id / "disposition")
    assert result["verdict"] == verdict, result["unsatisfied"]
    assert result["functional_application_pass"] is False
    recorded = json.loads(
        (FIXTURES / "reassessment" / name.replace(".json", ".acceptance.json")).read_text(
            encoding="utf-8"
        )
    )
    assert recorded["verdict"] == verdict
    assert recorded["unsatisfied"] == result["unsatisfied"]


def test_every_provisioned_target_is_accounted_for():
    assert sorted(p.name for p in RETAINED.iterdir()) == [
        f"amigaos31-a4000-indep-{n}" for n in range(1, 6)
    ]
    covered = {m for m, _ in EXPECTED.values()}
    assert covered == {f"amigaos31-a4000-indep-{n}" for n in range(1, 6)}
    for path in RETAINED.rglob("*"):
        assert not path.name.endswith(".key")
        if path.is_file() and path.suffix == ".json":
            assert "host-amigent.key\"" not in path.read_text(encoding="utf-8")


def test_teardown_alone_never_implies_acceptance():
    summary = _summary("genuine-demo-287171bf-1.json")
    assert summary["managed_session"]["teardown_verified"] is True
    result = _assess(summary, RETAINED / "amigaos31-a4000-indep-1" / "disposition")
    assert result["verdict"] == acceptance.VERDICT_REJECTED
    assert result["teardown_verified"] is True
    # Argparse failures recorded as "refused" are not refusals for the stated reason.
    assert "limitation_refused_for_stated_reason" in result["unsatisfied"]
    assert "amiga_exec_refused_for_stated_reason" in result["unsatisfied"]


def test_indep5_defect_detection_is_not_functional_pass(indep5):
    summary, disp = indep5
    result = _assess(summary, disp)
    assert result["verdict"] == acceptance.VERDICT_DEFECT_DETECTION
    assert result["exit_code"] == 2
    assert result["functional_application_pass"] is False
    assert result["recorded_command_rc"] == 0
    assert result["unsatisfied"] == []


def test_failed_teardown_rejects_even_with_valid_evidence(indep5):
    summary, disp = indep5
    summary = copy.deepcopy(summary)
    summary["managed_session"]["teardown_verified"] = False
    result = _assess(summary, disp)
    assert result["verdict"] == acceptance.VERDICT_REJECTED
    assert "managed_session_teardown_verified" in result["unsatisfied"]


def test_missing_actual_return_code_rejected(indep5):
    summary, disp = indep5
    path = disp / "runs" / INDEP5_RUN / "evidence" / "05_execute.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    del data["payload"]["rc"]
    path.write_text(json.dumps(data), encoding="utf-8")
    result = _assess(summary, disp)
    assert result["verdict"] == acceptance.VERDICT_REJECTED
    assert result["recorded_command_rc"] is None
    assert "actual_command_return_code_recorded" in result["unsatisfied"]


def test_non_zero_actual_return_code_rejected(indep5):
    summary, disp = indep5
    path = disp / "runs" / INDEP5_RUN / "evidence" / "05_execute.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["payload"]["rc"] = 20
    path.write_text(json.dumps(data), encoding="utf-8")
    result = _assess(summary, disp)
    assert result["verdict"] == acceptance.VERDICT_REJECTED
    assert result["recorded_command_rc"] == 20


@pytest.mark.parametrize("damage", ["artefact_body", "evidence_item", "result_mismatch"])
def test_incomplete_or_invalid_retained_evidence_rejected(indep5, damage: str):
    summary, disp = indep5
    run_dir = disp / "runs" / INDEP5_RUN
    if damage == "artefact_body":
        body = next((disp / "artefacts" / INDEP5_RUN).glob("*.bin"))
        body.write_bytes(body.read_bytes() + b"x")
    elif damage == "evidence_item":
        (run_dir / "evidence" / "08_application_lifecycle_final.json").unlink()
    else:
        data = json.loads((run_dir / "result.json").read_text(encoding="utf-8"))
        data["evidence_completeness"] = "PARTIAL"
        (run_dir / "result.json").write_text(json.dumps(data), encoding="utf-8")
    result = _assess(summary, disp)
    assert result["verdict"] == acceptance.VERDICT_REJECTED
    assert "retained_evidence_complete_and_valid" in result["unsatisfied"]


def test_taint_not_bound_to_this_run_rejected(indep5):
    summary, disp = indep5
    record = disp / "targets" / f"{INDEP5}.json"
    data = json.loads(record.read_text(encoding="utf-8"))
    data["taint_run_id"] = "some-other-run"
    record.write_text(json.dumps(data), encoding="utf-8")
    result = _assess(summary, disp)
    assert result["verdict"] == acceptance.VERDICT_REJECTED
    assert "reclaim_taint_bound_to_this_run" in result["unsatisfied"]


def test_unexpected_followup_rejected(indep5):
    summary, disp = indep5
    summary = copy.deepcopy(summary)
    summary["genuine_execution"]["followup_check"]["result"]["messages"] = [
        "target blocked by authoritative disposition TAINTED: runner error: unrelated"
    ]
    result = _assess(summary, disp)
    assert result["verdict"] == acceptance.VERDICT_REJECTED
    assert "post_taint_followup_refused_before_contact" in result["unsatisfied"]


def test_outside_session_refusal_must_cite_managed_session(indep5):
    summary, disp = indep5
    summary = copy.deepcopy(summary)
    summary["prelaunch_negatives"]["outside_managed_session_attempt"]["messages"] = [
        "target blocked by authoritative disposition TAINTED"
    ]
    result = _assess(summary, disp)
    assert result["verdict"] == acceptance.VERDICT_REJECTED
    assert "outside_session_refused_before_contact" in result["unsatisfied"]


def test_functional_pass_path_requires_clean_transition_and_clean_fail_followup(indep5):
    summary, disp = indep5
    summary = copy.deepcopy(summary)
    run_dir = disp / "runs" / INDEP5_RUN
    result_json = json.loads((run_dir / "result.json").read_text(encoding="utf-8"))
    result_json.update(functional="PASS", cleanup="CLEAN", tainted=False)
    (run_dir / "result.json").write_text(json.dumps(result_json), encoding="utf-8")
    genuine = summary["genuine_execution"]
    genuine["positive_run_result"].update(functional="PASS", cleanup="CLEAN", tainted=False)
    genuine["disposition_after_primary"] = "CLEAN"
    genuine["disposition_record_after_primary"] = {"target_id": INDEP5, "disposition": "CLEAN"}
    genuine["followup_check"] = {
        "mode": "wrong_expected_functional_fail_check",
        "exit_code": 1,
        "result": {"functional": "FAIL", "infrastructure": "COMPLETED", "cleanup": "CLEAN"},
        "disposition_after": "CLEAN",
    }
    passed = _assess(summary, disp)
    assert passed["verdict"] == acceptance.VERDICT_FUNCTIONAL_PASS, passed["unsatisfied"]
    assert passed["exit_code"] == 0 and passed["functional_application_pass"] is True

    genuine["followup_check"]["result"]["cleanup"] = "CLEANUP_FAILED"
    assert _assess(summary, disp)["verdict"] == acceptance.VERDICT_REJECTED


def test_reassess_command_is_write_once_and_read_only(indep5, tmp_path: Path):
    summary, disp = indep5
    src = tmp_path / "summary.json"
    src.write_text(json.dumps(summary), encoding="utf-8")
    before = {p: p.read_bytes() for p in disp.rglob("*") if p.is_file()}
    out = tmp_path / "out" / "acceptance.json"
    args = ["reassess", "--summary", str(src), "--disposition-dir", str(disp), "--out", str(out)]
    assert workflow.main(args) == 2
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["verdict"] == acceptance.VERDICT_DEFECT_DETECTION
    with pytest.raises(SystemExit, match="refusing to overwrite"):
        workflow.main(args)
    assert {p: p.read_bytes() for p in disp.rglob("*") if p.is_file()} == before
