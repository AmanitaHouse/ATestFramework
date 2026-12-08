"""Sealed application-ready baseline admissions for qualified environments.

An application-ready baseline is distinct from the lifecycle runner's cold
Stage 3 baseline.  This module provides dependency-free record validation and
an in-memory admission ledger for offline rehearsal.  A live runner must still
verify and durably retain the underlying observations before using the schema.
"""

from __future__ import annotations

import hashlib
import json
import weakref
from dataclasses import dataclass
from typing import Any, Mapping

QUALIFICATION_EVIDENCE_SCHEMA = "atestframework.qualification_evidence.v1"
APPLICATION_READY_BASELINE_SCHEMA = "atestframework.application_ready_baseline.v1"
APPLICATION_READY_ADMISSION_SCHEMA = "atestframework.application_ready_baseline_admission.v1"
QUALIFIED_ENVIRONMENT_ADMISSION_SCHEMA = "atestframework.qualified_environment_admission.v1"
APPLICATION_READY_BASELINE_DOMAIN = "application_ready_baseline"
APPLICATION_READY_ADMISSION_FILENAME = "application_ready_baseline_admission.json"

IDENTITY_FIELDS = (
    "run_id",
    "objective_id",
    "target_id",
    "operating_system",
    "route_id",
    "boot_id",
    "session_id",
)
INVALIDATION_REASONS = frozenset(
    {
        "reboot",
        "emulator_restart",
        "managed_session_ended",
        "mandatory_hold",
        "unrecorded_contact",
        "undeclared_initialisation_operation",
        "pre_application_memory_below_baseline",
        "target_changed",
        "operating_system_changed",
        "route_changed",
        "amigent_daemon_changed",
        "qualification_invalidated",
    }
)


class ApplicationReadyBaselineError(ValueError):
    """Application-ready baseline evidence or admission was refused."""


def _canonical_digest(record: Mapping[str, Any]) -> str:
    payload = {str(k): v for k, v in record.items() if k != "content_digest"}
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _non_empty(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ApplicationReadyBaselineError(f"{name} must be a non-empty string")
    return value


def _memory(value: Any, name: str = "memory") -> dict[str, int]:
    if not isinstance(value, Mapping):
        raise ApplicationReadyBaselineError(f"{name} must be a memory observation")
    aliases = {
        "total_free": ("total_free", "total"),
        "chip_free": ("chip_free", "chip"),
        "fast_free": ("fast_free", "fast"),
    }
    result: dict[str, int] = {}
    for field, names in aliases.items():
        found = next((value[k] for k in names if k in value), None)
        if not isinstance(found, int) or isinstance(found, bool) or found < 0:
            raise ApplicationReadyBaselineError(f"{name} {field} must be a non-negative int")
        result[field] = found
    if result["total_free"] != result["chip_free"] + result["fast_free"]:
        raise ApplicationReadyBaselineError(
            f"{name} total_free must equal chip_free + fast_free"
        )
    return result


def build_qualification_evidence_record(
    *,
    evidence_id: str,
    profile_id: str,
    initialisation: Mapping[str, Any],
    qualification: Mapping[str, Any],
    framework_resources: Mapping[str, Any],
    run_id: str,
    objective_id: str,
    target_id: str,
    operating_system: str,
    route_id: str,
    boot_id: str,
    session_id: str,
) -> dict[str, Any]:
    """Build digest-bound qualification evidence from passing assessments."""
    for name, result in (
        ("initialisation", initialisation),
        ("qualification", qualification),
        ("framework_resources", framework_resources),
    ):
        if not isinstance(result, Mapping) or result.get("verdict") != "ACCEPT":
            raise ApplicationReadyBaselineError(
                f"qualification evidence requires an ACCEPT {name} assessment"
            )
    record: dict[str, Any] = {
        "schema": QUALIFICATION_EVIDENCE_SCHEMA,
        "evidence_id": _non_empty(evidence_id, "evidence_id"),
        "profile_id": _non_empty(profile_id, "profile_id"),
        "initialisation": dict(initialisation),
        "qualification": dict(qualification),
        "framework_resources": dict(framework_resources),
        "invalidated": False,
    }
    values = {
        "run_id": run_id,
        "objective_id": objective_id,
        "target_id": target_id,
        "operating_system": operating_system,
        "route_id": route_id,
        "boot_id": boot_id,
        "session_id": session_id,
    }
    record.update({name: _non_empty(values[name], name) for name in IDENTITY_FIELDS})
    record["content_digest"] = _canonical_digest(record)
    return record


def validate_qualification_evidence(
    evidence: Any,
    *,
    profile_id: str,
    identities: Mapping[str, str],
) -> dict[str, Any]:
    """Validate integrity, accepted assessments and all qualification bindings."""
    if not isinstance(evidence, Mapping):
        raise ApplicationReadyBaselineError("qualification evidence must be an object")
    checked = dict(evidence)
    if checked.get("schema") != QUALIFICATION_EVIDENCE_SCHEMA:
        raise ApplicationReadyBaselineError("qualification evidence schema is not admitted")
    if checked.get("profile_id") != profile_id:
        raise ApplicationReadyBaselineError("qualification profile binding does not match")
    if checked.get("invalidated") is not False:
        raise ApplicationReadyBaselineError("qualification evidence is invalidated")
    digest = checked.get("content_digest")
    if not isinstance(digest, str) or digest != _canonical_digest(checked):
        raise ApplicationReadyBaselineError("qualification evidence digest does not match")
    _non_empty(checked.get("evidence_id"), "qualification evidence_id")
    for name in IDENTITY_FIELDS:
        expected = identities.get(name)
        if checked.get(name) != expected:
            raise ApplicationReadyBaselineError(
                f"qualification evidence {name} does not match"
            )
    for name in ("initialisation", "qualification", "framework_resources"):
        result = checked.get(name)
        if not isinstance(result, Mapping) or result.get("verdict") != "ACCEPT":
            raise ApplicationReadyBaselineError(
                f"qualification evidence {name} is not accepted"
            )
    return checked


def _validate_cold_baseline_provenance(
    provenance: Any,
    *,
    cold_baseline: Mapping[str, Any],
    qualification_evidence: Mapping[str, Any],
) -> dict[str, Any]:
    """Bind the cold reading to its retained qualification-run Stage 3 admission."""
    from atestframework.adapt.live_baseline import (
        LIVE_BASELINE_ADMISSION_SCHEMA,
        validate_live_markers,
    )

    if not isinstance(provenance, Mapping):
        raise ApplicationReadyBaselineError(
            "cold baseline provenance must be a sealed live Stage 3 admission"
        )
    checked = dict(provenance)
    if checked.get("schema") != LIVE_BASELINE_ADMISSION_SCHEMA:
        raise ApplicationReadyBaselineError("cold baseline provenance schema is not admitted")
    cold = _memory(cold_baseline, "cold baseline")
    expected = {
        "run_id": qualification_evidence.get("run_id"),
        "target_id": qualification_evidence.get("target_id"),
        "session_id": qualification_evidence.get("session_id"),
        "objective_id": qualification_evidence.get("objective_id"),
        "free_bytes": cold["total_free"],
    }
    for field, value in expected.items():
        if checked.get(field) != value:
            raise ApplicationReadyBaselineError(
                f"cold baseline provenance {field} does not match qualification"
            )
    try:
        markers = validate_live_markers(checked.get("markers"))
    except Exception as exc:  # noqa: BLE001
        raise ApplicationReadyBaselineError(
            f"cold baseline provenance markers refused: {exc}"
        ) from exc
    for field, marker in (
        ("run_id", "live_baseline_run_id"),
        ("target_id", "live_baseline_target_id"),
        ("session_id", "live_baseline_session_id"),
    ):
        if markers[marker] != checked[field]:
            raise ApplicationReadyBaselineError(
                f"cold baseline provenance marker {marker} does not match"
            )
    checked["markers"] = markers
    return checked


def build_qualified_environment_admission(
    *,
    qualification_evidence: Mapping[str, Any],
    cold_baseline: Mapping[str, Any],
    cold_baseline_provenance: Mapping[str, Any],
    profile_id: str,
) -> dict[str, Any]:
    """Seal the accepted qualification and its unchanged cold reading for hand-off."""
    if not isinstance(qualification_evidence, Mapping):
        raise ApplicationReadyBaselineError("qualification evidence must be an object")
    evidence = dict(qualification_evidence)
    identities = {name: evidence.get(name) for name in IDENTITY_FIELDS}
    checked = validate_qualification_evidence(
        evidence,
        profile_id=_non_empty(profile_id, "profile_id"),
        identities=identities,
    )
    cold = _memory(cold_baseline, "cold baseline")
    admission: dict[str, Any] = {
        "schema": QUALIFIED_ENVIRONMENT_ADMISSION_SCHEMA,
        "profile_id": profile_id,
        "qualification_evidence": checked,
        "cold_baseline": cold,
        "cold_baseline_provenance": _validate_cold_baseline_provenance(
            cold_baseline_provenance,
            cold_baseline=cold,
            qualification_evidence=checked,
        ),
    }
    admission["content_digest"] = _canonical_digest(admission)
    return admission


def validate_qualified_environment_admission(
    admission: Any,
    *,
    profile_id: str,
) -> dict[str, Any]:
    """Verify a sealed qualification hand-off without granting target contact."""
    if not isinstance(admission, Mapping):
        raise ApplicationReadyBaselineError(
            "qualified environment admission must be an object"
        )
    checked = dict(admission)
    if checked.get("schema") != QUALIFIED_ENVIRONMENT_ADMISSION_SCHEMA:
        raise ApplicationReadyBaselineError(
            "qualified environment admission schema is not admitted"
        )
    if checked.get("profile_id") != profile_id:
        raise ApplicationReadyBaselineError(
            "qualified environment admission profile does not match"
        )
    digest = checked.get("content_digest")
    if not isinstance(digest, str) or digest != _canonical_digest(checked):
        raise ApplicationReadyBaselineError(
            "qualified environment admission digest does not match"
        )
    evidence = checked.get("qualification_evidence")
    if not isinstance(evidence, Mapping):
        raise ApplicationReadyBaselineError(
            "qualified environment admission has no qualification evidence"
        )
    identities = {name: evidence.get(name) for name in IDENTITY_FIELDS}
    checked["qualification_evidence"] = validate_qualification_evidence(
        evidence,
        profile_id=profile_id,
        identities=identities,
    )
    checked["cold_baseline"] = _memory(checked.get("cold_baseline"), "cold baseline")
    checked["cold_baseline_provenance"] = _validate_cold_baseline_provenance(
        checked.get("cold_baseline_provenance"),
        cold_baseline=checked["cold_baseline"],
        qualification_evidence=checked["qualification_evidence"],
    )
    return checked


def build_application_ready_record(
    reading: Mapping[str, Any],
    *,
    profile_id: str,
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
) -> dict[str, Any]:
    """Build a fresh-reading record beside, never in place of, the cold baseline."""
    if any(
        key in reading
        for key in ("derived_from", "arithmetic_offset", "subtracted_bytes", "allowance")
    ):
        raise ApplicationReadyBaselineError(
            "application-ready baseline must be a fresh reading, not arithmetic derivation"
        )
    identities = {
        "run_id": run_id,
        "objective_id": objective_id,
        "target_id": target_id,
        "operating_system": operating_system,
        "route_id": route_id,
        "boot_id": boot_id,
        "session_id": session_id,
    }
    identities = {name: _non_empty(identities[name], name) for name in IDENTITY_FIELDS}
    evidence = validate_qualification_evidence(
        qualification_evidence,
        profile_id=_non_empty(profile_id, "profile_id"),
        identities=identities,
    )
    record: dict[str, Any] = {
        "schema": APPLICATION_READY_BASELINE_SCHEMA,
        "profile_id": profile_id,
        "reading": _memory(reading, "application-ready reading"),
        "cold_baseline": _memory(cold_baseline, "cold baseline"),
        "observation_source": "fresh_live_reading",
        "observed_at": _non_empty(observed_at, "observed_at"),
        "qualification_evidence_id": evidence["evidence_id"],
        "qualification_evidence_digest": evidence["content_digest"],
        "established_once": True,
        "invalidated": False,
    }
    record.update(identities)
    record["content_digest"] = _canonical_digest(record)
    return record


def validate_application_ready_record(record: Any) -> dict[str, Any]:
    """Validate a baseline record without granting an admission."""
    if not isinstance(record, Mapping):
        raise ApplicationReadyBaselineError("application-ready baseline must be an object")
    checked = dict(record)
    if checked.get("schema") != APPLICATION_READY_BASELINE_SCHEMA:
        raise ApplicationReadyBaselineError("application-ready baseline schema is not admitted")
    if checked.get("observation_source") != "fresh_live_reading":
        raise ApplicationReadyBaselineError("application-ready baseline is not a fresh reading")
    if checked.get("established_once") is not True:
        raise ApplicationReadyBaselineError("application-ready baseline is not once-only")
    if checked.get("invalidated") is not False:
        raise ApplicationReadyBaselineError("application-ready baseline is invalidated")
    _memory(checked.get("reading"), "application-ready reading")
    _memory(checked.get("cold_baseline"), "cold baseline")
    for name in (*IDENTITY_FIELDS, "profile_id", "qualification_evidence_id"):
        _non_empty(checked.get(name), name)
    digest = checked.get("content_digest")
    if not isinstance(digest, str) or digest != _canonical_digest(checked):
        raise ApplicationReadyBaselineError("application-ready baseline digest does not match")
    return checked


@dataclass(frozen=True, eq=False)
class ApplicationReadyBaselineAdmission:
    """Opaque admission issued once for one boot/session."""

    schema: str
    record: Mapping[str, Any]


_GENUINE_ADMISSIONS: "weakref.WeakSet[ApplicationReadyBaselineAdmission]" = weakref.WeakSet()
_INVALIDATED: "weakref.WeakKeyDictionary[ApplicationReadyBaselineAdmission, str]" = (
    weakref.WeakKeyDictionary()
)


def is_genuine_application_ready_admission(admission: Any) -> bool:
    return (
        isinstance(admission, ApplicationReadyBaselineAdmission)
        and admission in _GENUINE_ADMISSIONS
    )


class ApplicationReadyBaselineRegistry:
    """Once-only admission ledger scoped to an orchestrated workflow."""

    def __init__(self) -> None:
        self._by_boot: dict[str, ApplicationReadyBaselineAdmission] = {}
        self._by_session: dict[str, ApplicationReadyBaselineAdmission] = {}

    def establish(self, record: Mapping[str, Any]) -> ApplicationReadyBaselineAdmission:
        checked = validate_application_ready_record(record)
        boot_id = checked["boot_id"]
        session_id = checked["session_id"]
        if boot_id in self._by_boot or session_id in self._by_session:
            raise ApplicationReadyBaselineError(
                "application-ready baseline already established for this boot/session"
            )
        admission = ApplicationReadyBaselineAdmission(
            schema=APPLICATION_READY_ADMISSION_SCHEMA,
            record=checked,
        )
        self._by_boot[boot_id] = admission
        self._by_session[session_id] = admission
        _GENUINE_ADMISSIONS.add(admission)
        return admission

    def invalidate(
        self,
        admission: ApplicationReadyBaselineAdmission,
        reason: str,
    ) -> None:
        if not is_genuine_application_ready_admission(admission):
            raise ApplicationReadyBaselineError("baseline admission is not genuine")
        if reason not in INVALIDATION_REASONS:
            raise ApplicationReadyBaselineError(f"unknown baseline invalidation reason {reason!r}")
        _INVALIDATED[admission] = reason

    def require_valid(
        self,
        admission: ApplicationReadyBaselineAdmission,
        *,
        identities: Mapping[str, str] | None = None,
        current_reading: Mapping[str, Any] | None = None,
        tolerance: int = 64,
    ) -> dict[str, Any]:
        if not is_genuine_application_ready_admission(admission):
            raise ApplicationReadyBaselineError("baseline admission is not genuine")
        if admission in _INVALIDATED:
            raise ApplicationReadyBaselineError(
                f"baseline admission invalidated: {_INVALIDATED[admission]}"
            )
        record = validate_application_ready_record(admission.record)
        if self._by_boot.get(record["boot_id"]) is not admission:
            raise ApplicationReadyBaselineError("baseline admission is not this ledger's record")
        if identities:
            for name in IDENTITY_FIELDS:
                if name in identities and identities[name] != record[name]:
                    reason = {
                        "target_id": "target_changed",
                        "operating_system": "operating_system_changed",
                        "route_id": "route_changed",
                    }.get(name, "qualification_invalidated")
                    self.invalidate(admission, reason)
                    raise ApplicationReadyBaselineError(
                        f"baseline admission {name} does not match"
                    )
        if current_reading is not None:
            if not isinstance(tolerance, int) or isinstance(tolerance, bool) or not 0 <= tolerance <= 64:
                raise ApplicationReadyBaselineError("baseline tolerance must be between 0 and 64")
            current = _memory(current_reading, "pre-application reading")
            baseline = _memory(record["reading"], "application-ready reading")
            if any(
                current[name] < baseline[name] - tolerance
                for name in ("total_free", "chip_free", "fast_free")
            ):
                self.invalidate(admission, "pre_application_memory_below_baseline")
                raise ApplicationReadyBaselineError(
                    "pre-application reading is below the application-ready baseline"
                )
        return record
