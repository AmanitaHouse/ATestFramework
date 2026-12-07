"""Current-run live baseline provenance for registered disposable targets.

A Stage 3 baseline read live from a registered disposable target in the current
run may be published as ``fictional: false`` only through a
``LiveBaselineAdmission`` issued by ``verify_live_baseline``. The runner calls
it after checking, independently of the adapter's claims:

- a genuine registered loopback binding attached to this run;
- a verified active ``ManagedSession`` matching the binding's session;
- a durable raw artefact, re-read from the run's authoritative artefact
  directory, whose digest, binding and reading match the published markers.

Retained (historical) formal-observation baselines keep their own markers in
``observation.py``. Simulated baselines remain ``fictional: true``.
"""

from __future__ import annotations

import os
import weakref
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping

LIVE_PROVENANCE_TIER = "observed"
LIVE_PROVENANCE_SOURCE = "registered_disposable_current_run"
LIVE_BASELINE_DOMAIN = "baseline_observation"
LIVE_BASELINE_SCHEMA = "atestframework.live_baseline.v1"
LIVE_BASELINE_ADMISSION_SCHEMA = "atestframework.live_baseline_admission.v1"
LIVE_BASELINE_ADMISSION_FILENAME = "live_baseline_admission.json"
ADMITTED_LIVE_OBSERVERS = frozenset(
    {"sysinfo.total_free", "sysinfo.chip_free+fast_free"}
)
TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

PUBLIC_LIVE_BASELINE_FIELDS = frozenset(
    {
        "live_current_run_observation",
        "live_baseline_provenance_tier",
        "live_baseline_provenance_source",
        "live_baseline_run_id",
        "live_baseline_session_id",
        "live_baseline_target_id",
        "live_baseline_observer",
        "live_baseline_observed_at_utc",
        "live_baseline_artefact_id",
        "live_baseline_content_digest",
    }
)


class LiveBaselineError(ValueError):
    """Live baseline provenance could not be admitted."""


@dataclass(frozen=True, eq=False)
class LiveBaselineAdmission:
    markers: Mapping[str, Any]
    free_bytes: int


_GENUINE_ADMISSIONS: "weakref.WeakSet[LiveBaselineAdmission]" = weakref.WeakSet()


def is_genuine_live_admission(admission: Any) -> bool:
    return isinstance(admission, LiveBaselineAdmission) and admission in _GENUINE_ADMISSIONS


def utc_timestamp(moment: datetime | None = None) -> str:
    return (moment or datetime.now(timezone.utc)).strftime(TIMESTAMP_FORMAT)


def _parse_timestamp(value: Any) -> datetime:
    if not isinstance(value, str):
        raise LiveBaselineError("live baseline timestamp must be a string")
    try:
        return datetime.strptime(value, TIMESTAMP_FORMAT).replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise LiveBaselineError(f"live baseline timestamp {value!r} is not UTC ISO-8601") from exc


def validate_live_markers(markers: Any) -> dict[str, Any]:
    """Shape-only validation; admission additionally needs ``verify_live_baseline``."""
    if not isinstance(markers, dict):
        raise LiveBaselineError("live baseline markers must be an object")
    keys = set(markers)
    if keys != PUBLIC_LIVE_BASELINE_FIELDS:
        raise LiveBaselineError(
            "live baseline markers must be exactly "
            f"{sorted(PUBLIC_LIVE_BASELINE_FIELDS)}; got {sorted(keys)}"
        )
    if markers["live_current_run_observation"] is not True:
        raise LiveBaselineError("live baseline must declare live_current_run_observation=true")
    if (
        markers["live_baseline_provenance_tier"] != LIVE_PROVENANCE_TIER
        or markers["live_baseline_provenance_source"] != LIVE_PROVENANCE_SOURCE
    ):
        raise LiveBaselineError(
            "live baseline provenance pair not admitted "
            f"({markers['live_baseline_provenance_tier']!r}, "
            f"{markers['live_baseline_provenance_source']!r})"
        )
    for name in sorted(PUBLIC_LIVE_BASELINE_FIELDS - {"live_current_run_observation"}):
        value = markers[name]
        if not isinstance(value, str) or not value.strip():
            raise LiveBaselineError(f"live baseline {name} must be a non-empty string")
    if markers["live_baseline_observer"] not in ADMITTED_LIVE_OBSERVERS:
        raise LiveBaselineError(
            f"live baseline observer {markers['live_baseline_observer']!r} not admitted"
        )
    _parse_timestamp(markers["live_baseline_observed_at_utc"])
    return {k: markers[k] for k in sorted(PUBLIC_LIVE_BASELINE_FIELDS)}


def build_live_baseline_artefact(
    *,
    run_id: str,
    session_id: str,
    target_id: str,
    objective_id: str,
    observer: str,
    observed_at: str,
    free_bytes: int,
    sysinfo: Mapping[str, Any],
) -> dict[str, Any]:
    """Payload the adapter retains durably for the reading it publishes."""
    return {
        "binding": {
            "run_id": run_id,
            "session_id": session_id,
            "target_id": target_id,
            "objective_id": objective_id,
            "verification_stage": "baseline",
        },
        "raw": {
            "schema": LIVE_BASELINE_SCHEMA,
            "observer": observer,
            "observed_at": observed_at,
            "free_bytes": int(free_bytes),
            "sysinfo": {str(k): v for k, v in dict(sysinfo).items()},
        },
        "semantic": {"current_run_observation": True, "free_bytes": int(free_bytes)},
    }


def _same_path(a: Path, b: Path) -> bool:
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def verify_live_baseline(
    markers: Any,
    *,
    run_id: str,
    free_bytes: int,
    binding: Any,
    artefact_root: Any,
    verify_session: Callable[[Any], Any],
    started_at: datetime | None = None,
) -> LiveBaselineAdmission:
    """Independently verify a live baseline claim; refuse anything unbound.

    ``verify_session(binding)`` must re-verify the live ``ManagedSession`` and
    return its admission receipt (``require_bound_loopback_contact``).
    """
    from atestframework.admit.registered_binding import bound_run_id, is_genuine_binding
    from atestframework.lifecycle.durable_artefacts import (
        DurableRetainedArtefactStore,
        decode_observation_payload,
    )

    checked = validate_live_markers(markers)
    if not isinstance(free_bytes, int) or isinstance(free_bytes, bool) or free_bytes <= 0:
        raise LiveBaselineError("live baseline free_bytes must be a positive int")
    if not is_genuine_binding(binding):
        raise LiveBaselineError("live baseline refused: no genuine registered target binding")
    if not run_id or bound_run_id(binding) != run_id:
        raise LiveBaselineError("live baseline refused: binding is not attached to this run")
    if checked["live_baseline_run_id"] != run_id:
        raise LiveBaselineError("live baseline run_id does not match the current run")
    if not binding.session_id or checked["live_baseline_session_id"] != binding.session_id:
        raise LiveBaselineError("live baseline session_id does not match the run binding")
    if checked["live_baseline_target_id"] != binding.machine_id:
        raise LiveBaselineError("live baseline target_id does not match the run binding")
    try:
        receipt = verify_session(binding)
    except Exception as exc:  # noqa: BLE001 — any session failure refuses the label
        raise LiveBaselineError(f"live baseline refused: managed session not verified ({exc})") from exc
    if (
        receipt is None
        or getattr(receipt, "session_id", None) != binding.session_id
        or int(getattr(receipt, "session_pid", 0) or 0) != int(binding.session_pid)
        or getattr(receipt, "session_creation_token", None) != binding.session_creation_token
    ):
        raise LiveBaselineError("live baseline refused: managed session receipt does not match")
    observed_at = _parse_timestamp(checked["live_baseline_observed_at_utc"])
    if observed_at > datetime.now(timezone.utc):
        raise LiveBaselineError("live baseline observation time is in the future")
    if started_at is not None and observed_at < started_at.replace(microsecond=0):
        raise LiveBaselineError("live baseline observation predates the current run")

    if artefact_root is None:
        raise LiveBaselineError("live baseline refused: no durable artefact directory")
    expected_root = Path(binding.authoritative_disposition_dir) / "artefacts" / run_id
    if not _same_path(Path(artefact_root), expected_root):
        raise LiveBaselineError(
            "live baseline artefact directory is not the run's authoritative artefact directory"
        )
    try:
        store = DurableRetainedArtefactStore.load(expected_root)
    except (OSError, ValueError, KeyError) as exc:
        raise LiveBaselineError(f"live baseline artefact unreadable: {exc}") from exc
    artefact_id = checked["live_baseline_artefact_id"]
    issues = store.verify(
        artefact_id=artefact_id,
        expected_digest=checked["live_baseline_content_digest"],
        domain=LIVE_BASELINE_DOMAIN,
    )
    if issues:
        raise LiveBaselineError(f"live baseline artefact refused: {issues}")
    record = store.get(artefact_id)
    assert record is not None
    try:
        payload = decode_observation_payload(record.content)
    except ValueError as exc:
        raise LiveBaselineError(f"live baseline artefact undecodable: {exc}") from exc
    bound = payload.get("binding") or {}
    raw = payload.get("raw") or {}
    expected_binding = {
        "run_id": run_id,
        "session_id": binding.session_id,
        "target_id": binding.machine_id,
        "objective_id": binding.objective_id,
    }
    for key, value in expected_binding.items():
        if bound.get(key) != value:
            raise LiveBaselineError(f"live baseline artefact binding {key} does not match")
    if raw.get("schema") != LIVE_BASELINE_SCHEMA:
        raise LiveBaselineError("live baseline artefact schema not admitted")
    if raw.get("free_bytes") != free_bytes:
        raise LiveBaselineError("live baseline artefact reading does not match the baseline")
    if raw.get("observer") != checked["live_baseline_observer"]:
        raise LiveBaselineError("live baseline artefact observer does not match")
    if raw.get("observed_at") != checked["live_baseline_observed_at_utc"]:
        raise LiveBaselineError("live baseline artefact timestamp does not match")
    sysinfo = raw.get("sysinfo")
    if not isinstance(sysinfo, dict):
        raise LiveBaselineError("live baseline artefact carries no raw sysinfo")
    from atestframework.adapt.amigent.resource_measure import snapshot_from_sysinfo

    try:
        snap, source = snapshot_from_sysinfo(sysinfo)
    except Exception as exc:  # noqa: BLE001
        raise LiveBaselineError(f"live baseline raw sysinfo unusable: {exc}") from exc
    if snap.free_bytes != free_bytes or source != checked["live_baseline_observer"]:
        raise LiveBaselineError("live baseline raw sysinfo does not entail the baseline")

    admission = LiveBaselineAdmission(markers=dict(checked), free_bytes=free_bytes)
    _GENUINE_ADMISSIONS.add(admission)
    return admission
