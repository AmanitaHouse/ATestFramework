"""Offline acceptance verdict for the independent consumer workflow.

Exercises the verdict against the retained indep-1 to indep-5 evidence copied
into ``docs/discovery/fixtures`` and against targeted mutations of the indep-5
evidence. No target is contacted.
"""

from __future__ import annotations

import copy
import hashlib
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
FRESH = ROOT / "docs" / "discovery" / "fixtures" / "fresh-disposable-live-acceptance"
INDEP6 = "amigaos31-a4000-indep-6"
INDEP6_RUN = "3f9056f2-14a2-4d33-a0ba-7996d9763457"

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
    recorded_verdict = recorded.get("acceptance", recorded)
    assert recorded_verdict.get("schema", "atestframework.independent_consumer_acceptance.v2") == (
        "atestframework.independent_consumer_acceptance.v2"
    )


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


def _reseal_post_cleanup(disp: Path, domain: str, mutate) -> None:
    """Rewrite one post-cleanup artefact and re-seal its digest.

    The store still verifies on load, so these mutations test what the
    evidence means rather than whether its digests are intact.
    """
    art_dir = disp / "artefacts" / INDEP5_RUN
    index_path = art_dir / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    for entry in index["artefacts"]:
        body = art_dir / f"{entry['artefact_id']}.bin"
        payload = json.loads(body.read_bytes().decode("utf-8"))
        if entry["domain"] != domain or payload["binding"]["verification_stage"] != "post_cleanup":
            continue
        mutate(payload["raw"], payload["semantic"])
        content = json.dumps(payload, sort_keys=True).encode("utf-8")
        body.write_bytes(content)
        entry["content_digest"] = hashlib.sha256(content).hexdigest()
        index_path.write_text(json.dumps(index, sort_keys=True, indent=2), encoding="utf-8")
        return
    raise AssertionError(f"no post-cleanup {domain} artefact")


def _edit_json(path: Path, mutate) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    mutate(data)
    path.write_text(json.dumps(data), encoding="utf-8")


def _make_within_tolerance_pass(summary: dict, disp: Path, *, final_free: int) -> dict:
    """Rewrite the indep-5 evidence as a clean, healthy, reclaimed run."""
    summary = copy.deepcopy(summary)
    run_dir = disp / "runs" / INDEP5_RUN

    def resources(raw: dict, sem: dict) -> None:
        raw["final_free_bytes"] = sem["final_free_bytes"] = final_free
        raw["reclaim_delta_bytes"] = abs(raw["baseline_free_bytes"] - final_free)

    _reseal_post_cleanup(disp, "resources", resources)

    def final_lifecycle(data: dict) -> None:
        data["payload"]["evidence"]["resources"]["final_free_bytes"] = final_free
        data["payload"]["issues"] = []
        data["payload"]["cleanup_disposition"] = "CLEAN"

    _edit_json(run_dir / "evidence" / "08_application_lifecycle_final.json", final_lifecycle)
    _edit_json(run_dir / "evidence" / "08_cleanup.json", lambda d: d["payload"].update(verify=[]))

    def result(data: dict) -> None:
        data.update(functional="PASS", cleanup="CLEAN", tainted=False, taint_reason=None, messages=[])
        data["stages"][7].update(status="completed", detail="")

    _edit_json(run_dir / "result.json", result)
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
    return summary


def test_functional_pass_requires_semantically_clean_evidence(indep5):
    summary, disp = indep5
    summary = _make_within_tolerance_pass(summary, disp, final_free=9556400 - 64)
    passed = _assess(summary, disp)
    assert passed["verdict"] == acceptance.VERDICT_FUNCTIONAL_PASS, passed["unsatisfied"]
    assert passed["exit_code"] == 0 and passed["functional_application_pass"] is True

    summary["genuine_execution"]["followup_check"]["result"]["cleanup"] = "CLEANUP_FAILED"
    assert _assess(summary, disp)["verdict"] == acceptance.VERDICT_REJECTED


def test_functional_pass_claim_rejected_when_reclaim_exceeds_tolerance(indep5):
    # Every artefact is present and digest-valid, and the result claims PASS,
    # but the measured reclaim (1480 bytes) exceeds the sealed 64-byte tolerance.
    summary, disp = indep5
    summary = _make_within_tolerance_pass(summary, disp, final_free=9554920)
    result = _assess(summary, disp)
    assert result["verdict"] == acceptance.VERDICT_REJECTED
    assert "reclamation_within_sealed_tolerance" in result["unsatisfied"]
    assert "retained_evidence_complete_and_valid" not in result["unsatisfied"]


def test_functional_pass_rejected_when_one_byte_beyond_tolerance(indep5):
    summary, disp = indep5
    summary = _make_within_tolerance_pass(summary, disp, final_free=9556400 - 65)
    result = _assess(summary, disp)
    assert result["verdict"] == acceptance.VERDICT_REJECTED
    assert "reclamation_within_sealed_tolerance" in result["unsatisfied"]


def test_functional_pass_accepts_free_increase_within_tolerance(indep5):
    summary, disp = indep5
    summary = _make_within_tolerance_pass(summary, disp, final_free=9_556_400 + 64)
    result = _assess(summary, disp)
    assert result["verdict"] == acceptance.VERDICT_FUNCTIONAL_PASS, result["unsatisfied"]


def _set_unhealthy(raw: dict, sem: dict) -> None:
    raw["observation_quality"] = "software_failure"
    raw["software_failure_tokens_present"] = True
    sem["healthy"] = False
    sem["software_failure_detected"] = True


def _set_disorderly(raw: dict, sem: dict) -> None:
    sem["classification"] = "FORCED"
    sem["orderly_shutdown_acknowledged"] = False


def _set_cleanup_unconfirmed(raw: dict, sem: dict) -> None:
    raw["presence_status"] = "empty_listing_ambiguous"


def _set_cleanup_present(raw: dict, sem: dict) -> None:
    raw["presence_status"] = "present"
    sem["still_present"] = list(sem["owned_paths"])


def _set_inconsistent_delta(raw: dict, sem: dict) -> None:
    raw["reclaim_delta_bytes"] = 32


@pytest.mark.parametrize(
    ("domain", "mutate", "criterion"),
    [
        ("target_health", _set_unhealthy, "target_verified_healthy_after_cleanup"),
        ("process_termination", _set_disorderly, "orderly_termination_observed"),
        ("filesystem", _set_cleanup_unconfirmed, "filesystem_cleanup_confirmed"),
        ("filesystem", _set_cleanup_present, "filesystem_cleanup_confirmed"),
        ("resources", _set_inconsistent_delta, "reclamation_measured_against_sealed_tolerance"),
    ],
)
@pytest.mark.parametrize("path", ["defect", "pass"])
def test_semantic_failures_reject_digest_valid_evidence(indep5, domain, mutate, criterion, path):
    summary, disp = indep5
    if path == "pass":
        summary = _make_within_tolerance_pass(summary, disp, final_free=9556400)
    _reseal_post_cleanup(disp, domain, mutate)
    result = _assess(summary, disp)
    assert result["verdict"] == acceptance.VERDICT_REJECTED
    assert criterion in result["unsatisfied"]
    # Digests still verify: the rejection is about meaning, not integrity.
    assert "retained_evidence_complete_and_valid" not in result["unsatisfied"]


def test_final_lifecycle_evidence_must_agree_with_artefacts(indep5):
    summary, disp = indep5
    _edit_json(
        disp / "runs" / INDEP5_RUN / "evidence" / "08_application_lifecycle_final.json",
        lambda d: d["payload"]["evidence"]["target_health"].update(healthy=False),
    )
    result = _assess(summary, disp)
    assert result["verdict"] == acceptance.VERDICT_REJECTED
    assert "target_verified_healthy_after_cleanup" in result["unsatisfied"]


@pytest.mark.parametrize("sealed", [65, 2000])
def test_widened_tolerance_rejected(indep5, sealed: int):
    summary, disp = indep5
    run_dir = disp / "runs" / INDEP5_RUN
    _edit_json(
        run_dir / "evidence" / "05_execute.json",
        lambda d: d["payload"]["application_lifecycle"]["resources"].update(tolerance_bytes=sealed),
    )
    _edit_json(
        run_dir / "evidence" / "08_application_lifecycle_final.json",
        lambda d: d["payload"]["evidence"]["resources"].update(tolerance_bytes=sealed),
    )
    result = _assess(summary, disp)
    assert result["verdict"] == acceptance.VERDICT_REJECTED
    assert "reclamation_measured_against_sealed_tolerance" in result["unsatisfied"]


_EXTRA_ISSUE = "session-owned paths still present: RAM:atest/lifecycle-disposable/"


def _extra_final_issue(run_dir: Path) -> None:
    _edit_json(
        run_dir / "evidence" / "08_application_lifecycle_final.json",
        lambda d: d["payload"]["issues"].append(_EXTRA_ISSUE),
    )


def _extra_cleanup_detail(run_dir: Path) -> None:
    _edit_json(
        run_dir / "evidence" / "08_cleanup.json",
        lambda d: d["payload"]["verify"].append("owned artefacts remain: ['RAM:x']"),
    )


def _extra_failed_stage(run_dir: Path) -> None:
    _edit_json(
        run_dir / "result.json",
        lambda d: d["stages"][6].update(status="failed", detail="evidence retrieval failed"),
    )


def _extra_stage8_detail(run_dir: Path) -> None:
    def mutate(d: dict) -> None:
        d["stages"][7]["detail"] += "; free_bytes not restored to baseline"

    _edit_json(run_dir / "result.json", mutate)


def _extra_message(run_dir: Path) -> None:
    _edit_json(run_dir / "result.json", lambda d: d["messages"].append("runner error: unrelated"))


@pytest.mark.parametrize(
    "mask",
    [_extra_final_issue, _extra_cleanup_detail, _extra_failed_stage, _extra_stage8_detail, _extra_message],
)
def test_defect_detection_does_not_mask_additional_failures(indep5, mask):
    summary, disp = indep5
    mask(disp / "runs" / INDEP5_RUN)
    result = _assess(summary, disp)
    assert result["verdict"] == acceptance.VERDICT_REJECTED
    assert "reclamation_failure_is_sole_failure" in result["unsatisfied"]


def test_defect_detection_requires_exact_reclaim_taint_reason(indep5):
    summary, disp = indep5
    record = disp / "targets" / f"{INDEP5}.json"
    _edit_json(
        record,
        lambda d: d.update(reason=d["reason"] + "; session-owned paths still present: RAM:x"),
    )
    result = _assess(summary, disp)
    assert result["verdict"] == acceptance.VERDICT_REJECTED
    assert "reclaim_taint_bound_to_this_run" in result["unsatisfied"]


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


def test_fresh_indep6_run_rejected_for_masked_outside_session_probe():
    summary = json.loads((FRESH / "summary-run1.json").read_text(encoding="utf-8"))
    disp = FRESH / "retained-evidence" / INDEP6 / "disposition"
    result = _assess(summary, disp)
    assert result["verdict"] == acceptance.VERDICT_REJECTED
    assert result["primary_run_id"] == INDEP6_RUN
    assert result["unsatisfied"] == [
        "outside_session_refused_before_contact",
        "functional_pass_clean_transition",
        "reclamation_within_sealed_tolerance",
        "wrong_expected_followup_clean_fail",
    ]
    nosess = summary["prelaunch_negatives"]["outside_managed_session_attempt"]
    assert nosess["infrastructure"] == "PREREQUISITE_BLOCKED"
    assert nosess["messages"] == [f"missing objective authorisation for target {INDEP6!r}"]
    recorded = json.loads((FRESH / "acceptance-run1-reassessed.json").read_text(encoding="utf-8"))
    assert recorded["verdict"] == result["verdict"]
    assert recorded["unsatisfied"] == result["unsatisfied"]


def test_outside_session_probe_names_the_objective():
    from atestframework.admit.disposable_registry import ACTIVE_OBJECTIVE_ENV

    env = workflow.outside_session_probe_env({"PYTHONPATH": "x", "KEEP": "1"}, "OBJ")
    assert env[ACTIVE_OBJECTIVE_ENV] == "OBJ"
    assert "PYTHONPATH" not in env
    assert env["KEEP"] == "1"


def _upgrade_to_current_live_baseline(
    disp: Path,
    *,
    run_id: str = INDEP5_RUN,
    target_id: str = INDEP5,
    session_id: str = "disposable-amigaos31-a4000-indep-5-3794e1914bf3",
    objective_id: str = "INDEPENDENT_DISPOSABLE_TARGET_ADMISSION",
    observed_at: str = "2026-12-06T12:00:00Z",
    seal_admission: bool = True,
    chip_free: int = 2_027_528,
) -> dict:
    """Add the tenth artefact the disposable adapter now retains at Stage 3."""
    from atestframework.adapt.live_baseline import (
        LIVE_BASELINE_ADMISSION_FILENAME,
        LIVE_BASELINE_ADMISSION_SCHEMA,
        LIVE_BASELINE_DOMAIN,
        LIVE_PROVENANCE_SOURCE,
        LIVE_PROVENANCE_TIER,
        build_live_baseline_artefact,
    )
    from atestframework.lifecycle.durable_artefacts import DurableRetainedArtefactStore

    run_dir = disp / "runs" / run_id
    baseline_path = run_dir / "evidence" / "03_baseline.json"
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    payload = baseline.get("payload") or baseline
    free_bytes = int(payload["free_bytes"])
    sysinfo = {
        "total_free": str(free_bytes),
        "chip_free": str(chip_free),
        "fast_free": str(free_bytes - chip_free),
    }
    store = DurableRetainedArtefactStore.load(disp / "artefacts" / run_id)
    record = store.retain(
        domain=LIVE_BASELINE_DOMAIN,
        payload=build_live_baseline_artefact(
            run_id=run_id,
            session_id=session_id,
            target_id=target_id,
            objective_id=objective_id,
            observer="sysinfo.total_free",
            observed_at=observed_at,
            free_bytes=free_bytes,
            sysinfo=sysinfo,
        ),
    )
    live = {
        "live_current_run_observation": True,
        "live_baseline_provenance_tier": LIVE_PROVENANCE_TIER,
        "live_baseline_provenance_source": LIVE_PROVENANCE_SOURCE,
        "live_baseline_run_id": run_id,
        "live_baseline_session_id": session_id,
        "live_baseline_target_id": target_id,
        "live_baseline_observer": "sysinfo.total_free",
        "live_baseline_observed_at_utc": observed_at,
        "live_baseline_artefact_id": record.artefact_id,
        "live_baseline_content_digest": record.content_digest,
    }
    payload = dict(payload)
    payload["fictional"] = False
    payload.update(live)
    if "payload" in baseline:
        baseline["payload"] = payload
    else:
        baseline = payload
    baseline_path.write_text(json.dumps(baseline, indent=2) + "\n", encoding="utf-8")
    if seal_admission:
        sealed = {
            "schema": LIVE_BASELINE_ADMISSION_SCHEMA,
            "run_id": run_id,
            "target_id": target_id,
            "session_id": session_id,
            "objective_id": objective_id,
            "free_bytes": free_bytes,
            "markers": dict(live),
        }
        (run_dir / "evidence" / LIVE_BASELINE_ADMISSION_FILENAME).write_text(
            json.dumps(sealed, indent=2) + "\n", encoding="utf-8"
        )
    return live


def test_historical_nine_artefact_contract_still_accepted(indep5):
    summary, disp = indep5
    facts, problems = acceptance.inspect_run_evidence(disp, INDEP5_RUN)
    assert problems == []
    assert facts["verified_artefact_count"] == acceptance.HISTORICAL_DURABLE_ARTEFACTS
    assert facts["durable_artefact_contract"] == "historical"
    assert acceptance.LIVE_BASELINE_DOMAIN not in facts["durable_artefact_domains"]
    assert _assess(summary, disp)["verdict"] == acceptance.VERDICT_DEFECT_DETECTION


def test_current_format_defect_detection_is_accepted(indep5):
    """The tenth live-baseline artefact is required under the current contract."""
    summary, disp = indep5
    _upgrade_to_current_live_baseline(disp)
    facts, problems = acceptance.inspect_run_evidence(disp, INDEP5_RUN)
    assert facts["verified_artefact_count"] == acceptance.CURRENT_DURABLE_ARTEFACTS
    assert facts["durable_artefact_contract"] == "current"
    assert problems == []
    assert _assess(summary, disp)["verdict"] == acceptance.VERDICT_DEFECT_DETECTION


def test_current_format_functional_pass_is_accepted(indep5):
    summary, disp = indep5
    _upgrade_to_current_live_baseline(disp)
    summary = _make_within_tolerance_pass(summary, disp, final_free=9556400 - 64)
    facts, problems = acceptance.inspect_run_evidence(disp, INDEP5_RUN)
    assert problems == []
    assert facts["durable_artefact_contract"] == "current"
    assert facts["verified_artefact_count"] == acceptance.CURRENT_DURABLE_ARTEFACTS
    passed = _assess(summary, disp)
    assert passed["verdict"] == acceptance.VERDICT_FUNCTIONAL_PASS, passed["unsatisfied"]
    assert passed["functional_application_pass"] is True


def _upgrade_to_qualified_application_ready(
    summary: dict, disp: Path
) -> dict:
    from atestframework.adapt.application_ready_baseline import (
        APPLICATION_READY_ADMISSION_FILENAME,
        APPLICATION_READY_ADMISSION_SCHEMA,
        APPLICATION_READY_BASELINE_DOMAIN,
        build_application_ready_record,
        build_qualification_evidence_record,
        build_qualified_environment_admission,
    )
    from atestframework.lifecycle.durable_artefacts import DurableRetainedArtefactStore
    from atestframework.qualification_profile import (
        PROFILE_ID,
        PROFILE_OPERATING_SYSTEM,
        PROFILE_ROUTE_ID,
    )

    session_id = summary["managed_session"]["session_id"]
    objective_id = summary["objective_id"]
    live = _upgrade_to_current_live_baseline(
        disp,
        session_id=session_id,
        objective_id=objective_id,
    )
    cold = {"total_free": 9_557_760, "chip_free": 2_028_568, "fast_free": 7_529_192}
    ready = {"total_free": 9_556_400, "chip_free": 2_027_528, "fast_free": 7_528_872}
    cold_comparison = {
        "verdict": "REJECT",
        "independent": True,
        "cold": cold,
        "final": ready,
    }
    accepted = {"verdict": "ACCEPT"}
    qualification = build_qualification_evidence_record(
        evidence_id="qualification-run:qualification",
        profile_id=PROFILE_ID,
        initialisation=accepted,
        qualification=accepted,
        framework_resources=accepted,
        run_id="qualification-run",
        objective_id=objective_id,
        target_id=INDEP5,
        operating_system=PROFILE_OPERATING_SYSTEM,
        route_id=PROFILE_ROUTE_ID,
        boot_id=session_id,
        session_id=session_id,
    )
    qualification_run_dir = disp / "runs" / "qualification-run"
    (qualification_run_dir / "evidence").mkdir(parents=True)
    (qualification_run_dir / "result.json").write_text(
        json.dumps(
            {
                "run_id": "qualification-run",
                "functional": "PASS",
                "infrastructure": "COMPLETED",
                "cleanup": "CLEAN",
                "tainted": False,
                "evidence_completeness": "COMPLETE",
                "messages": [],
                "stages": [
                    {"stage": stage, "status": "completed", "detail": ""}
                    for stage in range(1, 10)
                ],
            }
        ),
        encoding="utf-8",
    )
    (qualification_run_dir / "marker.json").write_text(
        json.dumps(
            {
                "run_id": "qualification-run",
                "target_id": INDEP5,
                "status": "complete",
            }
        ),
        encoding="utf-8",
    )
    (qualification_run_dir / "evidence" / "03_baseline.json").write_text(
        json.dumps(
            {
                "payload": {
                    "free_bytes": cold["total_free"],
                    "paths": [],
                    "owned_paths": [],
                    "environment": "workbench",
                    "fictional": False,
                }
            }
        ),
        encoding="utf-8",
    )
    qualification_store = DurableRetainedArtefactStore(
        root=disp / "artefacts" / "qualification-run"
    )
    qualification_store.retain(
        domain="reclamation_diagnostic",
        payload={
            "binding": {
                "run_id": "qualification-run",
                "objective_id": objective_id,
                "target_id": INDEP5,
                "session_id": session_id,
                "verification_stage": "cleanup",
            },
            "raw": {
                "qualification": {
                    "profile_assessment": {
                        "profile_id": PROFILE_ID,
                        "verdict": "ACCEPT",
                        "initialisation": accepted,
                        "qualification": accepted,
                        "framework_resources": accepted,
                        "cold_start_comparison": cold_comparison,
                    }
                }
            },
            "semantic": {"diagnostic_only": True, "acceptance_result": False},
        },
    )
    _upgrade_to_current_live_baseline(
        disp,
        run_id="qualification-run",
        target_id=INDEP5,
        session_id=session_id,
        objective_id=objective_id,
        chip_free=cold["chip_free"],
    )
    cold_provenance = json.loads(
        (
            qualification_run_dir
            / "evidence"
            / acceptance.LIVE_BASELINE_ADMISSION_FILENAME
        ).read_text(encoding="utf-8")
    )
    qualified_admission = build_qualified_environment_admission(
        qualification_evidence=qualification,
        cold_baseline=cold,
        cold_baseline_provenance=cold_provenance,
        profile_id=PROFILE_ID,
    )
    record = build_application_ready_record(
        ready,
        profile_id=PROFILE_ID,
        qualification_evidence=qualification,
        cold_baseline=cold,
        observed_at="2026-12-08T00:00:00Z",
        run_id="qualification-run",
        objective_id=objective_id,
        target_id=INDEP5,
        operating_system=PROFILE_OPERATING_SYSTEM,
        route_id=PROFILE_ROUTE_ID,
        boot_id=session_id,
        session_id=session_id,
    )
    store = DurableRetainedArtefactStore.load(disp / "artefacts" / INDEP5_RUN)
    retained = store.retain(
        domain=APPLICATION_READY_BASELINE_DOMAIN,
        payload={
            "binding": {
                "run_id": INDEP5_RUN,
                "qualification_run_id": "qualification-run",
                "objective_id": objective_id,
                "target_id": INDEP5,
                "session_id": session_id,
                "verification_stage": "baseline",
            },
            "raw": {
                "record": record,
                "qualification_evidence": qualification,
                "qualified_environment_admission": qualified_admission,
                "qualified_environment_admission_digest": qualified_admission[
                    "content_digest"
                ],
            },
            "semantic": {
                "fresh_live_reading": True,
                "profile_id": PROFILE_ID,
                "application_ready_free_bytes": ready["total_free"],
            },
        },
    )
    live_admission = json.loads(
        (
            disp
            / "runs"
            / INDEP5_RUN
            / "evidence"
            / acceptance.LIVE_BASELINE_ADMISSION_FILENAME
        ).read_text(encoding="utf-8")
    )
    sealed = {
        "schema": APPLICATION_READY_ADMISSION_SCHEMA,
        "application_run_id": INDEP5_RUN,
        "record": record,
        "artefact": {
            "artefact_id": retained.artefact_id,
            "content_digest": retained.content_digest,
        },
        "live_baseline_admission": live_admission,
        "qualified_environment_admission": qualified_admission,
    }
    (
        disp
        / "runs"
        / INDEP5_RUN
        / "evidence"
        / APPLICATION_READY_ADMISSION_FILENAME
    ).write_text(json.dumps(sealed, indent=2) + "\n", encoding="utf-8")
    profile = {
        "profile_id": PROFILE_ID,
        "verdict": "ACCEPT",
        "initialisation": {"verdict": "ACCEPT"},
        "qualification": {"verdict": "ACCEPT"},
        "framework_resources": {"verdict": "ACCEPT"},
        "cold_start_comparison": cold_comparison,
    }
    qualified = copy.deepcopy(summary)
    qualified.update(
        qualified_environment_scope=True,
        profile_id=PROFILE_ID,
        protected_records_unchanged=True,
        protected_records_before={"held-cold-failure": "sha256"},
        protected_records_after={"held-cold-failure": "sha256"},
        held_target_preserved=True,
        cold_start_result_remains_independent=True,
        historical_cold_start_failure_overwritten=False,
        qualified_execution={
            "qualification": {
                "profile_assessment": profile,
                "disposition_after": "CLEAN",
            },
            "application": {"result": {"run_id": INDEP5_RUN}},
        },
        result_sections={
            "cold_start_comparison": profile["cold_start_comparison"],
            "initialisation_accounting": profile["initialisation"],
            "qualification": profile["qualification"],
            "application_ready_baseline": sealed,
            "application": {"functional": "PASS"},
            "disposition_and_teardown": {
                "disposition": "CLEAN",
                "teardown_verified": True,
            },
        },
    )
    qualified["genuine_execution"]["followup_check"] = {
        "mode": "qualified_scope_no_followup"
    }
    # Keep Stage 3 and final reclaim bound to the fresh application-ready reading.
    baseline_path = disp / "runs" / INDEP5_RUN / "evidence" / "03_baseline.json"
    baseline_doc = json.loads(baseline_path.read_text(encoding="utf-8"))
    baseline_doc["payload"]["free_bytes"] = ready["total_free"]
    baseline_path.write_text(json.dumps(baseline_doc, indent=2) + "\n", encoding="utf-8")
    # Rebuild the live artefact with the same reading after changing Stage 3.
    art_dir = disp / "artefacts" / INDEP5_RUN
    live_body = art_dir / f"{live['live_baseline_artefact_id']}.bin"
    live_payload = json.loads(live_body.read_text(encoding="utf-8"))
    live_payload["raw"]["free_bytes"] = ready["total_free"]
    live_payload["raw"]["sysinfo"]["total_free"] = str(ready["total_free"])
    live_payload["raw"]["sysinfo"]["chip_free"] = str(ready["chip_free"])
    live_payload["raw"]["sysinfo"]["fast_free"] = str(ready["fast_free"])
    live_payload["semantic"]["free_bytes"] = ready["total_free"]
    content = json.dumps(live_payload, sort_keys=True).encode("utf-8")
    live_body.write_bytes(content)
    digest = hashlib.sha256(content).hexdigest()
    index = json.loads((art_dir / "index.json").read_text(encoding="utf-8"))
    for item in index["artefacts"]:
        if item["artefact_id"] == live["live_baseline_artefact_id"]:
            item["content_digest"] = digest
    (art_dir / "index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
    baseline_doc["payload"]["live_baseline_content_digest"] = digest
    baseline_path.write_text(json.dumps(baseline_doc, indent=2) + "\n", encoding="utf-8")
    live_admission["free_bytes"] = ready["total_free"]
    live_admission["markers"]["live_baseline_content_digest"] = digest
    (
        disp
        / "runs"
        / INDEP5_RUN
        / "evidence"
        / acceptance.LIVE_BASELINE_ADMISSION_FILENAME
    ).write_text(json.dumps(live_admission, indent=2) + "\n", encoding="utf-8")
    sealed["live_baseline_admission"] = live_admission
    (
        disp
        / "runs"
        / INDEP5_RUN
        / "evidence"
        / APPLICATION_READY_ADMISSION_FILENAME
    ).write_text(json.dumps(sealed, indent=2) + "\n", encoding="utf-8")
    qualified["result_sections"]["application_ready_baseline"] = sealed
    return qualified


def test_qualified_scope_functional_pass_requires_application_ready_evidence(indep5):
    summary, disp = indep5
    summary = _make_within_tolerance_pass(summary, disp, final_free=9_556_400 - 64)
    qualified = _upgrade_to_qualified_application_ready(summary, disp)
    result = _assess(qualified, disp)
    assert result["verdict"] == acceptance.VERDICT_FUNCTIONAL_PASS, result["unsatisfied"]
    assert result["scope"] == "qualified_environment"
    assert result["profile_id"] == qualified["profile_id"]


def test_qualified_scope_requires_exact_64_byte_tolerance(indep5):
    summary, disp = indep5
    summary = _make_within_tolerance_pass(summary, disp, final_free=9_556_400 - 32)
    qualified = _upgrade_to_qualified_application_ready(summary, disp)
    run_dir = disp / "runs" / INDEP5_RUN
    _edit_json(
        run_dir / "evidence" / "05_execute.json",
        lambda data: data["payload"]["application_lifecycle"]["resources"].update(
            tolerance_bytes=32
        ),
    )
    _edit_json(
        run_dir / "evidence" / "08_application_lifecycle_final.json",
        lambda data: data["payload"]["evidence"]["resources"].update(
            tolerance_bytes=32
        ),
    )
    result = _assess(qualified, disp)
    assert result["verdict"] == acceptance.VERDICT_REJECTED
    assert "reclamation_measured_against_sealed_tolerance" in result["unsatisfied"]


def test_qualified_scope_rejects_missing_application_ready_evidence(indep5):
    summary, disp = indep5
    summary = _make_within_tolerance_pass(summary, disp, final_free=9_556_400 - 64)
    qualified = _upgrade_to_qualified_application_ready(summary, disp)
    (
        disp
        / "runs"
        / INDEP5_RUN
        / "evidence"
        / acceptance.APPLICATION_READY_ADMISSION_FILENAME
    ).unlink()
    result = _assess(qualified, disp)
    assert result["verdict"] == acceptance.VERDICT_REJECTED
    assert "retained_evidence_complete_and_valid" in result["unsatisfied"]


def test_qualified_scope_rejects_unbacked_qualification_evidence(indep5):
    summary, disp = indep5
    summary = _make_within_tolerance_pass(summary, disp, final_free=9_556_400 - 64)
    qualified = _upgrade_to_qualified_application_ready(summary, disp)
    (disp / "runs" / "qualification-run" / "result.json").unlink()
    result = _assess(qualified, disp)
    assert result["verdict"] == acceptance.VERDICT_REJECTED
    assert "retained_evidence_complete_and_valid" in result["unsatisfied"]


def test_qualified_scope_never_overwrites_cold_failure(indep5):
    summary, disp = indep5
    summary = _make_within_tolerance_pass(summary, disp, final_free=9_556_400 - 64)
    qualified = _upgrade_to_qualified_application_ready(summary, disp)
    qualified["historical_cold_start_failure_overwritten"] = True
    result = _assess(qualified, disp)
    assert result["verdict"] == acceptance.VERDICT_REJECTED
    assert "cold_start_failure_preserved_independently" in result["unsatisfied"]


def test_qualified_scope_cannot_relabel_retained_cold_failure(indep5):
    summary, disp = indep5
    summary = _make_within_tolerance_pass(summary, disp, final_free=9_556_400 - 64)
    qualified = _upgrade_to_qualified_application_ready(summary, disp)
    qualified["result_sections"]["cold_start_comparison"]["verdict"] = "PASS"
    result = _assess(qualified, disp)
    assert result["verdict"] == acceptance.VERDICT_REJECTED
    assert "cold_start_section_matches_retained_qualification" in result["unsatisfied"]


def test_qualified_scope_refuses_vacuous_protected_record_preservation(indep5):
    summary, disp = indep5
    summary = _make_within_tolerance_pass(summary, disp, final_free=9_556_400 - 64)
    qualified = _upgrade_to_qualified_application_ready(summary, disp)
    qualified["protected_records_before"] = {}
    qualified["protected_records_after"] = {}
    result = _assess(qualified, disp)
    assert result["verdict"] == acceptance.VERDICT_REJECTED
    assert "held_legacy_target_refused_and_preserved" in result["unsatisfied"]


def test_qualified_scope_hold_stops_application_contact(indep5):
    summary, disp = indep5
    summary = _make_within_tolerance_pass(summary, disp, final_free=9_556_400 - 64)
    qualified = _upgrade_to_qualified_application_ready(summary, disp)
    qualified["qualified_execution"]["qualification"]["disposition_after"] = "TAINTED"
    result = _assess(qualified, disp)
    assert result["verdict"] == acceptance.VERDICT_REJECTED
    assert "mandatory_hold_stopped_contact" in result["unsatisfied"]


def test_missing_live_baseline_artefact_with_live_markers_is_refused(indep5):
    summary, disp = indep5
    live = _upgrade_to_current_live_baseline(disp)
    art_dir = disp / "artefacts" / INDEP5_RUN
    index = json.loads((art_dir / "index.json").read_text(encoding="utf-8"))
    index["artefacts"] = [
        e for e in index["artefacts"] if e["domain"] != acceptance.LIVE_BASELINE_DOMAIN
    ]
    (art_dir / "index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
    (art_dir / f"{live['live_baseline_artefact_id']}.bin").unlink()
    (art_dir / f"{live['live_baseline_artefact_id']}.json").unlink()
    facts, problems = acceptance.inspect_run_evidence(disp, INDEP5_RUN)
    assert facts["durable_artefact_contract"] == "current"
    assert any("exactly one baseline_observation" in p for p in problems)
    assert _assess(summary, disp)["verdict"] == acceptance.VERDICT_REJECTED


def test_cannot_downgrade_current_to_historical_by_removing_artefact_and_markers(indep5):
    """Sealed admission keeps the current contract even after artefact/marker removal."""
    summary, disp = indep5
    live = _upgrade_to_current_live_baseline(disp)
    art_dir = disp / "artefacts" / INDEP5_RUN
    index = json.loads((art_dir / "index.json").read_text(encoding="utf-8"))
    index["artefacts"] = [
        e for e in index["artefacts"] if e["domain"] != acceptance.LIVE_BASELINE_DOMAIN
    ]
    (art_dir / "index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
    (art_dir / f"{live['live_baseline_artefact_id']}.bin").unlink()
    (art_dir / f"{live['live_baseline_artefact_id']}.json").unlink()
    baseline_path = disp / "runs" / INDEP5_RUN / "evidence" / "03_baseline.json"

    def strip_live(data: dict) -> None:
        payload = data["payload"]
        payload["fictional"] = True
        for key in list(payload):
            if key.startswith("live_"):
                del payload[key]

    _edit_json(baseline_path, strip_live)
    facts, problems = acceptance.inspect_run_evidence(disp, INDEP5_RUN)
    assert facts["durable_artefact_contract"] == "current"
    assert any("sealed live_baseline_admission.json" in p or "exactly one" in p for p in problems)
    assert _assess(summary, disp)["verdict"] == acceptance.VERDICT_REJECTED


def test_stage3_and_reclamation_baselines_must_agree(indep5):
    summary, disp = indep5
    _upgrade_to_current_live_baseline(disp)

    def mutate_stage3(data: dict) -> None:
        data["payload"]["free_bytes"] = 9556400 - 8

    _edit_json(disp / "runs" / INDEP5_RUN / "evidence" / "03_baseline.json", mutate_stage3)
    # Keep sealed admission free_bytes at the original Stage 3 value so the
    # refusal is about Stage 3 vs reclamation disagreement / admission mismatch.
    facts, problems = acceptance.inspect_run_evidence(disp, INDEP5_RUN)
    assert any(
        "does not agree with the baseline used in final reclamation" in p
        or "admission free_bytes does not match Stage 3" in p
        or "artefact free_bytes does not match Stage 3" in p
        for p in problems
    )
    assert _assess(summary, disp)["verdict"] == acceptance.VERDICT_REJECTED


def test_fabricated_live_baseline_digest_is_refused(indep5):
    summary, disp = indep5
    _upgrade_to_current_live_baseline(disp)
    baseline_path = disp / "runs" / INDEP5_RUN / "evidence" / "03_baseline.json"

    def mutate(data: dict) -> None:
        data["payload"]["live_baseline_content_digest"] = "0" * 64

    _edit_json(baseline_path, mutate)
    facts, problems = acceptance.inspect_run_evidence(disp, INDEP5_RUN)
    assert any("content digest does not match" in p for p in problems)
    assert _assess(summary, disp)["verdict"] == acceptance.VERDICT_REJECTED


def test_duplicate_live_baseline_artefact_is_refused(indep5):
    summary, disp = indep5
    _upgrade_to_current_live_baseline(disp)
    from atestframework.adapt.live_baseline import (
        LIVE_BASELINE_DOMAIN,
        build_live_baseline_artefact,
    )
    from atestframework.lifecycle.durable_artefacts import DurableRetainedArtefactStore

    store = DurableRetainedArtefactStore.load(disp / "artefacts" / INDEP5_RUN)
    store.retain(
        domain=LIVE_BASELINE_DOMAIN,
        payload=build_live_baseline_artefact(
            run_id=INDEP5_RUN,
            session_id="other-session",
            target_id=INDEP5,
            objective_id="OBJ",
            observer="sysinfo.total_free",
            observed_at="2026-12-06T12:00:01Z",
            free_bytes=9556400,
            sysinfo={"total_free": "9556400"},
        ),
    )
    facts, problems = acceptance.inspect_run_evidence(disp, INDEP5_RUN)
    assert facts["durable_artefact_contract"] == "invalid"
    assert any("duplicate" in p for p in problems)
    assert _assess(summary, disp)["verdict"] == acceptance.VERDICT_REJECTED


def test_inconsistent_sysinfo_measurement_is_refused(indep5):
    summary, disp = indep5
    live = _upgrade_to_current_live_baseline(disp)
    art_dir = disp / "artefacts" / INDEP5_RUN
    body = art_dir / f"{live['live_baseline_artefact_id']}.bin"
    payload = json.loads(body.read_bytes().decode("utf-8"))
    payload["raw"]["sysinfo"]["total_free"] = "1"
    content = json.dumps(payload, sort_keys=True).encode("utf-8")
    body.write_bytes(content)
    index = json.loads((art_dir / "index.json").read_text(encoding="utf-8"))
    for entry in index["artefacts"]:
        if entry["artefact_id"] == live["live_baseline_artefact_id"]:
            entry["content_digest"] = hashlib.sha256(content).hexdigest()
    (art_dir / "index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
    # Keep Stage 3 markers pointing at the new digest so the refusal is about
    # measurement entailment, not a digest mismatch.
    def mutate(data: dict) -> None:
        data["payload"]["live_baseline_content_digest"] = hashlib.sha256(content).hexdigest()

    _edit_json(disp / "runs" / INDEP5_RUN / "evidence" / "03_baseline.json", mutate)
    facts, problems = acceptance.inspect_run_evidence(disp, INDEP5_RUN)
    assert any("does not entail the Stage 3 reading" in p for p in problems)
    assert _assess(summary, disp)["verdict"] == acceptance.VERDICT_REJECTED


def test_arbitrary_extra_artefact_domain_is_refused(indep5):
    summary, disp = indep5
    from atestframework.lifecycle.durable_artefacts import DurableRetainedArtefactStore

    store = DurableRetainedArtefactStore.load(disp / "artefacts" / INDEP5_RUN)
    store.retain(
        domain="foreign_domain",
        payload={
            "binding": {"run_id": INDEP5_RUN, "verification_stage": "post_cleanup"},
            "raw": {},
            "semantic": {},
        },
    )
    facts, problems = acceptance.inspect_run_evidence(disp, INDEP5_RUN)
    assert any("unexpected durable artefact domains" in p for p in problems)
    assert _assess(summary, disp)["verdict"] == acceptance.VERDICT_REJECTED


def test_end_to_end_current_format_via_actual_evidence_generation_path(indep5, tmp_path, monkeypatch):
    """Positive path: retain + verify + publish + seal, then accept FUNCTIONAL_PASS."""
    from types import SimpleNamespace

    from atestframework.adapt import live_baseline as lb
    from atestframework.adapt.live_baseline import (
        LIVE_BASELINE_ADMISSION_FILENAME,
        LIVE_BASELINE_ADMISSION_SCHEMA,
        LIVE_BASELINE_DOMAIN,
        build_live_baseline_artefact,
        verify_live_baseline,
    )
    from atestframework.adapt.observation import build_public_baseline_payload
    from atestframework.admit import registered_binding as rb
    from atestframework.admit.registered_binding import (
        RegisteredLoopbackBinding,
        attach_binding_to_run,
    )
    from atestframework.lifecycle.durable_artefacts import DurableRetainedArtefactStore
    from atestframework.lifecycle.runner import LifecycleRunner

    summary, disp = indep5
    session_id = summary["managed_session"]["session_id"]
    objective_id = summary["objective_id"]
    free_bytes = 9556400
    sysinfo = {"total_free": str(free_bytes), "chip_free": "2027528", "fast_free": str(free_bytes - 2027528)}
    observed_at = lb.utc_timestamp()

    binding = RegisteredLoopbackBinding(
        machine_id=INDEP5,
        adapter_name="disposable_lifecycle",
        objective_id=objective_id,
        registry_root=str(tmp_path / "registry"),
        authoritative_disposition_dir=str(disp),
        endpoint_host="127.0.0.1",
        endpoint_port=16808,
        session_id=session_id,
        session_pid=28800,
        session_creation_token="token-e2e",
    )
    rb._GENUINE_BINDINGS.add(binding)
    attach_binding_to_run(binding, INDEP5_RUN)

    store = DurableRetainedArtefactStore.load(disp / "artefacts" / INDEP5_RUN)
    record = store.retain(
        domain=LIVE_BASELINE_DOMAIN,
        payload=build_live_baseline_artefact(
            run_id=INDEP5_RUN,
            session_id=session_id,
            target_id=INDEP5,
            objective_id=objective_id,
            observer="sysinfo.total_free",
            observed_at=observed_at,
            free_bytes=free_bytes,
            sysinfo=sysinfo,
        ),
    )
    markers = {
        "live_current_run_observation": True,
        "live_baseline_provenance_tier": lb.LIVE_PROVENANCE_TIER,
        "live_baseline_provenance_source": lb.LIVE_PROVENANCE_SOURCE,
        "live_baseline_run_id": INDEP5_RUN,
        "live_baseline_session_id": session_id,
        "live_baseline_target_id": INDEP5,
        "live_baseline_observer": "sysinfo.total_free",
        "live_baseline_observed_at_utc": observed_at,
        "live_baseline_artefact_id": record.artefact_id,
        "live_baseline_content_digest": record.content_digest,
    }
    admission = verify_live_baseline(
        markers,
        run_id=INDEP5_RUN,
        free_bytes=free_bytes,
        binding=binding,
        artefact_root=disp / "artefacts" / INDEP5_RUN,
        verify_session=lambda b: SimpleNamespace(
            session_id=b.session_id,
            session_pid=b.session_pid,
            session_creation_token=b.session_creation_token,
        ),
    )
    published = build_public_baseline_payload(
        free_bytes=free_bytes,
        paths=[],
        owned_paths=[],
        environment="workbench",
        fictional=False,
        live=markers,
        live_admission=admission,
    )
    baseline_doc = {
        "name": "baseline",
        "stage": 3,
        "payload": published,
        "note": "",
    }
    (disp / "runs" / INDEP5_RUN / "evidence" / "03_baseline.json").write_text(
        json.dumps(baseline_doc, indent=2) + "\n", encoding="utf-8"
    )

    # Seal through the runner helper used after Stage 3 persistence.
    runner = LifecycleRunner(
        SimpleNamespace(runs=disp / "runs"),
        SimpleNamespace(registered_loopback_binding=binding),
        target_id="consumer-amigaos31-avail-workload",
        machine_id=INDEP5,
    )
    runner._live_admission = admission
    runner._seal_live_baseline_admission(
        INDEP5_RUN,
        SimpleNamespace(free_bytes=free_bytes),
        published,
    )
    assert (disp / "runs" / INDEP5_RUN / "evidence" / LIVE_BASELINE_ADMISSION_FILENAME).is_file()
    sealed = json.loads(
        (disp / "runs" / INDEP5_RUN / "evidence" / LIVE_BASELINE_ADMISSION_FILENAME).read_text(
            encoding="utf-8"
        )
    )
    assert sealed["schema"] == LIVE_BASELINE_ADMISSION_SCHEMA
    assert sealed["markers"] == markers

    summary = _make_within_tolerance_pass(summary, disp, final_free=free_bytes - 64)
    facts, problems = acceptance.inspect_run_evidence(
        disp,
        INDEP5_RUN,
        machine_id=INDEP5,
        session_id=session_id,
        objective_id=objective_id,
    )
    assert problems == [], problems
    assert facts["durable_artefact_contract"] == "current"
    assert facts["verified_artefact_count"] == acceptance.CURRENT_DURABLE_ARTEFACTS
    passed = _assess(summary, disp)
    assert passed["verdict"] == acceptance.VERDICT_FUNCTIONAL_PASS, passed["unsatisfied"]
