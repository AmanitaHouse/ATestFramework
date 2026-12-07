"""Offline acceptance verdict for the independent AmigaOS 3.1 consumer workflow.

The verdict is derived only from retained evidence and never from emulator
teardown. Successful teardown is reported separately and is necessary but never
sufficient. Three verdicts are distinguished:

Both accepted verdicts depend on what the digest-verified post-cleanup
observations say, not merely on their presence: the assertions were
satisfied, the target was verified healthy, the application terminated in
order, owned files were confirmed absent and reclamation was measured
consistently against the sealed tolerance (at most 64 bytes).

``FUNCTIONAL_PASS`` (exit 0)
    The workload passed functionally, reclamation stayed within the sealed
    tolerance with no lifecycle issue, failed stage or message, the
    disposition stayed ``CLEAN`` and the wrong-expected follow-up produced a
    clean functional ``FAIL``.
``DEFECT_DETECTION_DEMONSTRATED`` (exit 2)
    Reclamation exceeded the sealed tolerance and that is the only failure
    the evidence records; the framework tainted the target with this run's
    identifier and refused the follow-up run before contact. This demonstrates
    defect detection. It is not a functional application PASS.
``REJECTED`` (exit 1)
    Any required criterion is unmet or unverifiable, including incomplete
    evidence, a missing or fabricated return code, an unhealthy target, a
    disorderly termination, unconfirmed cleanup, any failure in addition to
    reclamation, an unexpected disposition transition or an unexpected
    follow-up outcome.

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
# Historical application lifecycle evidence (before current-run live baseline
# provenance) retained nine durable artefacts and no baseline_observation.
# Current genuine disposable runs retain that set plus exactly one verified
# baseline_observation. The evaluator distinguishes the two contracts; it does
# not accept an arbitrary additional artefact.
HISTORICAL_DURABLE_ARTEFACTS = 9
CURRENT_DURABLE_ARTEFACTS = 10
EXPECTED_DURABLE_ARTEFACTS = HISTORICAL_DURABLE_ARTEFACTS  # retained alias
HISTORICAL_DOMAIN_COUNTS = {
    "filesystem": 3,
    "target_health": 2,
    "process_termination": 2,
    "resources": 2,
}
LIVE_BASELINE_DOMAIN = "baseline_observation"
LIVE_BASELINE_ADMISSION_FILENAME = "live_baseline_admission.json"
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


def _domain_counts(records: list) -> dict[str, int]:
    counts: dict[str, int] = {}
    for rec in records:
        counts[str(rec.domain)] = counts.get(str(rec.domain), 0) + 1
    return counts


def _baseline_evidence_payload(run_dir: Path) -> dict:
    doc = _load_json(run_dir / "evidence" / "03_baseline.json") or {}
    payload = doc.get("payload")
    return payload if isinstance(payload, dict) else doc if isinstance(doc, dict) else {}


def _extract_live_markers(baseline_payload: dict) -> dict | None:
    """Return the Stage 3 live markers, or None when none are declared."""
    from atestframework.adapt.live_baseline import PUBLIC_LIVE_BASELINE_FIELDS

    nested = baseline_payload.get("live")
    if isinstance(nested, dict):
        return dict(nested)
    flat = {k: baseline_payload[k] for k in PUBLIC_LIVE_BASELINE_FIELDS if k in baseline_payload}
    if not flat:
        return None
    return flat


def _load_sealed_live_admission(run_dir: Path) -> dict | None:
    from atestframework.adapt.live_baseline import LIVE_BASELINE_ADMISSION_SCHEMA

    doc = _load_json(run_dir / "evidence" / LIVE_BASELINE_ADMISSION_FILENAME)
    if doc is None:
        return None
    if doc.get("schema") != LIVE_BASELINE_ADMISSION_SCHEMA:
        return {"_invalid_schema": True, **doc}
    return doc


def _independent_identity(
    *,
    run_dir: Path,
    run_id: str,
    machine_id: str | None,
    session_id: str | None,
    objective_id: str | None,
) -> tuple[dict, list[str]]:
    """Identity taken from independently retained run records, not Stage 3 alone."""
    problems: list[str] = []
    marker = _load_json(run_dir / "marker.json") or {}
    result = _load_json(run_dir / "result.json") or {}
    identity = {
        "run_id": run_id,
        "marker_run_id": marker.get("run_id"),
        "marker_target_id": marker.get("target_id"),
        "result_run_id": result.get("run_id"),
        "result_target_id": result.get("target_id"),
        "machine_id": machine_id,
        "session_id": session_id,
        "objective_id": objective_id,
    }
    if marker.get("run_id") != run_id:
        problems.append("run marker run_id does not match the retained run directory")
    if result.get("run_id") not in (None, run_id):
        problems.append("result.json run_id does not match the retained run directory")
    if machine_id:
        if marker.get("target_id") not in (None, machine_id):
            problems.append("run marker target_id does not match the registered machine_id")
        if result.get("target_id") not in (None, "", machine_id) and not str(
            result.get("target_id") or ""
        ).startswith("consumer-"):
            # Consumer target_id may be the workload id; machine_id is authoritative.
            pass
    return identity, problems


def _validate_current_live_baseline(
    *,
    run_id: str,
    baseline_payload: dict,
    store,
    records: list,
    identity: dict,
    sealed_admission: dict | None,
    reclaim_baseline_free_bytes: int | None,
) -> list[str]:
    """Refuse missing, duplicate, inconsistent or fabricated current-run baseline evidence."""
    from atestframework.adapt.amigent.resource_measure import snapshot_from_sysinfo
    from atestframework.adapt.live_baseline import (
        LIVE_BASELINE_DOMAIN,
        LIVE_BASELINE_SCHEMA,
        validate_live_markers,
    )
    from atestframework.lifecycle.durable_artefacts import decode_observation_payload

    problems: list[str] = []
    baselines = [r for r in records if r.domain == LIVE_BASELINE_DOMAIN]
    if len(baselines) != 1:
        problems.append(
            f"current-format evidence requires exactly one {LIVE_BASELINE_DOMAIN} "
            f"artefact, got {len(baselines)}"
        )
        return problems
    record = baselines[0]
    if sealed_admission is None:
        problems.append(
            "current-format evidence requires sealed live_baseline_admission.json "
            "beside Stage 3 evidence"
        )
    elif sealed_admission.get("_invalid_schema"):
        problems.append("sealed live baseline admission schema not admitted")
        sealed_admission = None
    if baseline_payload.get("fictional") is not False:
        problems.append(
            "current-format Stage 3 baseline must declare fictional=false with live provenance"
        )
    markers = _extract_live_markers(baseline_payload)
    if markers is None:
        problems.append("current-format Stage 3 baseline is missing live provenance markers")
        return problems
    try:
        checked = validate_live_markers(markers)
    except Exception as exc:  # noqa: BLE001
        problems.append(f"live baseline markers refused: {exc}")
        return problems
    free_bytes = baseline_payload.get("free_bytes")
    if not _is_int(free_bytes) or free_bytes <= 0:
        problems.append("Stage 3 baseline free_bytes must be a positive int")
        return problems
    if checked["live_baseline_run_id"] != run_id:
        problems.append("live baseline run_id does not match the retained run")
    if identity.get("marker_run_id") not in (None, run_id):
        problems.append("live baseline run_id does not match the independently retained run marker")
    if identity.get("machine_id") and checked["live_baseline_target_id"] != identity["machine_id"]:
        problems.append("live baseline target_id does not match the registered machine_id")
    if identity.get("session_id") and checked["live_baseline_session_id"] != identity["session_id"]:
        problems.append("live baseline session_id does not match the independently retained session")
    if sealed_admission is not None:
        if sealed_admission.get("run_id") != run_id:
            problems.append("sealed live baseline admission run_id does not match the retained run")
        if sealed_admission.get("free_bytes") != free_bytes:
            problems.append("sealed live baseline admission free_bytes does not match Stage 3")
        sealed_markers = sealed_admission.get("markers")
        if not isinstance(sealed_markers, dict) or sealed_markers != checked:
            problems.append("sealed live baseline admission markers do not match Stage 3 markers")
        if identity.get("machine_id") and sealed_admission.get("target_id") not in (
            None,
            identity["machine_id"],
        ):
            problems.append("sealed live baseline admission target_id does not match machine_id")
        if identity.get("session_id") and sealed_admission.get("session_id") not in (
            None,
            identity["session_id"],
        ):
            problems.append("sealed live baseline admission session_id does not match session")
        if identity.get("objective_id") and sealed_admission.get("objective_id") not in (
            None,
            identity["objective_id"],
        ):
            problems.append(
                "sealed live baseline admission objective_id does not match the summary objective"
            )
    if checked["live_baseline_artefact_id"] != record.artefact_id:
        problems.append("live baseline artefact_id does not match the retained artefact")
    if checked["live_baseline_content_digest"] != record.content_digest:
        problems.append("live baseline content digest does not match the retained artefact")
    issues = store.verify(
        artefact_id=record.artefact_id,
        expected_digest=record.content_digest,
        domain=LIVE_BASELINE_DOMAIN,
    )
    if issues:
        problems.append(f"live baseline artefact digest verification failed: {issues}")
        return problems
    try:
        payload = decode_observation_payload(record.content)
    except Exception as exc:  # noqa: BLE001
        problems.append(f"live baseline artefact undecodable: {exc}")
        return problems
    bound = payload.get("binding") if isinstance(payload.get("binding"), dict) else {}
    raw = payload.get("raw") if isinstance(payload.get("raw"), dict) else {}
    semantic = payload.get("semantic") if isinstance(payload.get("semantic"), dict) else {}
    expected_binding = {
        "run_id": run_id,
        "session_id": checked["live_baseline_session_id"],
        "target_id": checked["live_baseline_target_id"],
        "verification_stage": "baseline",
    }
    for key, value in expected_binding.items():
        if bound.get(key) != value:
            problems.append(f"live baseline artefact binding {key} does not match Stage 3 markers")
    objective = bound.get("objective_id")
    if not isinstance(objective, str) or not objective.strip():
        problems.append("live baseline artefact binding objective_id must be a non-empty string")
    elif identity.get("objective_id") and objective != identity["objective_id"]:
        problems.append(
            "live baseline artefact objective_id does not match the independently retained objective"
        )
    if raw.get("schema") != LIVE_BASELINE_SCHEMA:
        problems.append("live baseline artefact schema not admitted")
    if raw.get("free_bytes") != free_bytes or semantic.get("free_bytes") != free_bytes:
        problems.append("live baseline artefact free_bytes does not match Stage 3")
    if raw.get("observer") != checked["live_baseline_observer"]:
        problems.append("live baseline artefact observer does not match Stage 3 markers")
    if raw.get("observed_at") != checked["live_baseline_observed_at_utc"]:
        problems.append("live baseline artefact timestamp does not match Stage 3 markers")
    if semantic.get("current_run_observation") is not True:
        problems.append("live baseline artefact must declare current_run_observation=true")
    if reclaim_baseline_free_bytes is not None and reclaim_baseline_free_bytes != free_bytes:
        problems.append(
            "Stage 3 baseline free_bytes does not agree with the baseline used in "
            "final reclamation assessment"
        )
    sysinfo = raw.get("sysinfo")
    if not isinstance(sysinfo, dict):
        problems.append("live baseline artefact carries no raw sysinfo")
        return problems
    try:
        snap, source = snapshot_from_sysinfo(sysinfo)
    except Exception as exc:  # noqa: BLE001
        problems.append(f"live baseline raw sysinfo unusable: {exc}")
        return problems
    if snap.free_bytes != free_bytes or source != checked["live_baseline_observer"]:
        problems.append("live baseline raw sysinfo does not entail the Stage 3 reading")
    return problems


def _validate_durable_artefact_contract(
    *,
    run_id: str,
    run_dir: Path,
    store,
    records: list,
    machine_id: str | None = None,
    session_id: str | None = None,
    objective_id: str | None = None,
    reclaim_baseline_free_bytes: int | None = None,
) -> tuple[str | None, list[str]]:
    """Return (contract_name, problems) for historical or current durable evidence.

    The applicable contract is established from trustworthy retained provenance:
    the sealed live-baseline admission, the durable ``baseline_observation``
    artefact and Stage 3 live markers. Any one of those signals selects the
    current contract; current-format evidence cannot be downgraded to historical
    merely by removing the artefact and its Stage 3 markers while a sealed
    admission remains.
    """
    counts = _domain_counts(records)
    unexpected = sorted(set(counts) - set(HISTORICAL_DOMAIN_COUNTS) - {LIVE_BASELINE_DOMAIN})
    problems: list[str] = []
    if unexpected:
        problems.append(f"unexpected durable artefact domains: {unexpected}")
    baseline_payload = _baseline_evidence_payload(run_dir)
    live_markers = _extract_live_markers(baseline_payload)
    baseline_count = counts.get(LIVE_BASELINE_DOMAIN, 0)
    sealed = _load_sealed_live_admission(run_dir)
    identity, identity_problems = _independent_identity(
        run_dir=run_dir,
        run_id=run_id,
        machine_id=machine_id,
        session_id=session_id,
        objective_id=objective_id,
    )
    problems.extend(identity_problems)

    current_signals = (
        sealed is not None
        or baseline_count > 0
        or live_markers is not None
        or baseline_payload.get("fictional") is False
    )
    if not current_signals:
        if len(records) != HISTORICAL_DURABLE_ARTEFACTS:
            problems.append(
                f"historical evidence expects {HISTORICAL_DURABLE_ARTEFACTS} verified "
                f"durable artefacts, got {len(records)}"
            )
        for domain, expected in HISTORICAL_DOMAIN_COUNTS.items():
            if counts.get(domain, 0) != expected:
                problems.append(
                    f"historical evidence expects {expected} {domain} artefacts, "
                    f"got {counts.get(domain, 0)}"
                )
        return ("historical", problems)

    if baseline_count > 1:
        problems.append(
            f"duplicate {LIVE_BASELINE_DOMAIN} artefacts refused ({baseline_count} found)"
        )
        return ("invalid", problems)

    if len(records) != CURRENT_DURABLE_ARTEFACTS:
        problems.append(
            f"current evidence expects {CURRENT_DURABLE_ARTEFACTS} verified durable "
            f"artefacts (nine lifecycle + one live baseline), got {len(records)}"
        )
    for domain, expected in HISTORICAL_DOMAIN_COUNTS.items():
        if counts.get(domain, 0) != expected:
            problems.append(
                f"current evidence expects {expected} {domain} artefacts, "
                f"got {counts.get(domain, 0)}"
            )
    problems.extend(
        _validate_current_live_baseline(
            run_id=run_id,
            baseline_payload=baseline_payload,
            store=store,
            records=records,
            identity=identity,
            sealed_admission=sealed,
            reclaim_baseline_free_bytes=reclaim_baseline_free_bytes,
        )
    )
    return ("current", problems)


def inspect_run_evidence(
    disposition_dir: Path,
    run_id: str,
    *,
    machine_id: str | None = None,
    session_id: str | None = None,
    objective_id: str | None = None,
) -> tuple[dict, list[str]]:
    """Read-only inspection of one retained run's durable evidence."""
    from atestframework.amiga_dos_oracle import evaluate_avail_oracle
    from atestframework.lifecycle import durable_artefacts
    from atestframework.lifecycle.durable_artefacts import (
        DurableRetainedArtefactStore,
        decode_observation_payload,
    )

    _ENTAILMENT = {
        "target_health": durable_artefacts._raw_entails_health_semantic,
        "process_termination": durable_artefacts._raw_entails_termination_semantic,
        "filesystem": durable_artefacts._raw_entails_filesystem_semantic,
        "resources": durable_artefacts._raw_entails_resources_semantic,
    }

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
    facts["reclaim_tolerance_bytes"] = tolerance if _is_int(tolerance) else None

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
    store = None
    try:
        store = DurableRetainedArtefactStore.load(artefact_dir)
        records = sorted(store._records.values(), key=lambda r: int(r.captured_seq))
    except Exception as exc:  # noqa: BLE001
        problems.append(f"durable artefact reload or digest verification failed: {exc}")
    facts["verified_artefact_count"] = len(records)
    facts["durable_artefact_domains"] = _domain_counts(records)
    post_cleanup: dict[str, list[dict]] = {}
    for rec in records:
        if rec.domain == LIVE_BASELINE_DOMAIN:
            continue
        try:
            payload = decode_observation_payload(rec.content)
        except Exception as exc:  # noqa: BLE001
            problems.append(
                f"durable artefact {getattr(rec, 'artefact_id', '?')} undecodable: {exc}"
            )
            continue
        stage = str((payload.get("binding") or {}).get("verification_stage") or "")
        if stage == "post_cleanup":
            post_cleanup.setdefault(str(rec.domain), []).append(payload)
    duplicated = sorted(d for d, items in post_cleanup.items() if len(items) != 1)
    if duplicated:
        problems.append(f"ambiguous post-cleanup observations for domains: {duplicated}")
    reclaim_baseline = None
    resource_items = post_cleanup.get("resources") or []
    if len(resource_items) == 1:
        raw_res = resource_items[0].get("raw") or {}
        if _is_int(raw_res.get("baseline_free_bytes")):
            reclaim_baseline = raw_res.get("baseline_free_bytes")
    if store is not None:
        contract, contract_problems = _validate_durable_artefact_contract(
            run_id=run_id,
            run_dir=run_dir,
            store=store,
            records=records,
            machine_id=machine_id,
            session_id=session_id,
            objective_id=objective_id,
            reclaim_baseline_free_bytes=reclaim_baseline,
        )
        facts["durable_artefact_contract"] = contract
        problems.extend(contract_problems)
    else:
        facts["durable_artefact_contract"] = None

    def single(domain: str) -> tuple[dict, dict]:
        items = post_cleanup.get(domain) or []
        if len(items) != 1:
            return {}, {}
        return (items[0].get("raw") or {}), (items[0].get("semantic") or {})

    def entailment_issues(domain: str, raw: dict, sem: dict) -> list[str]:
        if not raw or not sem:
            return [f"post-cleanup {domain} observation missing"]
        return list(_ENTAILMENT[domain](raw, sem))

    final_doc = _load_json(run_dir / "evidence" / "08_application_lifecycle_final.json") or {}
    final_payload = final_doc.get("payload") or {}
    final_evidence = final_payload.get("evidence") or {}
    facts["final_evidence_stage"] = final_evidence.get("verification_stage")
    facts["final_evidence_run_id"] = final_evidence.get("run_id")
    final_bound = (
        final_evidence.get("verification_stage") == "post_cleanup"
        and final_evidence.get("run_id") == run_id
    )

    health_raw, health_sem = single("target_health")
    final_health = final_evidence.get("target_health") or {}
    facts["target_health_entailment_issues"] = entailment_issues(
        "target_health", health_raw, health_sem
    )
    facts["post_cleanup_target_healthy"] = (
        not facts["target_health_entailment_issues"]
        and health_sem.get("healthy") is True
        and health_sem.get("software_failure_detected") is False
        and health_raw.get("observation_quality") == "verified_healthy"
        and health_raw.get("software_failure_tokens_present") is False
        and final_bound
        and final_health.get("observed") is True
        and final_health.get("healthy") is True
        and final_health.get("software_failure_detected") is False
    )
    term_raw, term_sem = single("process_termination")
    final_term = final_evidence.get("termination") or {}
    facts["termination_entailment_issues"] = entailment_issues(
        "process_termination", term_raw, term_sem
    )
    facts["post_cleanup_termination"] = term_sem.get("classification")
    facts["post_cleanup_termination_orderly"] = (
        not facts["termination_entailment_issues"]
        and term_sem.get("classification") == "ORDERLY"
        and term_sem.get("orderly_shutdown_acknowledged") is True
        and term_sem.get("listen_port_open") is False
        and term_raw.get("fresh_final_observation") is True
        and final_bound
        and final_term.get("observed") is True
        and final_term.get("classification") == "ORDERLY"
        and final_term.get("orderly_shutdown_acknowledged") is True
        and final_term.get("listen_port_open") is False
    )
    fs_raw, fs_sem = single("filesystem")
    final_fs = final_evidence.get("filesystem") or {}
    facts["filesystem_entailment_issues"] = entailment_issues("filesystem", fs_raw, fs_sem)
    facts["post_cleanup_presence_status"] = fs_raw.get("presence_status")
    facts["post_cleanup_still_present"] = fs_sem.get("still_present")
    facts["filesystem_cleanup_confirmed"] = (
        not facts["filesystem_entailment_issues"]
        and fs_raw.get("presence_status") == "confirmed_absent"
        and fs_sem.get("still_present") == []
        and bool(fs_sem.get("owned_paths"))
        and final_bound
        and final_fs.get("observed") is True
        and final_fs.get("still_present") == []
        and final_fs.get("owned_paths") == fs_sem.get("owned_paths")
    )
    res_raw, res_sem = single("resources")
    baseline = res_raw.get("baseline_free_bytes")
    final = res_raw.get("final_free_bytes")
    reclaim_delta = res_raw.get("reclaim_delta_bytes")
    measured = all(_is_int(v) for v in (baseline, final, reclaim_delta))
    facts["reclaim_baseline_free_bytes"] = baseline if measured else None
    facts["reclaim_final_free_bytes"] = final if measured else None
    facts["reclaim_delta_bytes"] = reclaim_delta if measured else None
    facts["reclaim_measurement_consistent"] = (
        measured
        and not entailment_issues("resources", res_raw, res_sem)
        and reclaim_delta == baseline - final
        and res_sem.get("baseline_free_bytes") == baseline
        and res_sem.get("final_free_bytes") == final
    )

    final_issues = final_payload.get("issues")
    facts["final_lifecycle_issues"] = final_issues if isinstance(final_issues, list) else None
    facts["final_cleanup_disposition"] = final_payload.get("cleanup_disposition")
    final_resources = final_evidence.get("resources") or {}
    facts["final_tolerance_bytes"] = final_resources.get("tolerance_bytes")
    facts["final_resources_match_artefact"] = (
        measured
        and final_bound
        and final_resources.get("observed") is True
        and final_resources.get("baseline_free_bytes") == baseline
        and final_resources.get("final_free_bytes") == final
    )
    cleanup_doc = _load_json(run_dir / "evidence" / "08_cleanup.json") or {}
    verify = (cleanup_doc.get("payload") or {}).get("verify")
    facts["cleanup_verify_details"] = verify if isinstance(verify, list) else None
    return facts, problems


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _expected_reclaim_texts(facts: dict) -> dict[str, str] | None:
    """The exact texts the framework emits when reclamation alone failed."""
    baseline = facts.get("reclaim_baseline_free_bytes")
    final = facts.get("reclaim_final_free_bytes")
    tolerance = facts.get("reclaim_tolerance_bytes")
    if not all(_is_int(v) for v in (baseline, final, tolerance)):
        return None
    issue = f"{RECLAIM_TAINT_TEXT} (baseline={baseline}, final={final})"
    return {
        "issue": issue,
        "message": f"post-cleanup lifecycle verification failed: {issue}",
        "taint_reason": f"application lifecycle evidence failed: {issue}",
        "stage8_detail": (
            f"free_bytes variation unexplained: final={final} baseline={baseline} "
            f"delta={abs(baseline - final)} tolerance={tolerance}"
        ),
    }


def _stage_failures(result: dict) -> list[dict]:
    stages = result.get("stages")
    if not isinstance(stages, list) or len(stages) != 9:
        return [{"stage": None, "status": "stages missing or incomplete", "detail": ""}]
    return [s for s in stages if not isinstance(s, dict) or s.get("status") != "completed"]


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
    session_id = session.get("session_id")
    if not isinstance(session_id, str) or not session_id.strip():
        session_id = None
    objective_id = summary.get("objective_id")
    if not isinstance(objective_id, str) or not objective_id.strip():
        objective_id = None
    facts: dict = {}
    problems: list[str] = []
    if run_id and disposition_dir is not None:
        facts, problems = inspect_run_evidence(
            disposition_dir,
            run_id,
            machine_id=machine_id or None,
            session_id=session_id,
            objective_id=objective_id,
        )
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

    # Semantic evidence every accepted verdict requires: the workload's
    # assertions held, the target stayed healthy, the application terminated
    # in order, owned files were removed and reclamation was measured against
    # the sealed tolerance.
    from atestframework.lifecycle.application_lifecycle import (
        ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
    )

    tolerance = facts.get("reclaim_tolerance_bytes")
    delta = facts.get("reclaim_delta_bytes")
    c.check(
        "assertions_satisfied_before_cleanup",
        facts.get("assertions_passed") is True,
        f"stage 6 assertions passed={facts.get('assertions_passed')}",
    )
    c.check(
        "target_verified_healthy_after_cleanup",
        facts.get("post_cleanup_target_healthy") is True,
        f"post-cleanup target_health verified healthy={facts.get('post_cleanup_target_healthy')} "
        f"entailment_issues={facts.get('target_health_entailment_issues')}",
    )
    c.check(
        "orderly_termination_observed",
        facts.get("post_cleanup_termination_orderly") is True,
        f"post-cleanup termination={facts.get('post_cleanup_termination')} "
        f"entailment_issues={facts.get('termination_entailment_issues')}",
    )
    c.check(
        "filesystem_cleanup_confirmed",
        facts.get("filesystem_cleanup_confirmed") is True,
        f"presence={facts.get('post_cleanup_presence_status')} "
        f"still_present={facts.get('post_cleanup_still_present')} "
        f"entailment_issues={facts.get('filesystem_entailment_issues')}",
    )
    c.check(
        "reclamation_measured_against_sealed_tolerance",
        facts.get("reclaim_measurement_consistent") is True
        and facts.get("final_resources_match_artefact") is True
        and _is_int(tolerance)
        and 0 <= tolerance <= ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES
        and facts.get("final_tolerance_bytes") == tolerance,
        f"baseline={facts.get('reclaim_baseline_free_bytes')} "
        f"final={facts.get('reclaim_final_free_bytes')} delta={delta} "
        f"tolerance={tolerance} (sealed maximum {ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES}) "
        f"consistent={facts.get('reclaim_measurement_consistent')}",
    )
    measured_ok = c.all_satisfied(("reclamation_measured_against_sealed_tolerance",))
    stage_failures = _stage_failures(retained_result) if retained_result else [{}]
    result_messages = [str(m) for m in retained_result.get("messages") or []]
    final_issues = facts.get("final_lifecycle_issues")
    cleanup_verify = facts.get("cleanup_verify_details")

    pass_names = (
        "functional_pass_clean_transition",
        "reclamation_within_sealed_tolerance",
        "wrong_expected_followup_clean_fail",
    )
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
        measured_ok
        and abs(delta) <= tolerance
        and final_issues == []
        and cleanup_verify == []
        and facts.get("final_cleanup_disposition") == "CLEAN"
        and not stage_failures
        and not result_messages,
        f"reclaim_delta={delta} tolerance={tolerance} final_issues={final_issues} "
        f"stage8_verify={cleanup_verify} failed_stages={[s.get('stage') for s in stage_failures]}",
    )
    c.check(
        pass_names[2],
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
        "reclaim_taint_bound_to_this_run",
        "reclamation_failure_is_sole_failure",
        "post_taint_followup_refused_before_contact",
    )
    taint_reason = str(record_after.get("reason") or "")
    expected = _expected_reclaim_texts(facts) if measured_ok else None
    c.check(
        defect_names[0],
        retained_result.get("functional") == "FAIL"
        and retained_result.get("cleanup") == "CLEANUP_FAILED"
        and retained_result.get("tainted") is True
        and record_after.get("disposition") == "TAINTED"
        and bool(run_id)
        and record_after.get("taint_run_id") == run_id
        and expected is not None
        and taint_reason == expected["taint_reason"]
        and retained_result.get("taint_reason") == expected["taint_reason"]
        and abs(delta) > tolerance,
        f"disposition={record_after.get('disposition')} taint_run_id={record_after.get('taint_run_id')} "
        f"reclaim_delta={delta} tolerance={tolerance} reason={taint_reason!r} ({record_source})",
    )
    # The reclamation failure must be the only failure anywhere in the run:
    # any additional lifecycle issue, cleanup detail, failed stage or message
    # would be masked by a defect-detection verdict, so it rejects instead.
    sole_stage8 = (
        expected is not None
        and len(stage_failures) == 1
        and stage_failures[0].get("stage") == 8
        and stage_failures[0].get("status") == "failed"
        and stage_failures[0].get("detail") == expected["stage8_detail"]
    )
    c.check(
        defect_names[1],
        expected is not None
        and final_issues == [expected["issue"]]
        and cleanup_verify == [expected["stage8_detail"]]
        and facts.get("final_cleanup_disposition") == "CLEANUP_FAILED"
        and result_messages == [expected["message"]]
        and sole_stage8,
        f"final_issues={final_issues} stage8_verify={cleanup_verify} "
        f"failed_stages={[(s.get('stage'), s.get('detail')) for s in stage_failures]} "
        f"messages={result_messages}",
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
        "schema": "atestframework.independent_consumer_acceptance.v2",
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
