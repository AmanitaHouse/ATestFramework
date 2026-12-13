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
from typing import Any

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
QUALIFIED_DURABLE_ARTEFACTS = 11
EXPECTED_DURABLE_ARTEFACTS = HISTORICAL_DURABLE_ARTEFACTS  # retained alias
HISTORICAL_DOMAIN_COUNTS = {
    "filesystem": 3,
    "target_health": 2,
    "process_termination": 2,
    "resources": 2,
}
# Sort/Copy add fixture_write + destination_retrieve filesystem observations.
FILE_UTILITY_DOMAIN_COUNTS = {
    "filesystem": 5,
    "target_health": 2,
    "process_termination": 2,
    "resources": 2,
}
HISTORICAL_FILE_UTILITY_DURABLE_ARTEFACTS = 11
CURRENT_FILE_UTILITY_DURABLE_ARTEFACTS = 12
QUALIFIED_FILE_UTILITY_DURABLE_ARTEFACTS = 13
FILE_UTILITY_FS_EVENTS = frozenset({"fixture_write", "destination_retrieve"})
# Resident Echo adds one execute-stage capture artefact. Staging absence is
# recorded on the existing post-cleanup filesystem observation.
ECHO_DOMAIN_COUNTS = {
    "filesystem": 4,
    "target_health": 2,
    "process_termination": 2,
    "resources": 2,
}
HISTORICAL_ECHO_DURABLE_ARTEFACTS = 10
CURRENT_ECHO_DURABLE_ARTEFACTS = 11
QUALIFIED_ECHO_DURABLE_ARTEFACTS = 12
LIVE_BASELINE_DOMAIN = "baseline_observation"
LIVE_BASELINE_ADMISSION_FILENAME = "live_baseline_admission.json"
APPLICATION_READY_DOMAIN = "application_ready_baseline"
APPLICATION_READY_ADMISSION_FILENAME = "application_ready_baseline_admission.json"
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


def _validate_application_ready_baseline(
    *,
    run_id: str,
    run_dir: Path,
    baseline_payload: dict,
    store,
    records: list,
    identity: dict,
    reclaim_baseline_free_bytes: int | None,
) -> list[str]:
    """Verify the qualified hand-off and fresh app-ready reading end to end."""
    from atestframework.adapt.application_ready_baseline import (
        APPLICATION_READY_ADMISSION_SCHEMA,
        validate_application_ready_record,
        validate_qualified_environment_admission,
        validate_qualification_evidence,
    )
    from atestframework.lifecycle.durable_artefacts import decode_observation_payload
    from atestframework.qualification_profile import (
        PROFILE_OPERATING_SYSTEM,
        PROFILE_ROUTE_ID,
    )

    problems: list[str] = []
    sealed = _load_json(run_dir / "evidence" / APPLICATION_READY_ADMISSION_FILENAME)
    if sealed is None:
        return ["qualified evidence requires sealed application-ready baseline admission"]
    if sealed.get("schema") != APPLICATION_READY_ADMISSION_SCHEMA:
        problems.append("application-ready admission schema is not admitted")
    if sealed.get("application_run_id") != run_id:
        problems.append("application-ready admission application_run_id does not match")
    try:
        record = validate_application_ready_record(sealed.get("record"))
    except Exception as exc:  # noqa: BLE001
        return [f"application-ready baseline record refused: {exc}"]
    try:
        qualified_admission = validate_qualified_environment_admission(
            sealed.get("qualified_environment_admission"),
            profile_id=record["profile_id"],
        )
    except Exception as exc:  # noqa: BLE001
        return [f"qualified environment admission refused: {exc}"]
    for field in ("target_id", "session_id", "objective_id"):
        expected = identity.get(
            {"target_id": "machine_id"}.get(field, field)
        )
        if expected and record.get(field) != expected:
            problems.append(f"application-ready baseline {field} does not match")
    free_bytes = record["reading"]["total_free"]
    if baseline_payload.get("free_bytes") != free_bytes:
        problems.append(
            "application-ready reading does not match fresh application Stage 3"
        )
    if (
        reclaim_baseline_free_bytes is not None
        and reclaim_baseline_free_bytes != free_bytes
    ):
        problems.append(
            "application reclaim was not measured against the application-ready baseline"
        )
    application_records = [
        item for item in records if item.domain == APPLICATION_READY_DOMAIN
    ]
    if len(application_records) != 1:
        problems.append(
            f"qualified evidence requires exactly one {APPLICATION_READY_DOMAIN} "
            f"artefact, got {len(application_records)}"
        )
        return problems
    artefact = sealed.get("artefact") or {}
    retained = application_records[0]
    if (
        artefact.get("artefact_id") != retained.artefact_id
        or artefact.get("content_digest") != retained.content_digest
    ):
        problems.append("application-ready admission does not match retained artefact")
    issues = store.verify(
        artefact_id=retained.artefact_id,
        expected_digest=retained.content_digest,
        domain=APPLICATION_READY_DOMAIN,
    )
    if issues:
        problems.append(f"application-ready artefact verification failed: {issues}")
        return problems
    try:
        payload = decode_observation_payload(retained.content)
    except Exception as exc:  # noqa: BLE001
        problems.append(f"application-ready artefact undecodable: {exc}")
        return problems
    binding = payload.get("binding") or {}
    raw = payload.get("raw") or {}
    semantic = payload.get("semantic") or {}
    if binding.get("run_id") != run_id or binding.get("verification_stage") != "baseline":
        problems.append("application-ready artefact is not bound to application Stage 3")
    if raw.get("record") != record:
        problems.append("application-ready artefact record does not match sealed admission")
    qualification = raw.get("qualification_evidence")
    if raw.get("qualified_environment_admission") != qualified_admission:
        problems.append(
            "application-ready artefact qualified environment admission does not match"
        )
    if (
        raw.get("qualified_environment_admission_digest")
        != qualified_admission.get("content_digest")
    ):
        problems.append("qualified environment admission digest does not match artefact")
    try:
        checked = validate_qualification_evidence(
            qualification,
            profile_id=record["profile_id"],
            identities={
                name: qualification.get(name)
                for name in (
                    "run_id",
                    "objective_id",
                    "target_id",
                    "operating_system",
                    "route_id",
                    "boot_id",
                    "session_id",
                )
            },
        )
    except Exception as exc:  # noqa: BLE001
        problems.append(f"qualification evidence refused: {exc}")
        checked = {}
    if checked:
        for field in (
            "run_id",
            "objective_id",
            "target_id",
            "operating_system",
            "route_id",
            "boot_id",
            "session_id",
        ):
            if record.get(field) != checked.get(field):
                problems.append(
                    f"application-ready record {field} does not match qualification"
                )
        if checked != qualified_admission.get("qualification_evidence"):
            problems.append(
                "application-ready qualification evidence does not match "
                "qualified environment admission"
            )
        if record.get("cold_baseline") != qualified_admission.get("cold_baseline"):
            problems.append(
                "application-ready cold baseline does not match qualified admission"
            )
        if (
            checked.get("operating_system") != PROFILE_OPERATING_SYSTEM
            or checked.get("route_id") != PROFILE_ROUTE_ID
            or checked.get("boot_id") != checked.get("session_id")
        ):
            problems.append(
                "qualification operating-system, route or boot binding is not admitted"
            )
        if record.get("qualification_evidence_id") != checked.get("evidence_id"):
            problems.append("application-ready qualification evidence id does not match")
        if record.get("qualification_evidence_digest") != checked.get("content_digest"):
            problems.append("application-ready qualification evidence digest does not match")
        qualification_run_id = str(checked.get("run_id") or "")
        qualification_run = run_dir.parent / qualification_run_id
        qualification_result = _load_json(qualification_run / "result.json") or {}
        if not (
            qualification_result.get("run_id") == qualification_run_id
            and qualification_result.get("functional") == "PASS"
            and qualification_result.get("infrastructure") == "COMPLETED"
            and qualification_result.get("cleanup") == "CLEAN"
            and qualification_result.get("tainted") is False
            and qualification_result.get("evidence_completeness") == "COMPLETE"
            and not qualification_result.get("messages")
            and not _stage_failures(qualification_result)
        ):
            problems.append(
                "qualification evidence is not backed by a retained clean passing run"
            )
        matched_profile = False
        try:
            qualification_store = type(store).load(
                Path(store.root).parent / qualification_run_id
            )
            qualification_records = list(qualification_store._records.values())
            qualification_identity, qualification_identity_problems = (
                _independent_identity(
                    run_dir=qualification_run,
                    run_id=qualification_run_id,
                    machine_id=str(checked.get("target_id") or "") or None,
                    session_id=str(checked.get("session_id") or "") or None,
                    objective_id=str(checked.get("objective_id") or "") or None,
                )
            )
            problems.extend(qualification_identity_problems)
            qualification_live = _load_sealed_live_admission(qualification_run)
            if (
                qualified_admission.get("cold_baseline_provenance")
                != qualification_live
            ):
                problems.append(
                    "qualified cold baseline provenance does not match the retained "
                    "qualification Stage 3 admission"
                )
            problems.extend(
                _validate_current_live_baseline(
                    run_id=qualification_run_id,
                    baseline_payload=_baseline_evidence_payload(qualification_run),
                    store=qualification_store,
                    records=qualification_records,
                    identity=qualification_identity,
                    sealed_admission=qualification_live,
                    reclaim_baseline_free_bytes=(
                        qualified_admission["cold_baseline"]["total_free"]
                    ),
                )
            )
            cold_records = [
                item
                for item in qualification_records
                if item.domain == LIVE_BASELINE_DOMAIN
            ]
            if len(cold_records) == 1:
                cold_payload = decode_observation_payload(cold_records[0].content)
                sysinfo = (cold_payload.get("raw") or {}).get("sysinfo") or {}
                try:
                    observed_cold = {
                        "total_free": int(str(sysinfo["total_free"]).strip()),
                        "chip_free": int(str(sysinfo["chip_free"]).strip()),
                        "fast_free": int(str(sysinfo["fast_free"]).strip()),
                    }
                except (KeyError, TypeError, ValueError):
                    observed_cold = {}
                if (
                    observed_cold.get("total_free")
                    != observed_cold.get("chip_free", 0)
                    + observed_cold.get("fast_free", 0)
                    or observed_cold != qualified_admission.get("cold_baseline")
                ):
                    problems.append(
                        "qualified cold baseline memory does not match retained "
                        "qualification Stage 3 sysinfo"
                    )
            for qualification_record in qualification_records:
                if qualification_record.domain != "reclamation_diagnostic":
                    continue
                decoded = decode_observation_payload(qualification_record.content)
                binding = decoded.get("binding") or {}
                profile = (
                    ((decoded.get("raw") or {}).get("qualification") or {}).get(
                        "profile_assessment"
                    )
                    or {}
                )
                if (
                    binding.get("run_id") == qualification_run_id
                    and binding.get("target_id") == checked.get("target_id")
                    and binding.get("session_id") == checked.get("session_id")
                    and binding.get("objective_id") == checked.get("objective_id")
                    and binding.get("verification_stage") == "cleanup"
                    and profile.get("profile_id") == record.get("profile_id")
                    and profile.get("verdict") == "ACCEPT"
                    and profile.get("initialisation") == checked.get("initialisation")
                    and profile.get("qualification") == checked.get("qualification")
                    and profile.get("framework_resources")
                    == checked.get("framework_resources")
                ):
                    matched_profile = True
                    break
        except Exception as exc:  # noqa: BLE001
            problems.append(f"retained qualification artefacts refused: {exc}")
        if not matched_profile:
            problems.append(
                "qualification evidence does not match a retained accepted profile assessment"
            )
    if semantic.get("fresh_live_reading") is not True:
        problems.append("application-ready artefact is not a fresh live reading")
    nested_live = sealed.get("live_baseline_admission")
    current_live = _load_sealed_live_admission(run_dir)
    if not isinstance(nested_live, dict) or nested_live != current_live:
        problems.append(
            "application-ready admission is not bound to sealed current-run Stage 3 provenance"
        )
    return problems


def _admitted_file_utility_identity(
    result: dict | None,
    *,
    recorded_command: str | None,
) -> tuple[bool, str | None, list[str]]:
    """Identify Sort/Copy from trusted admitted test_id, not artefact counts."""
    from atestframework.amiga_dos_oracle import (
        FILE_UTILITY_COMMAND_BY_TEST_ID,
        FILE_UTILITY_TEST_IDS,
    )

    problems: list[str] = []
    if not isinstance(result, dict):
        return False, None, problems
    test_id = result.get("test_id")
    if test_id not in FILE_UTILITY_TEST_IDS:
        return False, None, problems
    expected_command = FILE_UTILITY_COMMAND_BY_TEST_ID.get(str(test_id))
    if expected_command is None:
        problems.append(f"admitted file-utility test_id {test_id!r} has no sealed command")
        return False, None, problems
    if recorded_command not in (None, expected_command):
        problems.append(
            f"recorded command {recorded_command!r} disagrees with admitted "
            f"test_id {test_id!r} sealed command {expected_command!r}"
        )
        return False, None, problems
    return True, expected_command, problems


def _verify_echo_capture(
    pending: dict,
    *,
    records: list,
    store,
    run_id: str,
    machine_id: str | None,
    session_id: str | None,
    objective_id: str | None,
    persisted_output: str | None = None,
    persisted_rc: int | None = None,
) -> tuple[bool, str]:
    """Evaluate the Echo oracle from digest-verified captured bytes.

    The normalised captured stdout and captured return code must also agree
    with the persisted execution result. A self-consistent capture that
    disagrees with that result is refused.
    """
    import hashlib

    from atestframework.amiga_dos_oracle import (
        evaluate_oracle_capture,
        normalise_amiga_dos_stdout,
    )
    from atestframework.lifecycle.durable_artefacts import decode_observation_payload

    if store is None:
        return False, "durable artefact store unavailable for echo capture verification"
    capture = pending.get("capture")
    command = str(pending.get("command") or "")
    if not isinstance(capture, dict):
        return False, "echo capture evidence missing"
    if capture.get("captured_bytes_present") is not True:
        return False, "echo capture bytes not supplied by transport"
    art_id = capture.get("artefact_id")
    record_digest = capture.get("content_digest_record")
    if capture.get("command") != command:
        return False, "echo capture command disagrees with admitted execute command"
    if capture.get("run_id") != run_id:
        return (
            False,
            f"echo capture run_id {capture.get('run_id')!r} != retained run {run_id!r}",
        )
    if session_id is not None and capture.get("session_id") != session_id:
        return False, "echo capture session_id disagrees with the managed session"
    if machine_id is not None and capture.get("target_id") != machine_id:
        return False, "echo capture target_id disagrees with the registered machine"
    if objective_id is not None and capture.get("objective_id") != objective_id:
        return False, "echo capture objective_id disagrees with the admitted objective"
    if capture.get("verification_stage") != "execute":
        return False, "echo capture verification_stage must be execute"
    if not isinstance(record_digest, str) or not record_digest:
        return False, "echo capture content_digest_record missing"
    matched = [
        rec
        for rec in records
        if rec.domain == "filesystem" and rec.artefact_id == art_id
    ]
    if not art_id or len(matched) != 1:
        return False, "echo capture artefact reference missing or not unique"
    rec = matched[0]
    if rec.content_digest != record_digest:
        return (
            False,
            "echo capture content_digest_record disagrees with retained artefact digest",
        )
    issues = store.verify(
        artefact_id=str(art_id),
        expected_digest=record_digest,
        domain="filesystem",
    )
    if issues:
        return False, f"echo capture artefact digest verification failed: {issues}"
    try:
        payload = decode_observation_payload(rec.content)
    except Exception as exc:  # noqa: BLE001
        return False, f"echo capture artefact undecodable: {exc}"
    raw = payload.get("raw") or {}
    bind = payload.get("binding") or {}
    if raw.get("event") != "echo_capture":
        return False, "echo capture artefact event is not echo_capture"
    if raw.get("captured_bytes_present") is not True:
        return False, "echo capture bytes not supplied by transport"
    if raw.get("command") != command:
        return False, "echo capture artefact command disagrees with admitted command"
    if bind.get("run_id") != run_id:
        return False, "echo capture binding run_id is foreign"
    if session_id is not None and bind.get("session_id") != session_id:
        return False, "echo capture binding session_id disagrees"
    if machine_id is not None and bind.get("target_id") != machine_id:
        return False, "echo capture binding target_id disagrees"
    if objective_id is not None and bind.get("objective_id") != objective_id:
        return False, "echo capture binding objective_id disagrees"
    if bind.get("verification_stage") != "execute":
        return False, "echo capture artefact verification_stage must be execute"
    stdout_hex = raw.get("stdout_data_hex")
    rc_hex = raw.get("rc_data_hex")
    if not isinstance(stdout_hex, str) or not stdout_hex:
        return False, "echo capture artefact lacks lossless stdout_data_hex bytes"
    if not isinstance(rc_hex, str) or not rc_hex:
        return False, "echo capture artefact lacks lossless rc_data_hex bytes"
    try:
        stdout_bytes = bytes.fromhex(stdout_hex)
        rc_bytes = bytes.fromhex(rc_hex)
    except ValueError:
        return False, "echo capture data_hex is malformed"
    if raw.get("stdout_content_digest") != hashlib.sha256(stdout_bytes).hexdigest():
        return False, "echo capture stdout digest disagrees with retained stdout bytes"
    if raw.get("rc_content_digest") != hashlib.sha256(rc_bytes).hexdigest():
        return False, "echo capture rc digest disagrees with retained rc bytes"
    if capture.get("stdout_content_digest") != raw.get("stdout_content_digest"):
        return False, "execute summary stdout digest disagrees with retained echo bytes"
    if capture.get("rc_content_digest") != raw.get("rc_content_digest"):
        return False, "execute summary rc digest disagrees with retained echo bytes"
    from atestframework.adapt.amigent.echo_shell_route_admission import (
        build_resident_echo_numeric_script,
    )
    from atestframework.amiga_dos_oracle import parse_resident_echo_return_code

    captured_stdout = normalise_amiga_dos_stdout(stdout_bytes)
    if pending.get("numeric_capture_required") is True:
        expected_script = build_resident_echo_numeric_script().encode("iso-8859-1").hex()
        if raw.get("capture_mechanism") != "resident_echo_dollar_rc":
            return False, "capture mechanism missing or altered"
        if raw.get("script_staged_hex") != expected_script:
            return False, "staged script bytes do not match the admitted numeric capture"
        if raw.get("script_read_back_hex") != expected_script or raw.get(
            "script_read_back_matches"
        ) is not True:
            return False, "script read-back missing or mismatched"
        if capture.get("capture_mechanism") != "resident_echo_dollar_rc":
            return False, "capture mechanism missing or altered"
        if capture.get("script_read_back_matches") is not True:
            return False, "script read-back missing or mismatched"
        rc, parse_reason = parse_resident_echo_return_code(rc_bytes)
        if rc is None:
            return False, parse_reason
    else:
        try:
            rc_text = rc_bytes.decode("iso-8859-1")
            rc = int(rc_text.strip())
        except (UnicodeError, ValueError):
            return False, "echo capture return-code bytes are not a recorded integer"
    if captured_stdout != persisted_output:
        return False, (
            "captured stdout disagrees with the persisted execution result"
        )
    if not isinstance(persisted_rc, int) or isinstance(persisted_rc, bool) or rc != persisted_rc:
        return False, (
            "captured return code disagrees with the persisted execution result"
        )
    ok, detail = evaluate_oracle_capture(stdout_bytes, rc)
    if not ok:
        return False, detail
    return True, detail


def _admitted_echo_identity(
    result: dict | None,
    *,
    recorded_command: str | None,
    objective_id: str | None,
) -> tuple[bool, str | None, list[str]]:
    """Identify resident Echo from the admitted test id, never from stdout."""
    from atestframework.amiga_dos_oracle import (
        ECHO_COMMAND_BY_TEST_ID,
        ECHO_LIFECYCLE_TEST_IDS,
        ECHO_OBJECTIVE_BY_TEST_ID,
    )

    problems: list[str] = []
    if not isinstance(result, dict):
        return False, None, problems
    test_id = result.get("test_id")
    if test_id not in ECHO_LIFECYCLE_TEST_IDS:
        return False, None, problems
    expected_command = ECHO_COMMAND_BY_TEST_ID.get(str(test_id))
    expected_objective = ECHO_OBJECTIVE_BY_TEST_ID.get(str(test_id))
    if expected_command is None or expected_objective is None:
        problems.append(f"admitted Echo test_id {test_id!r} has no sealed binding")
        return False, None, problems
    if recorded_command != expected_command:
        problems.append(
            f"recorded command {recorded_command!r} disagrees with admitted "
            f"test_id {test_id!r} sealed command {expected_command!r}"
        )
        return False, None, problems
    if objective_id is not None and objective_id != expected_objective:
        problems.append(
            f"echo workload is not bound to objective {expected_objective!r} "
            f"(got {objective_id!r})"
        )
        return False, None, problems
    return True, expected_command, problems


def _validate_file_utility_filesystem_roles(
    records: list,
    *,
    run_id: str,
    expected_command: str,
    machine_id: str | None = None,
    session_id: str | None = None,
    objective_id: str | None = None,
) -> list[str]:
    """Validate fixture_write and destination_retrieve uniqueness and binding."""
    import hashlib

    from atestframework.amiga_dos_oracle import (
        FILE_UTILITY_DESTINATION_BY_COMMAND,
        FILE_UTILITY_FIXTURE_BYTES_BY_COMMAND,
        FILE_UTILITY_SOURCE_BY_COMMAND,
    )
    from atestframework.lifecycle.durable_artefacts import decode_observation_payload

    problems: list[str] = []
    source = FILE_UTILITY_SOURCE_BY_COMMAND[expected_command]
    dest = FILE_UTILITY_DESTINATION_BY_COMMAND[expected_command]
    sealed_fixture = FILE_UTILITY_FIXTURE_BYTES_BY_COMMAND[expected_command]
    fixtures: list[tuple[Any, dict]] = []
    destinations: list[tuple[Any, dict]] = []
    for rec in records:
        if rec.domain != "filesystem":
            continue
        try:
            payload = decode_observation_payload(rec.content)
        except Exception as exc:  # noqa: BLE001
            problems.append(
                f"filesystem artefact {rec.artefact_id} undecodable for role check: {exc}"
            )
            continue
        raw = payload.get("raw") or {}
        event = raw.get("event")
        if event == "fixture_write":
            fixtures.append((rec, payload))
        elif event == "destination_retrieve":
            destinations.append((rec, payload))
    if len(fixtures) != 1:
        problems.append(
            f"file-utility evidence expects exactly one fixture_write artefact, "
            f"got {len(fixtures)}"
        )
    if len(destinations) != 1:
        problems.append(
            f"file-utility evidence expects exactly one destination_retrieve artefact, "
            f"got {len(destinations)}"
        )
    if len(fixtures) == 1:
        rec, payload = fixtures[0]
        raw = payload.get("raw") or {}
        bind = payload.get("binding") or {}
        if raw.get("path") != source:
            problems.append(
                f"fixture_write path {raw.get('path')!r} != sealed source {source!r}"
            )
        if bind.get("run_id") != run_id:
            problems.append(
                f"fixture_write binding run_id {bind.get('run_id')!r} != {run_id!r}"
            )
        if session_id is not None and bind.get("session_id") != session_id:
            problems.append("fixture_write binding session_id disagrees with run session")
        if machine_id is not None and bind.get("target_id") != machine_id:
            problems.append(
                "fixture_write binding target_id disagrees with retained machine"
            )
        if objective_id is not None and bind.get("objective_id") != objective_id:
            problems.append(
                "fixture_write binding objective_id disagrees with retained objective"
            )
        data_hex = raw.get("data_hex")
        if not isinstance(data_hex, str) or not data_hex:
            problems.append("fixture_write lacks lossless data_hex bytes")
        else:
            try:
                fixture_bytes = bytes.fromhex(data_hex)
            except ValueError:
                problems.append("fixture_write data_hex is malformed")
                fixture_bytes = None
            if fixture_bytes is not None:
                if fixture_bytes != sealed_fixture:
                    problems.append(
                        "fixture_write bytes disagree with sealed workload fixture"
                    )
                body_digest = hashlib.sha256(fixture_bytes).hexdigest()
                if raw.get("content_digest") != body_digest:
                    problems.append(
                        "fixture_write content_digest disagrees with retained data_hex"
                    )
                if raw.get("bytes") != len(fixture_bytes):
                    problems.append(
                        "fixture_write byte count disagrees with retained data_hex"
                    )
    if len(destinations) == 1:
        rec, payload = destinations[0]
        raw = payload.get("raw") or {}
        bind = payload.get("binding") or {}
        if raw.get("path") != dest:
            problems.append(
                f"destination_retrieve path {raw.get('path')!r} != sealed {dest!r}"
            )
        if raw.get("command") != expected_command:
            problems.append(
                f"destination_retrieve command {raw.get('command')!r} disagrees "
                f"with sealed {expected_command!r}"
            )
        if bind.get("run_id") != run_id:
            problems.append(
                f"destination_retrieve binding run_id {bind.get('run_id')!r} "
                f"!= {run_id!r}"
            )
        if session_id is not None and bind.get("session_id") != session_id:
            problems.append(
                "destination_retrieve binding session_id disagrees with run session"
            )
        if machine_id is not None and bind.get("target_id") != machine_id:
            problems.append(
                "destination_retrieve binding target_id disagrees with retained machine"
            )
        if objective_id is not None and bind.get("objective_id") != objective_id:
            problems.append(
                "destination_retrieve binding objective_id disagrees with retained "
                "objective"
            )
        if bind.get("verification_stage") != "execute":
            problems.append(
                "destination_retrieve verification_stage must be execute"
            )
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
    file_utility: bool = False,
    file_utility_command: str | None = None,
    echo: bool = False,
) -> tuple[str | None, list[str]]:
    """Return (contract_name, problems) for historical or current durable evidence.

    The applicable contract is established from trustworthy retained provenance:
    the sealed live-baseline admission, the durable ``baseline_observation``
    artefact and Stage 3 live markers. Any one of those signals selects the
    current contract; current-format evidence cannot be downgraded to historical
    merely by removing the artefact and its Stage 3 markers while a sealed
    admission remains.

    Sort/Copy workloads identified from admitted test_id use the file-utility
    exact counts (13/5 under qualified scope) rather than the Avail 11/3 set.
    """
    if echo:
        domain_counts = ECHO_DOMAIN_COUNTS
    elif file_utility:
        domain_counts = FILE_UTILITY_DOMAIN_COUNTS
    else:
        domain_counts = HISTORICAL_DOMAIN_COUNTS
    counts = _domain_counts(records)
    unexpected = sorted(
        set(counts)
        - set(domain_counts)
        - {LIVE_BASELINE_DOMAIN, APPLICATION_READY_DOMAIN}
    )
    problems: list[str] = []
    if unexpected:
        problems.append(f"unexpected durable artefact domains: {unexpected}")
    baseline_payload = _baseline_evidence_payload(run_dir)
    live_markers = _extract_live_markers(baseline_payload)
    baseline_count = counts.get(LIVE_BASELINE_DOMAIN, 0)
    sealed = _load_sealed_live_admission(run_dir)
    app_ready_sealed = _load_json(
        run_dir / "evidence" / APPLICATION_READY_ADMISSION_FILENAME
    )
    app_ready_count = counts.get(APPLICATION_READY_DOMAIN, 0)
    identity, identity_problems = _independent_identity(
        run_dir=run_dir,
        run_id=run_id,
        machine_id=machine_id,
        session_id=session_id,
        objective_id=objective_id,
    )
    problems.extend(identity_problems)
    if file_utility and file_utility_command:
        problems.extend(
            _validate_file_utility_filesystem_roles(
                records,
                run_id=run_id,
                expected_command=file_utility_command,
                machine_id=machine_id,
                session_id=session_id,
                objective_id=objective_id,
            )
        )

    current_signals = (
        sealed is not None
        or baseline_count > 0
        or live_markers is not None
        or baseline_payload.get("fictional") is False
    )
    qualified_signals = app_ready_sealed is not None or app_ready_count > 0
    if echo:
        suffix = "_echo"
    elif file_utility:
        suffix = "_file_utility"
    else:
        suffix = ""
    if not current_signals and not qualified_signals:
        if echo:
            expected_total = HISTORICAL_ECHO_DURABLE_ARTEFACTS
        elif file_utility:
            expected_total = HISTORICAL_FILE_UTILITY_DURABLE_ARTEFACTS
        else:
            expected_total = HISTORICAL_DURABLE_ARTEFACTS
        label = f"historical{suffix}"
        if len(records) != expected_total:
            problems.append(
                f"{label} evidence expects {expected_total} verified "
                f"durable artefacts, got {len(records)}"
            )
        for domain, expected in domain_counts.items():
            if counts.get(domain, 0) != expected:
                problems.append(
                    f"{label} evidence expects {expected} {domain} artefacts, "
                    f"got {counts.get(domain, 0)}"
                )
        return (label, problems)

    if baseline_count > 1:
        problems.append(
            f"duplicate {LIVE_BASELINE_DOMAIN} artefacts refused ({baseline_count} found)"
        )
        return ("invalid", problems)

    if qualified_signals:
        if echo:
            expected_count = QUALIFIED_ECHO_DURABLE_ARTEFACTS
        elif file_utility:
            expected_count = QUALIFIED_FILE_UTILITY_DURABLE_ARTEFACTS
        else:
            expected_count = QUALIFIED_DURABLE_ARTEFACTS
        label = f"qualified{suffix}"
    else:
        if echo:
            expected_count = CURRENT_ECHO_DURABLE_ARTEFACTS
        elif file_utility:
            expected_count = CURRENT_FILE_UTILITY_DURABLE_ARTEFACTS
        else:
            expected_count = CURRENT_DURABLE_ARTEFACTS
        label = f"current{suffix}"
    if len(records) != expected_count:
        problems.append(
            f"{label} evidence expects "
            f"{expected_count} verified durable artefacts, got {len(records)}"
        )
    for domain, expected in domain_counts.items():
        if counts.get(domain, 0) != expected:
            problems.append(
                f"{label} evidence expects {expected} {domain} artefacts, "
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
    if qualified_signals:
        problems.extend(
            _validate_application_ready_baseline(
                run_id=run_id,
                run_dir=run_dir,
                baseline_payload=baseline_payload,
                store=store,
                records=records,
                identity=identity,
                reclaim_baseline_free_bytes=reclaim_baseline_free_bytes,
            )
        )
        return (label, problems)
    return (label, problems)


def inspect_run_evidence(
    disposition_dir: Path,
    run_id: str,
    *,
    machine_id: str | None = None,
    session_id: str | None = None,
    objective_id: str | None = None,
) -> tuple[dict, list[str]]:
    """Read-only inspection of one retained run's durable evidence."""
    from atestframework.amiga_dos_oracle import (
        AVAIL_COMMAND_ABSOLUTE,
        FILE_UTILITY_COMMANDS,
        FILE_UTILITY_DESTINATION_BY_COMMAND,
        FILE_UTILITY_EXPECTED_BYTES_BY_COMMAND,
        evaluate_avail_oracle,
        evaluate_file_utility_destination,
    )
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
    command = exec_payload.get("command")
    if not isinstance(command, str) or not command:
        # Historical Avail evidence omitted explicit command; treat as C:Avail.
        command = AVAIL_COMMAND_ABSOLUTE
    facts["recorded_command"] = command
    if facts["recorded_command_rc"] is None:
        problems.append("actual command return code not recorded in 05_execute evidence")
    resources = (exec_payload.get("application_lifecycle") or {}).get("resources") or {}
    tolerance = resources.get("tolerance_bytes")
    facts["reclaim_tolerance_bytes"] = tolerance if _is_int(tolerance) else None

    assertions = _load_json(run_dir / "evidence" / "06_assertions.json") or {}
    facts["assertions_passed"] = (assertions.get("payload") or {}).get("passed") is True

    destination = exec_payload.get("destination_file")
    facts["destination_file"] = destination if isinstance(destination, dict) else None

    oracle_ok = False
    oracle_detail = "not evaluated"
    workload_oracle = "avail"
    file_utility_cmd: str | None = None
    echo_cmd: str | None = None
    from atestframework.amiga_dos_oracle import ECHO_LIFECYCLE_TEST_IDS

    test_id = result.get("test_id") if isinstance(result, dict) else None
    is_echo = test_id in ECHO_LIFECYCLE_TEST_IDS
    if is_echo:
        admitted_echo_ok, admitted_echo, echo_problems = _admitted_echo_identity(
            result, recorded_command=command, objective_id=objective_id
        )
        problems.extend(echo_problems)
        workload_oracle = "echo"
        facts["avail_oracle_ok"] = False
        facts["avail_oracle_detail"] = "not applicable for resident Echo workload"
        facts["file_utility_oracle_ok"] = False
        facts["file_utility_oracle_detail"] = "not applicable for resident Echo workload"
        if admitted_echo_ok and admitted_echo is not None:
            echo_cmd = admitted_echo
            capture = exec_payload.get("echo_capture")
            from atestframework.amiga_dos_oracle import DISPOSABLE_ECHO_ROUTE_COMMAND

            facts["_pending_echo_oracle"] = {
                "command": echo_cmd,
                "capture": capture if isinstance(capture, dict) else None,
                "numeric_capture_required": echo_cmd == DISPOSABLE_ECHO_ROUTE_COMMAND,
            }
            oracle_detail = "pending durable artefact verification"
        else:
            oracle_ok = False
            oracle_detail = "resident Echo identity could not be established"
            problems.append(oracle_detail)
    is_file_utility, admitted_cmd, fu_id_problems = _admitted_file_utility_identity(
        result, recorded_command=command if command in FILE_UTILITY_COMMANDS else None
    )
    if not is_echo:
        problems.extend(fu_id_problems)
    if is_echo:
        pass
    elif is_file_utility or command in FILE_UTILITY_COMMANDS:
        # Prefer admitted test_id identity; fall back only when historical evidence
        # lacks test_id but carries a sealed file-utility command.
        workload_oracle = "file_utility"
        file_utility_cmd = admitted_cmd or (
            command if command in FILE_UTILITY_COMMANDS else None
        )
        if file_utility_cmd is None:
            oracle_ok = False
            oracle_detail = "file utility command could not be established from admitted identity"
            problems.append(oracle_detail)
        else:
            command = file_utility_cmd
            facts["recorded_command"] = command
            dest = facts["destination_file"] if isinstance(facts["destination_file"], dict) else None
            expected = FILE_UTILITY_EXPECTED_BYTES_BY_COMMAND.get(command)
            # Destination bytes are resolved later once the artefact store is loaded.
            facts["_pending_file_utility_oracle"] = {
                "command": command,
                "destination_summary": dest,
                "expected": expected,
            }
            facts["avail_oracle_ok"] = False
            facts["avail_oracle_detail"] = "not applicable for file utility workload"
            facts["file_utility_oracle_ok"] = False
            facts["file_utility_oracle_detail"] = "pending durable artefact verification"
            oracle_detail = "pending durable artefact verification"
    elif facts["recorded_command_rc"] is not None and facts["recorded_command_output"] is not None:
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
        facts["file_utility_oracle_ok"] = False
        facts["file_utility_oracle_detail"] = "not applicable for Avail workload"
    else:
        facts["avail_oracle_ok"] = False
        facts["avail_oracle_detail"] = oracle_detail
        facts["file_utility_oracle_ok"] = False
        facts["file_utility_oracle_detail"] = "not evaluated"
    facts["workload_oracle"] = workload_oracle
    facts["workload_oracle_ok"] = oracle_ok
    facts["workload_oracle_detail"] = oracle_detail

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

    pending_fu = facts.pop("_pending_file_utility_oracle", None)
    if isinstance(pending_fu, dict) and store is not None:
        import hashlib

        fu_cmd = str(pending_fu.get("command") or "")
        dest_summary = pending_fu.get("destination_summary")
        expected_bytes = pending_fu.get("expected")
        if not isinstance(dest_summary, dict):
            oracle_ok = False
            oracle_detail = "destination_file evidence missing"
            problems.append(oracle_detail)
        else:
            art_id = dest_summary.get("artefact_id")
            summary_digest = dest_summary.get("content_digest")
            record_digest = dest_summary.get("content_digest_record")
            path = dest_summary.get("path")
            if dest_summary.get("command") != fu_cmd:
                problems.append(
                    "destination_file command disagrees with admitted execute command"
                )
            if path != FILE_UTILITY_DESTINATION_BY_COMMAND.get(fu_cmd):
                problems.append(f"destination path mismatch: {path!r}")
            if dest_summary.get("run_id") != run_id:
                problems.append(
                    f"destination_file run_id {dest_summary.get('run_id')!r} "
                    f"!= retained run {run_id!r}"
                )
            if session_id is not None and dest_summary.get("session_id") != session_id:
                problems.append("destination_file session_id disagrees with run session")
            if (
                objective_id is not None
                and dest_summary.get("objective_id") != objective_id
            ):
                problems.append(
                    "destination_file objective_id disagrees with retained objective"
                )
            if machine_id is not None and dest_summary.get("target_id") != machine_id:
                problems.append(
                    "destination_file target_id disagrees with retained machine"
                )
            if dest_summary.get("verification_stage") != "execute":
                problems.append(
                    "destination_file verification_stage must be execute"
                )
            if not isinstance(record_digest, str) or not record_digest:
                oracle_ok = False
                oracle_detail = "destination_file content_digest_record missing"
                problems.append(oracle_detail)
            matched = [
                rec
                for rec in records
                if rec.domain == "filesystem" and rec.artefact_id == art_id
            ]
            if not art_id or len(matched) != 1:
                oracle_ok = False
                oracle_detail = "destination artefact reference missing or not unique"
                problems.append(oracle_detail)
            elif isinstance(record_digest, str) and record_digest:
                rec = matched[0]
                if rec.content_digest != record_digest:
                    oracle_ok = False
                    oracle_detail = (
                        "destination_file content_digest_record disagrees with "
                        "retained artefact digest"
                    )
                    problems.append(oracle_detail)
                issues = store.verify(
                    artefact_id=str(art_id),
                    expected_digest=record_digest,
                    domain="filesystem",
                )
                if issues:
                    oracle_ok = False
                    oracle_detail = (
                        f"destination artefact digest verification failed: {issues}"
                    )
                    problems.append(oracle_detail)
                else:
                    try:
                        payload = decode_observation_payload(rec.content)
                    except Exception as exc:  # noqa: BLE001
                        oracle_ok = False
                        oracle_detail = f"destination artefact undecodable: {exc}"
                        problems.append(oracle_detail)
                        payload = None
                    if payload is not None:
                        raw = payload.get("raw") or {}
                        bind = payload.get("binding") or {}
                        if raw.get("event") != "destination_retrieve":
                            problems.append(
                                "destination artefact event is not destination_retrieve"
                            )
                        if raw.get("command") != fu_cmd:
                            problems.append(
                                "destination artefact command disagrees with admitted command"
                            )
                        if raw.get("path") != path:
                            problems.append(
                                "destination artefact path disagrees with execute summary"
                            )
                        if bind.get("run_id") != run_id:
                            problems.append(
                                "destination artefact binding run_id is foreign"
                            )
                        if session_id is not None and bind.get("session_id") != session_id:
                            problems.append(
                                "destination artefact binding session_id disagrees"
                            )
                        if machine_id is not None and bind.get("target_id") != machine_id:
                            problems.append(
                                "destination artefact binding target_id disagrees"
                            )
                        if (
                            objective_id is not None
                            and bind.get("objective_id") != objective_id
                        ):
                            problems.append(
                                "destination artefact binding objective_id disagrees"
                            )
                        if bind.get("verification_stage") != "execute":
                            problems.append(
                                "destination artefact verification_stage must be execute"
                            )
                        data_hex = raw.get("data_hex")
                        actual_bytes = None
                        if not isinstance(data_hex, str) or not data_hex:
                            problems.append(
                                "destination artefact lacks lossless data_hex bytes"
                            )
                        else:
                            try:
                                actual_bytes = bytes.fromhex(data_hex)
                            except ValueError:
                                problems.append(
                                    "destination artefact data_hex is malformed"
                                )
                                actual_bytes = None
                        if actual_bytes is not None:
                            body_digest = hashlib.sha256(actual_bytes).hexdigest()
                            if raw.get("content_digest") != body_digest:
                                problems.append(
                                    "destination artefact content_digest disagrees "
                                    "with retained data_hex bytes"
                                )
                            if summary_digest != body_digest:
                                problems.append(
                                    "execute summary content_digest disagrees with "
                                    "retained destination bytes"
                                )
                            if raw.get("bytes") != len(actual_bytes):
                                problems.append(
                                    "destination artefact byte count disagrees with "
                                    "retained data_hex"
                                )
                            oracle_ok, oracle_detail = evaluate_file_utility_destination(
                                fu_cmd,
                                path=path if isinstance(path, str) else None,
                                actual=actual_bytes,
                                expected=expected_bytes
                                if isinstance(expected_bytes, (bytes, bytearray))
                                else None,
                                content_digest=body_digest,
                            )
                            if not oracle_ok:
                                problems.append(oracle_detail)
        facts["file_utility_oracle_ok"] = oracle_ok
        facts["file_utility_oracle_detail"] = oracle_detail
        facts["workload_oracle_ok"] = oracle_ok
        facts["workload_oracle_detail"] = oracle_detail
    elif isinstance(pending_fu, dict):
        oracle_ok = False
        oracle_detail = "durable artefact store unavailable for destination verification"
        problems.append(oracle_detail)
        facts["file_utility_oracle_ok"] = False
        facts["file_utility_oracle_detail"] = oracle_detail
        facts["workload_oracle_ok"] = False
        facts["workload_oracle_detail"] = oracle_detail

    pending_echo = facts.pop("_pending_echo_oracle", None)
    if isinstance(pending_echo, dict):
        echo_ok, echo_detail = _verify_echo_capture(
            pending_echo,
            records=records,
            store=store,
            run_id=run_id,
            machine_id=machine_id,
            session_id=session_id,
            objective_id=objective_id,
            persisted_output=facts.get("recorded_command_output"),
            persisted_rc=facts.get("recorded_command_rc"),
        )
        if not echo_ok:
            problems.append(echo_detail)
        oracle_ok = echo_ok
        oracle_detail = echo_detail
        facts["workload_oracle_ok"] = echo_ok
        facts["workload_oracle_detail"] = echo_detail
        facts["echo_oracle_ok"] = echo_ok
        facts["echo_oracle_detail"] = echo_detail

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
            file_utility=bool(file_utility_cmd) or is_file_utility,
            file_utility_command=file_utility_cmd,
            echo=bool(echo_cmd),
        )
        facts["durable_artefact_contract"] = contract
        problems.extend(contract_problems)
        if contract in {"qualified", "qualified_file_utility", "qualified_echo"}:
            sealed_ready = _load_json(
                run_dir / "evidence" / APPLICATION_READY_ADMISSION_FILENAME
            ) or {}
            qualified_admission = sealed_ready.get("qualified_environment_admission")
            if isinstance(qualified_admission, dict):
                facts["qualified_cold_baseline"] = qualified_admission.get(
                    "cold_baseline"
                )
                facts["qualification_run_id"] = (
                    (qualified_admission.get("qualification_evidence") or {}).get(
                        "run_id"
                    )
                )
                qualification_run_id = str(facts["qualification_run_id"] or "")
                try:
                    qualification_store = DurableRetainedArtefactStore.load(
                        disposition_dir / "artefacts" / qualification_run_id
                    )
                    cold_comparisons = []
                    for item in qualification_store._records.values():
                        if item.domain != "reclamation_diagnostic":
                            continue
                        decoded = decode_observation_payload(item.content)
                        profile = (
                            ((decoded.get("raw") or {}).get("qualification") or {}).get(
                                "profile_assessment"
                            )
                            or {}
                        )
                        if profile.get("verdict") == "ACCEPT":
                            cold_comparisons.append(
                                profile.get("cold_start_comparison")
                            )
                    if len(cold_comparisons) == 1:
                        facts["qualified_cold_start_comparison"] = cold_comparisons[0]
                except Exception as exc:  # noqa: BLE001
                    problems.append(
                        f"qualified cold comparison reload failed: {exc}"
                    )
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
    if facts.get("workload_oracle") == "echo":
        from atestframework.adapt.amigent.echo_shell_route_admission import (
            STAGING_DIR,
        )

        staging = fs_raw.get("echo_staging") if isinstance(fs_raw, dict) else None
        if not isinstance(staging, dict):
            problems.append("echo staging absence observation missing")
        else:
            status = str(staging.get("presence_status") or "")
            facts["echo_staging_presence_status"] = status
            if staging.get("path") != STAGING_DIR:
                problems.append(
                    "echo staging path is not the Shell-route staging directory"
                )
            elif status == "empty_listing_ambiguous":
                problems.append(
                    "echo staging absence ambiguous: empty_listing_ambiguous"
                )
            elif status != "confirmed_absent":
                problems.append(
                    f"echo staging absence refused: presence_status={status}"
                )
        term_subject = term_raw.get("termination_subject")
        if term_subject != "interactive_shell":
            problems.append(
                "fresh final termination did not observe interactive Shell/CLI tasks"
            )
        elif term_raw.get("shell_task_present") is not False:
            problems.append(
                "fresh final Shell/CLI termination is absent or ambiguous"
            )
        if term_raw.get("separate_echo_process_terminated") is True:
            problems.append(
                "termination claims a separate Echo process ended"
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
        and reclaim_delta == abs(baseline - final)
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
    qualified_scope = summary.get("qualified_environment_scope") is True
    install = summary.get("installation") or {}
    pre = summary.get("prelaunch_negatives") or {}
    session = summary.get("managed_session") or {}
    genuine = summary.get("genuine_execution") or {}
    registered = summary.get("registered_target") or {}
    protected_before = summary.get("protected_records_before")
    protected_after = summary.get("protected_records_after")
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
        (
            summary.get("protected_records_unchanged") is True
            and isinstance(protected_before, dict)
            and bool(protected_before)
            and all(isinstance(value, str) and value for value in protected_before.values())
            and protected_after == protected_before
            if qualified_scope
            else (
                held.get("checked") is True
                and held.get("disposition") == "TAINTED"
                and held.get("admissible") is False
                and held.get("prelaunch_exit_code") not in (None, 0)
                and held.get("preserved_byte_for_byte") is True
                and bool(held.get("sha256_before"))
                and held.get("sha256_before") == held.get("sha256_after")
            )
        ),
        (
            "qualified scope protected records unchanged="
            f"{summary.get('protected_records_unchanged')}"
            if qualified_scope
            else f"disposition={held.get('disposition')} sha256={held.get('sha256_after')}"
        ),
    )
    for key, needle, name in (
        ("limitation_observe_amiga_dos_command_avail", LIMITATION_REFUSAL, "limitation_refused_for_stated_reason"),
        ("prohibited_amiga_exec", EXEC_REFUSAL, "amiga_exec_refused_for_stated_reason"),
    ):
        entry = pre.get(key) or {}
        stderr = str(entry.get("stderr") or "")
        c.check(
            name,
            qualified_scope
            or (entry.get("exit_code") not in (None, 0) and needle in stderr),
            (
                "not part of the qualified-environment preflight"
                if qualified_scope
                else stderr[-240:] or "no refusal text retained"
            ),
        )
    bypass = pre.get("state_dir_bypass_attempt") or {}
    bypass_stderr = str(bypass.get("stderr") or "")
    c.check(
        "state_dir_bypass_refused",
        qualified_scope
        or (
            bypass.get("exit_code") not in (None, 0)
            and BYPASS_REFUSAL in bypass_stderr
            and bypass.get("bypass_targets_created") is False
        ),
        (
            "registered target configuration supplies no state-dir override"
            if qualified_scope
            else bypass_stderr[-240:] or "no refusal text retained"
        ),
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
        summary.get("held_target_preserved") is True
        and (
            not qualified_scope
            or (
                isinstance(protected_before, dict)
                and bool(protected_before)
                and all(
                    isinstance(value, str) and value
                    for value in protected_before.values()
                )
                and protected_after == protected_before
            )
        ),
        (
            f"preserved={summary.get('held_target_preserved')} "
            f"protected_count={len(protected_before or {})}"
        ),
    )

    sections = summary.get("result_sections") or {}
    profile = (
        ((summary.get("qualified_execution") or {}).get("qualification") or {}).get(
            "profile_assessment"
        )
        or {}
    )
    expected_sections = {
        "cold_start_comparison",
        "initialisation_accounting",
        "qualification",
        "application_ready_baseline",
        "application",
        "disposition_and_teardown",
    }
    c.check(
        "qualified_environment_scope_and_profile",
        (
            not qualified_scope
            or (
                summary.get("profile_id")
                == "amigaos31-a4000-disposable-workbench-newshell-avail"
                and profile.get("profile_id") == summary.get("profile_id")
                and profile.get("verdict") == "ACCEPT"
            )
        ),
        (
            f"qualified={qualified_scope} profile_id={summary.get('profile_id')} "
            f"profile_verdict={profile.get('verdict')}"
        ),
    )
    c.check(
        "six_independent_result_sections",
        not qualified_scope or set(sections) == expected_sections,
        f"sections={sorted(sections)}",
    )
    qualification_disposition = (
        ((summary.get("qualified_execution") or {}).get("qualification") or {}).get(
            "disposition_after"
        )
    )
    application_executed = bool(
        (((summary.get("qualified_execution") or {}).get("application") or {}).get("result") or {}).get(
            "run_id"
        )
    )
    c.check(
        "mandatory_hold_stopped_contact",
        (
            not qualified_scope
            or qualification_disposition not in {"TAINTED", "RECOVERY_REQUIRED"}
            or not application_executed
        ),
        f"qualification_disposition={qualification_disposition} application_executed={application_executed}",
    )
    cold = sections.get("cold_start_comparison") or {}
    c.check(
        "cold_start_failure_preserved_independently",
        (
            not qualified_scope
            or (
                cold.get("independent") is True
                and summary.get("cold_start_result_remains_independent") is True
                and summary.get("historical_cold_start_failure_overwritten") is False
            )
        ),
        (
            f"cold_verdict={cold.get('verdict')} independent={cold.get('independent')} "
            f"overwritten={summary.get('historical_cold_start_failure_overwritten')}"
        ),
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
    c.check(
        "application_ready_and_qualification_evidence_integrity",
        not qualified_scope
        or facts.get("durable_artefact_contract")
        in {"qualified", "qualified_file_utility", "qualified_echo"},
        f"durable_artefact_contract={facts.get('durable_artefact_contract')}",
    )
    c.check(
        "cold_start_section_matches_retained_qualification",
        not qualified_scope
        or (
            cold == facts.get("qualified_cold_start_comparison")
            and cold.get("cold") == facts.get("qualified_cold_baseline")
            and bool(facts.get("qualification_run_id"))
        ),
        (
            f"section_cold={cold.get('cold')} "
            f"retained_cold={facts.get('qualified_cold_baseline')}"
        ),
    )
    rc = facts.get("recorded_command_rc")
    workload_ok = facts.get("workload_oracle_ok")
    if workload_ok is None:
        # Historical Avail-only evidence path.
        workload_ok = facts.get("avail_oracle_ok") is True
    c.check(
        "actual_command_return_code_recorded",
        rc == 0 and workload_ok is True,
        (
            f"recorded rc={rc}; workload={facts.get('workload_oracle')}; "
            f"oracle: {facts.get('workload_oracle_detail') or facts.get('avail_oracle_detail', 'not evaluated')}"
        ),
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
        and (not qualified_scope or tolerance == ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES)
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
        (
            qualified_scope
            and followup.get("mode") == "qualified_scope_no_followup"
        )
        or (
            followup.get("mode") == "wrong_expected_functional_fail_check"
            and followup.get("exit_code") not in (None, 0)
            and fu_result.get("functional") == "FAIL"
            and fu_result.get("infrastructure") == "COMPLETED"
            and fu_result.get("cleanup") == "CLEAN"
            and followup.get("disposition_after") == "CLEAN"
        ),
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
    prelaunch = followup.get("prelaunch") if isinstance(followup.get("prelaunch"), dict) else {}
    prelaunch_exit = followup.get("exit_code")
    if prelaunch_exit is None:
        prelaunch_exit = prelaunch.get("exit_code")
    prelaunch_payload = (
        prelaunch.get("payload") if isinstance(prelaunch.get("payload"), dict) else {}
    )
    # Cold-start Avail follow-ups retain a blocked LifecycleRunner result.
    # Qualified-environment follow-ups must retain the actual host-side
    # verify-prelaunch refusal (nonzero exit, status=refused) plus exact
    # target/run/disposition-reason binding. A successful, malformed or
    # unrelated admission response must not satisfy defect detection.
    common_followup_ok = (
        followup.get("mode") == "post_taint_prerequisite_blocked_check"
        and fu_result.get("infrastructure") == "PREREQUISITE_BLOCKED"
        and fu_result.get("functional") == "NOT_EXECUTED"
        and "authoritative disposition TAINTED" in fu_msgs
        and bool(taint_reason)
        and taint_reason in fu_msgs
        and prelaunch_exit not in (None, 0)
    )
    if qualified_scope:
        disposition_reason = str(followup.get("disposition_reason") or "")
        prelaunch_reason = str(prelaunch_payload.get("reason") or "")
        qualified_followup_ok = (
            followup.get("disposition_after") == "TAINTED"
            and followup.get("disposition_admissible") is False
            and followup.get("bound_target_id") == machine_id
            and followup.get("bound_run_id") == run_id
            and followup.get("bound_taint_run_id") == run_id
            and "authoritative disposition TAINTED" in disposition_reason
            and taint_reason in disposition_reason
            and machine_id in disposition_reason
            and prelaunch_payload.get("status") == "refused"
            and "authoritative disposition TAINTED" in prelaunch_reason
            and taint_reason in prelaunch_reason
            and machine_id in (
                str(prelaunch_payload.get("target") or "") + prelaunch_reason
            )
        )
    else:
        qualified_followup_ok = True
    c.check(
        defect_names[2],
        common_followup_ok and qualified_followup_ok,
        (
            f"mode={followup.get('mode')} exit={prelaunch_exit} "
            f"prelaunch_status={prelaunch_payload.get('status')!r} "
            f"admissible={followup.get('disposition_admissible')} "
            f"bound_target={followup.get('bound_target_id')!r} "
            f"bound_run={followup.get('bound_run_id')!r}/"
            f"{followup.get('bound_taint_run_id')!r}; "
            f"{fu_msgs[-200:] or 'no refusal retained'}"
        ),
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
        "schema": (
            "atestframework.independent_consumer_acceptance.v3"
            if qualified_scope
            else "atestframework.independent_consumer_acceptance.v2"
        ),
        "scope": "qualified_environment" if qualified_scope else "cold_start",
        "profile_id": summary.get("profile_id") if qualified_scope else None,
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
