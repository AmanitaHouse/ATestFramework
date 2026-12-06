"""Offline acceptance verdict for the independent AmigaOS 3.1 consumer workflow.

The verdict is derived only from retained evidence and never from emulator
teardown. Successful teardown is reported separately and is necessary but never
sufficient. Three verdicts are distinguished:

``FUNCTIONAL_PASS`` (exit 0)
    The workload passed functionally, the disposition stayed ``CLEAN`` and the
    wrong-expected follow-up produced a clean functional ``FAIL``.
``DEFECT_DETECTION_DEMONSTRATED`` (exit 2)
    The workload's assertions were satisfied, but post-cleanup reclamation
    failed beyond tolerance; the framework tainted the target with this run's
    identifier and refused the follow-up run before contact. This demonstrates
    defect detection. It is not a functional application PASS.
``REJECTED`` (exit 1)
    Any required criterion is unmet or unverifiable, including incomplete
    evidence, a missing or fabricated return code, an unexpected disposition
    transition or an unexpected follow-up outcome.

All inspection here is read-only.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

VERDICT_FUNCTIONAL_PASS = "FUNCTIONAL_PASS"
VERDICT_DEFECT_DETECTION = "DEFECT_DETECTION_DEMONSTRATED"
VERDICT_REJECTED = "REJECTED"
VERDICT_EXIT_CODES = {
    VERDICT_FUNCTIONAL_PASS: 0,
    VERDICT_DEFECT_DETECTION: 2,
    VERDICT_REJECTED: 1,
}

REQUIRED_EVIDENCE_ITEMS = (
    "baseline",
    "prepare",
    "execute",
    "application_lifecycle",
    "assertions",
    "retrieved",
    "cleanup",
    "application_lifecycle_final",
)
EXPECTED_DURABLE_ARTEFACTS = 9
RECLAIM_TAINT_TEXT = "free memory not restored to baseline"

LIMITATION_REFUSAL = "observe_amiga_dos_command admits only"
EXEC_REFUSAL = "physical EXEC operation 'amiga_exec' is blocked"
BYPASS_REFUSAL = "disposition bypass refused"
OUTSIDE_SESSION_REFUSAL = "managed session verification failed"
_PRELAUNCH_CLEAN = re.compile(r"authoritative_disposition=CLEAN, admissible=True")


def _load_json(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


class _Criteria:
    def __init__(self) -> None:
        self.items: list[dict] = []

    def check(self, name: str, ok: bool, detail: str) -> bool:
        self.items.append({"criterion": name, "satisfied": bool(ok), "detail": detail})
        return bool(ok)

    def all_satisfied(self, names: tuple[str, ...] | None = None) -> bool:
        selected = [c for c in self.items if names is None or c["criterion"] in names]
        return bool(selected) and all(c["satisfied"] for c in selected)


def inspect_run_evidence(disposition_dir: Path, run_id: str) -> tuple[dict, list[str]]:
    """Read-only inspection of one retained run's durable evidence."""
    from atestframework.amiga_dos_oracle import evaluate_avail_oracle
    from atestframework.lifecycle.durable_artefacts import (
        DurableRetainedArtefactStore,
        decode_observation_payload,
    )

    problems: list[str] = []
    run_dir = disposition_dir / "runs" / run_id
    facts: dict = {"run_id": run_id, "run_dir": str(run_dir)}
    if not run_id or not run_dir.is_dir():
        return facts, [f"retained run directory missing: {run_dir}"]

    result = _load_json(run_dir / "result.json")
    if result is None:
        problems.append("result.json missing or unreadable")
    facts["result"] = result

    index = (
        json.loads((run_dir / "evidence_index.json").read_text(encoding="utf-8"))
        if (run_dir / "evidence_index.json").is_file()
        else None
    )
    index_items = {str(i.get("name")): i for i in (index or []) if isinstance(i, dict)}
    missing_items = []
    for name in REQUIRED_EVIDENCE_ITEMS:
        item = index_items.get(name)
        payload_file = run_dir / "evidence" / str((item or {}).get("payload_file") or "")
        if (
            item is None
            or item.get("status") != "durably_persisted"
            or not payload_file.is_file()
        ):
            missing_items.append(name)
    facts["evidence_items_missing"] = missing_items
    if missing_items:
        problems.append(f"evidence index items not durably persisted: {missing_items}")

    execute = _load_json(run_dir / "evidence" / "05_execute.json") or {}
    exec_payload = execute.get("payload") or {}
    rc = exec_payload.get("rc")
    facts["recorded_command_rc"] = rc if isinstance(rc, int) and not isinstance(rc, bool) else None
    output = exec_payload.get("output")
    facts["recorded_command_output"] = output if isinstance(output, str) else None
    if facts["recorded_command_rc"] is None:
        problems.append("actual command return code not recorded in 05_execute evidence")
    resources = (exec_payload.get("application_lifecycle") or {}).get("resources") or {}
    tolerance = resources.get("tolerance_bytes")
    facts["reclaim_tolerance_bytes"] = tolerance if isinstance(tolerance, int) else None

    assertions = _load_json(run_dir / "evidence" / "06_assertions.json") or {}
    facts["assertions_passed"] = (assertions.get("payload") or {}).get("passed") is True

    oracle_ok = False
    oracle_detail = "not evaluated"
    if facts["recorded_command_rc"] is not None and facts["recorded_command_output"] is not None:
        oracle_ok, oracle_detail, parsed = evaluate_avail_oracle(
            facts["recorded_command_output"], facts["recorded_command_rc"]
        )
        if parsed is not None:
            if not (1_500_000 <= parsed.chip.maximum <= 2_200_000):
                oracle_ok = False
                oracle_detail = f"unexpected Chip Maximum {parsed.chip.maximum}"
            if not (7_500_000 <= parsed.fast.maximum <= 8_600_000):
                oracle_ok = False
                oracle_detail = f"unexpected Fast Maximum {parsed.fast.maximum}"
    facts["avail_oracle_ok"] = oracle_ok
    facts["avail_oracle_detail"] = oracle_detail

    artefact_dir = disposition_dir / "artefacts" / run_id
    records = []
    try:
        store = DurableRetainedArtefactStore.load(artefact_dir)
        records = sorted(store._records.values(), key=lambda r: int(r.captured_seq))
    except Exception as exc:  # noqa: BLE001
        problems.append(f"durable artefact reload or digest verification failed: {exc}")
    facts["verified_artefact_count"] = len(records)
    if len(records) != EXPECTED_DURABLE_ARTEFACTS:
        problems.append(
            f"expected {EXPECTED_DURABLE_ARTEFACTS} verified durable artefacts, got {len(records)}"
        )
    reclaim_delta = None
    cleanup_presence = None
    for rec in records:
        payload = decode_observation_payload(rec.content)
        stage = str((payload.get("binding") or {}).get("verification_stage") or "")
        raw = payload.get("raw") or {}
        if stage == "post_cleanup" and rec.domain == "resources":
            reclaim_delta = raw.get("reclaim_delta_bytes")
        if stage == "post_cleanup" and rec.domain == "filesystem":
            cleanup_presence = raw.get("presence_status")
    facts["reclaim_delta_bytes"] = reclaim_delta if isinstance(reclaim_delta, int) else None
    facts["post_cleanup_presence_status"] = cleanup_presence
    return facts, problems


def _find_retained_message(disposition_dir: Path | None, needle: str) -> str:
    if disposition_dir is None:
        return ""
    for path in sorted((disposition_dir / "runs").glob("blocked-*/result.json")):
        data = _load_json(path) or {}
        for msg in data.get("messages") or []:
            if needle in str(msg):
                return f"{path.parent.name}: {msg}"
    return ""


def assess(summary: dict, *, disposition_dir: Path | None = None) -> dict:
    """Assess one workflow summary against retained evidence (read-only)."""
    c = _Criteria()
    install = summary.get("installation") or {}
    pre = summary.get("prelaunch_negatives") or {}
    session = summary.get("managed_session") or {}
    genuine = summary.get("genuine_execution") or {}
    registered = summary.get("registered_target") or {}
    machine_id = str(registered.get("machine_id") or "")
    if disposition_dir is None and registered.get("authoritative_disposition_dir"):
        disposition_dir = Path(str(registered["authoritative_disposition_dir"]))

    c.check(
        "installation_non_editable_distinct_from_rc2",
        install.get("editable") is False and install.get("distinct_from_rc2") is True,
        f"editable={install.get('editable')} distinct_from_rc2={install.get('distinct_from_rc2')}",
    )
    held = pre.get("held_legacy_target") or {}
    c.check(
        "held_legacy_target_refused_and_preserved",
        held.get("checked") is True
        and held.get("disposition") == "TAINTED"
        and held.get("admissible") is False
        and held.get("prelaunch_exit_code") not in (None, 0)
        and held.get("preserved_byte_for_byte") is True
        and bool(held.get("sha256_before"))
        and held.get("sha256_before") == held.get("sha256_after"),
        f"disposition={held.get('disposition')} sha256={held.get('sha256_after')}",
    )
    for key, needle, name in (
        ("limitation_observe_amiga_dos_command_avail", LIMITATION_REFUSAL, "limitation_refused_for_stated_reason"),
        ("prohibited_amiga_exec", EXEC_REFUSAL, "amiga_exec_refused_for_stated_reason"),
    ):
        entry = pre.get(key) or {}
        stderr = str(entry.get("stderr") or "")
        c.check(
            name,
            entry.get("exit_code") not in (None, 0) and needle in stderr,
            stderr[-240:] or "no refusal text retained",
        )
    bypass = pre.get("state_dir_bypass_attempt") or {}
    bypass_stderr = str(bypass.get("stderr") or "")
    c.check(
        "state_dir_bypass_refused",
        bypass.get("exit_code") not in (None, 0)
        and BYPASS_REFUSAL in bypass_stderr
        and bypass.get("bypass_targets_created") is False,
        bypass_stderr[-240:] or "no refusal text retained",
    )
    nosess = pre.get("outside_managed_session_attempt") or {}
    nosess_msgs = [str(m) for m in nosess.get("messages") or []]
    nosess_source = next((m for m in nosess_msgs if OUTSIDE_SESSION_REFUSAL in m), "")
    if not nosess_source and "messages" not in nosess:
        nosess_source = _find_retained_message(disposition_dir, OUTSIDE_SESSION_REFUSAL)
    c.check(
        "outside_session_refused_before_contact",
        nosess.get("infrastructure") == "PREREQUISITE_BLOCKED"
        and nosess.get("functional") == "NOT_EXECUTED"
        and bool(nosess_source),
        nosess_source
        or f"outcome={nosess.get('infrastructure')}/{nosess.get('functional')}; no managed-session refusal retained",
    )

    teardown_verified = session.get("teardown_verified") is True
    c.check(
        "managed_session_teardown_verified",
        teardown_verified and session.get("post_check_endpoint_free") is True,
        f"status={session.get('status')} teardown_verified={session.get('teardown_verified')}",
    )
    c.check(
        "summary_held_target_preserved",
        summary.get("held_target_preserved") is True,
        str(summary.get("held_target_preserved")),
    )

    before = genuine.get("disposition_before_primary")
    before_source = "inner report"
    if before is None and _PRELAUNCH_CLEAN.search(bypass_stderr):
        before, before_source = "CLEAN", "pre-launch admission inspection in bypass refusal"
    c.check(
        "disposition_clean_before_primary",
        before == "CLEAN",
        f"{before} ({before_source})" if before else "pre-run disposition not retained",
    )

    pos = genuine.get("positive_run_result") or {}
    run_id = str(pos.get("run_id") or "")
    facts: dict = {}
    problems: list[str] = []
    if run_id and disposition_dir is not None:
        facts, problems = inspect_run_evidence(disposition_dir, run_id)
    else:
        problems = ["no primary run executed or retained"]
    retained_result = facts.get("result") or {}
    consistent = bool(retained_result) and all(
        retained_result.get(k) == pos.get(k)
        for k in ("run_id", "functional", "infrastructure", "cleanup", "evidence_completeness", "tainted")
    )
    c.check(
        "retained_evidence_complete_and_valid",
        not problems
        and not genuine.get("evidence_problems")
        and consistent
        and retained_result.get("evidence_completeness") == "COMPLETE"
        and retained_result.get("infrastructure") == "COMPLETED",
        "; ".join(problems + list(genuine.get("evidence_problems") or []))
        or (
            f"{facts.get('verified_artefact_count')} verified artefacts; "
            f"completeness={retained_result.get('evidence_completeness')}; "
            f"result.json consistent={consistent}"
        ),
    )
    rc = facts.get("recorded_command_rc")
    c.check(
        "actual_command_return_code_recorded",
        rc == 0 and facts.get("avail_oracle_ok") is True,
        f"recorded rc={rc}; oracle: {facts.get('avail_oracle_detail', 'not evaluated')}",
    )

    record_after = genuine.get("disposition_record_after_primary")
    record_source = "inner report"
    if not isinstance(record_after, dict) and disposition_dir is not None and machine_id:
        record_after = _load_json(disposition_dir / "targets" / f"{machine_id}.json")
        record_source = "retained authoritative record (read-only)"
    record_after = record_after or {}
    followup = genuine.get("followup_check") or {}
    fu_result = followup.get("result") or {}

    pass_names = ("functional_pass_clean_transition", "wrong_expected_followup_clean_fail")
    c.check(
        pass_names[0],
        retained_result.get("functional") == "PASS"
        and retained_result.get("cleanup") == "CLEAN"
        and retained_result.get("tainted") is False
        and genuine.get("disposition_after_primary") == "CLEAN"
        and record_after.get("disposition") == "CLEAN",
        f"functional={retained_result.get('functional')} cleanup={retained_result.get('cleanup')} "
        f"disposition_after={record_after.get('disposition')} ({record_source})",
    )
    c.check(
        pass_names[1],
        followup.get("mode") == "wrong_expected_functional_fail_check"
        and followup.get("exit_code") not in (None, 0)
        and fu_result.get("functional") == "FAIL"
        and fu_result.get("infrastructure") == "COMPLETED"
        and fu_result.get("cleanup") == "CLEAN"
        and followup.get("disposition_after") == "CLEAN",
        f"mode={followup.get('mode')} result={fu_result.get('functional')}/"
        f"{fu_result.get('infrastructure')}/{fu_result.get('cleanup')}",
    )

    defect_names = (
        "assertions_satisfied_before_cleanup",
        "reclaim_taint_bound_to_this_run",
        "post_taint_followup_refused_before_contact",
    )
    tolerance = facts.get("reclaim_tolerance_bytes")
    delta = facts.get("reclaim_delta_bytes")
    c.check(
        defect_names[0],
        facts.get("assertions_passed") is True,
        f"stage 6 assertions passed={facts.get('assertions_passed')}",
    )
    taint_reason = str(record_after.get("reason") or "")
    c.check(
        defect_names[1],
        retained_result.get("functional") == "FAIL"
        and retained_result.get("cleanup") == "CLEANUP_FAILED"
        and retained_result.get("tainted") is True
        and record_after.get("disposition") == "TAINTED"
        and bool(run_id)
        and record_after.get("taint_run_id") == run_id
        and RECLAIM_TAINT_TEXT in taint_reason
        and isinstance(delta, int)
        and isinstance(tolerance, int)
        and abs(delta) > tolerance,
        f"disposition={record_after.get('disposition')} taint_run_id={record_after.get('taint_run_id')} "
        f"reclaim_delta={delta} tolerance={tolerance} reason={taint_reason!r} ({record_source})",
    )
    fu_msgs = " ".join(str(m) for m in fu_result.get("messages") or [])
    c.check(
        defect_names[2],
        followup.get("mode") == "post_taint_prerequisite_blocked_check"
        and fu_result.get("infrastructure") == "PREREQUISITE_BLOCKED"
        and fu_result.get("functional") == "NOT_EXECUTED"
        and "authoritative disposition TAINTED" in fu_msgs
        and bool(taint_reason)
        and taint_reason in fu_msgs,
        fu_msgs[-300:] or f"mode={followup.get('mode')}; no refusal retained",
    )

    common_names = tuple(
        c_["criterion"]
        for c_ in c.items
        if c_["criterion"] not in pass_names + defect_names
    )
    if c.all_satisfied(common_names) and c.all_satisfied(pass_names):
        verdict = VERDICT_FUNCTIONAL_PASS
        excluded = defect_names
    elif c.all_satisfied(common_names) and c.all_satisfied(defect_names):
        verdict = VERDICT_DEFECT_DETECTION
        excluded = pass_names
    else:
        verdict = VERDICT_REJECTED
        excluded = ()
    return {
        "schema": "atestframework.independent_consumer_acceptance.v1",
        "machine_id": machine_id,
        "primary_run_id": run_id or None,
        "verdict": verdict,
        "exit_code": VERDICT_EXIT_CODES[verdict],
        "functional_application_pass": verdict == VERDICT_FUNCTIONAL_PASS,
        "teardown_verified": teardown_verified,
        "teardown_note": "teardown verification is reported separately and never implies workload or evidence acceptance",
        "recorded_command_rc": rc,
        "criteria": [x for x in c.items if x["criterion"] not in excluded],
        "unsatisfied": [
            x["criterion"] for x in c.items if not x["satisfied"] and x["criterion"] not in excluded
        ],
    }
