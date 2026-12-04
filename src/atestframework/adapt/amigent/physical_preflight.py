"""Operator preflight record for restricted physical admission (O1–O11).

Required fields and permissible availability are defined centrally. Callers
cannot mark indispensable fields optional. Affirmative resource judgements are
required — not arbitrary non-empty strings. No invented ApolloOS memory thresholds.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Mapping

from atestframework.persist import atomic_write_json

Availability = Literal["confirmed", "unavailable", "not_applicable"]
VALID_AVAILABILITY = frozenset({"confirmed", "unavailable", "not_applicable"})

# Central schema: name -> (blocks_if_unavailable, affirmative_pattern or None)
# Affirmative patterns require structured tokens in the value when confirmed.
_FIELD_SPEC: dict[str, tuple[bool, re.Pattern[str] | None]] = {
    "O1_session_header": (True, re.compile(r".+\S.*")),
    "O2_environment": (
        True,
        re.compile(r"^(Workbench|CLI without Workbench|uncertain)(\b|;|,|$).*", re.I),
    ),
    "O3_os_identity": (True, re.compile(r".+\S.*")),
    "O4_T_assign": (False, None),  # may be unavailable (baseline-only)
    "O5_daemon_flags": (False, None),  # may be unavailable (baseline-only)
    "O6_host_runtime": (True, re.compile(r".+\S.*")),
    "O7_memory_and_reserve": (
        True,
        # Actual memory measurement + unit + affirmative reserve; no invented threshold.
        re.compile(
            r"(?i)"
            r"(?=.*\b(?:chip_free|fast_free|total_free|chip_total|fast_total|free_mem)"
            r"\s*=\s*\d+(?:\.\d+)?\s*(?:B|KB|MB|GB|bytes)\b)"
            r"(?=.*\boperator_reserve\s*=\s*adequate(?:_for_single_baseline)?\b).+"
        ),
    ),
    "O8_responsiveness_and_ram": (
        True,
        re.compile(
            r"(?i)(?=.*\bresponsive\s*=\s*yes\b)(?=.*\bram_usable\s*=\s*yes\b).+"
        ),
    ),
    "O9_physical_recovery": (
        True,
        re.compile(r"(?i)(?=.*\brecovery_available\s*=\s*yes\b).+"),
    ),
    "O10_binding": (True, re.compile(r".+\S.*")),
    "O11_package_seal": (True, re.compile(r".+\S.*")),
}

REQUIRED_FIELD_NAMES: tuple[str, ...] = tuple(_FIELD_SPEC.keys())

# Negative / non-affirmative tokens that must not appear for confirmed judgements.
_NEGATIVE = re.compile(
    r"(?i)\b(operator_reserve\s*=\s*(inadequate|no|false)|"
    r"responsive\s*=\s*(no|false)|"
    r"ram_usable\s*=\s*(no|false)|"
    r"recovery_available\s*=\s*(no|false))\b"
)


@dataclass(frozen=True)
class PreflightField:
    name: str
    availability: Availability
    value: str = ""
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        blocks, _ = _FIELD_SPEC[self.name]
        return {
            "name": self.name,
            "availability": self.availability,
            "value": self.value,
            "blocks_admission_if_unavailable": blocks,
            "notes": self.notes,
        }


@dataclass(frozen=True)
class OperatorPreflightRecord:
    """Completed O1–O11 package (may be fictional in host verification)."""

    record_id: str
    framework_target_id: str
    fields: tuple[PreflightField, ...]
    no_concurrent_amigents_confirmed: bool
    fictional: bool = True
    notes: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        # Validate shape eagerly so bad records cannot be minted.
        self._validate_shape()

    def _validate_shape(self) -> None:
        if not self.record_id.strip():
            raise PermissionError("preflight record_id required")
        if not self.fields:
            raise PermissionError("preflight fields collection is empty")
        if any(f.availability not in VALID_AVAILABILITY for f in self.fields):
            raise PermissionError("invalid preflight availability value")
        names = [f.name for f in self.fields]
        if len(names) != len(set(names)):
            raise PermissionError("duplicate preflight fields refused")
        missing = [n for n in REQUIRED_FIELD_NAMES if n not in names]
        if missing:
            raise PermissionError(f"missing mandatory preflight fields: {missing}")
        extra = [n for n in names if n not in _FIELD_SPEC]
        if extra:
            raise PermissionError(f"unknown preflight fields refused: {extra}")
        # Refuse contradictory duplicates of meaning via notes claiming optional.
        for f in self.fields:
            blocks, _ = _FIELD_SPEC[f.name]
            if "optional" in f.notes.lower() and blocks:
                raise PermissionError(
                    f"caller must not mark indispensable field {f.name!r} optional"
                )

    def assert_admissible(self) -> None:
        self._validate_shape()
        if not self.no_concurrent_amigents_confirmed:
            raise PermissionError(
                "operator must confirm no concurrent AmiGent clients against the target"
            )
        by_name = {f.name: f for f in self.fields}
        for name, (blocks, pattern) in _FIELD_SPEC.items():
            f = by_name[name]
            if f.availability == "unavailable":
                if blocks:
                    raise PermissionError(
                        f"indispensable preflight field {name!r} unavailable; "
                        "admission blocked"
                    )
                continue
            if f.availability == "not_applicable" and blocks:
                raise PermissionError(
                    f"indispensable preflight field {name!r} cannot be not_applicable"
                )
            if f.availability == "confirmed":
                if not f.value.strip():
                    raise PermissionError(
                        f"indispensable preflight field {name!r} confirmed but empty"
                    )
                if _NEGATIVE.search(f.value):
                    raise PermissionError(
                        f"negative resource/operational judgement in {name!r} refused"
                    )
                if pattern is not None and not pattern.search(f.value):
                    raise PermissionError(
                        f"preflight field {name!r} lacks required affirmative judgement"
                    )

    def contract_digest(self) -> str:
        """Immutable digest of the full preflight content (not merely record_id)."""
        payload = {
            "record_id": self.record_id,
            "framework_target_id": self.framework_target_id,
            "fields": [f.to_dict() for f in self.fields],
            "no_concurrent_amigents_confirmed": self.no_concurrent_amigents_confirmed,
            "fictional": self.fictional,
            "notes": list(self.notes),
        }
        blob = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(blob).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "framework_target_id": self.framework_target_id,
            "fields": [f.to_dict() for f in self.fields],
            "no_concurrent_amigents_confirmed": self.no_concurrent_amigents_confirmed,
            "fictional": self.fictional,
            "notes": list(self.notes),
            "contract_digest": self.contract_digest(),
        }


def fictional_complete_preflight(
    *,
    framework_target_id: str,
    record_id: str = "fictional-preflight-1",
) -> OperatorPreflightRecord:
    """Host-verification preflight with all indispensable fields confirmed."""
    fields = (
        PreflightField("O1_session_header", "confirmed", "fictional-session"),
        PreflightField("O2_environment", "confirmed", "Workbench"),
        PreflightField("O3_os_identity", "confirmed", "ApolloOS-fictional"),
        PreflightField(
            "O4_T_assign",
            "unavailable",
            "",
            notes="baseline-only; EXEC remains blocked",
        ),
        PreflightField(
            "O5_daemon_flags",
            "unavailable",
            "",
            notes="baseline-only; physical TLS unknown accepted for simulated path",
        ),
        PreflightField("O6_host_runtime", "confirmed", "dedicated-f3990b6"),
        PreflightField(
            "O7_memory_and_reserve",
            "confirmed",
            "chip_free=1048576 B; fast_free=8388608 B; total_free=9437184 B; "
            "operator_reserve=adequate_for_single_baseline",
            notes="operator-reported measurements; no invented ApolloOS threshold",
        ),
        PreflightField(
            "O8_responsiveness_and_ram",
            "confirmed",
            "responsive=yes; ram_usable=yes",
        ),
        PreflightField(
            "O9_physical_recovery",
            "confirmed",
            "recovery_available=yes; console+power (fictional)",
        ),
        PreflightField("O10_binding", "confirmed", framework_target_id),
        PreflightField("O11_package_seal", "confirmed", "manifest-ok"),
    )
    return OperatorPreflightRecord(
        record_id=record_id,
        framework_target_id=framework_target_id,
        fields=fields,
        no_concurrent_amigents_confirmed=True,
        fictional=True,
        notes=("host verification only; not operator physical observations",),
    )


BASELINE_RESOURCE_EFFECTS = (
    "CMD_CHANNEL open",
    "connect-time SYSINFO packing-rate learning",
    "possible COMPRESS negotiation (opcode 34)",
    "protocol 5+ deflate measurement on first SYSINFO",
)

# Volatile operator observations that must be refreshed immediately before an
# eventual authorised physical session (not during host-only development).
VOLATILE_PREFLIGHT_FIELDS: tuple[str, ...] = (
    "O7_memory_and_reserve",
    "O8_responsiveness_and_ram",
)


@dataclass(frozen=True)
class SessionVolatileRefresh:
    """Session-time volatile observations bound into the eventual session contract.

    Does not invent freshness thresholds. Values must be operator-supplied.
    """

    o7_memory_and_reserve: str
    o8_responsiveness_and_ram: str
    continued_supervision: bool
    no_competing_clients: bool
    stable_conditions_unchanged: bool
    o5_daemon_tls_uncertainty_accepted: bool
    recorded_at_utc: str = ""

    def __post_init__(self) -> None:
        if self.continued_supervision is not True:
            raise PermissionError(
                "continued_supervision must be Boolean True (strict)"
            )
        if self.no_competing_clients is not True:
            raise PermissionError(
                "no_competing_clients must be Boolean True (strict)"
            )
        if self.stable_conditions_unchanged is not True:
            raise PermissionError(
                "stable_conditions_unchanged must be Boolean True (strict)"
            )
        if self.o5_daemon_tls_uncertainty_accepted is not True:
            raise PermissionError(
                "o5_daemon_tls_uncertainty_accepted must be Boolean True (strict)"
            )
        if not self.o7_memory_and_reserve.strip():
            raise PermissionError("o7_memory_and_reserve required")
        if not self.o8_responsiveness_and_ram.strip():
            raise PermissionError("o8_responsiveness_and_ram required")
        o7 = PreflightField(
            "O7_memory_and_reserve", "confirmed", self.o7_memory_and_reserve
        )
        o8 = PreflightField(
            "O8_responsiveness_and_ram", "confirmed", self.o8_responsiveness_and_ram
        )
        # Reuse affirmative patterns without inventing thresholds.
        _, o7_pat = _FIELD_SPEC["O7_memory_and_reserve"]
        _, o8_pat = _FIELD_SPEC["O8_responsiveness_and_ram"]
        assert o7_pat is not None and o8_pat is not None
        if _NEGATIVE.search(o7.value) or not o7_pat.search(o7.value):
            raise PermissionError("session O7 refresh lacks required affirmative form")
        if _NEGATIVE.search(o8.value) or not o8_pat.search(o8.value):
            raise PermissionError("session O8 refresh lacks required affirmative form")

    def contract_digest(self) -> str:
        payload = {
            "o7_memory_and_reserve": self.o7_memory_and_reserve,
            "o8_responsiveness_and_ram": self.o8_responsiveness_and_ram,
            "continued_supervision": self.continued_supervision,
            "no_competing_clients": self.no_competing_clients,
            "stable_conditions_unchanged": self.stable_conditions_unchanged,
            "o5_daemon_tls_uncertainty_accepted": self.o5_daemon_tls_uncertainty_accepted,
            "recorded_at_utc": self.recorded_at_utc,
        }
        blob = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(blob).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {
            "o7_memory_and_reserve": self.o7_memory_and_reserve,
            "o8_responsiveness_and_ram": self.o8_responsiveness_and_ram,
            "continued_supervision": self.continued_supervision,
            "no_competing_clients": self.no_competing_clients,
            "stable_conditions_unchanged": self.stable_conditions_unchanged,
            "o5_daemon_tls_uncertainty_accepted": self.o5_daemon_tls_uncertainty_accepted,
            "recorded_at_utc": self.recorded_at_utc,
            "contract_digest": self.contract_digest(),
            "epistemic_label": "operator-confirmed-session-refresh",
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "SessionVolatileRefresh":
        if not isinstance(data, Mapping):
            raise PermissionError("volatile refresh must be a mapping")
        refresh = cls(
            o7_memory_and_reserve=str(data.get("o7_memory_and_reserve") or ""),
            o8_responsiveness_and_ram=str(data.get("o8_responsiveness_and_ram") or ""),
            continued_supervision=data.get("continued_supervision"),  # type: ignore[arg-type]
            no_competing_clients=data.get("no_competing_clients"),  # type: ignore[arg-type]
            stable_conditions_unchanged=data.get("stable_conditions_unchanged"),  # type: ignore[arg-type]
            o5_daemon_tls_uncertainty_accepted=data.get(
                "o5_daemon_tls_uncertainty_accepted"
            ),  # type: ignore[arg-type]
            recorded_at_utc=str(data.get("recorded_at_utc") or ""),
        )
        stored = data.get("contract_digest")
        if stored is not None and stored != refresh.contract_digest():
            raise PermissionError(
                "persisted volatile refresh contract_digest mismatch "
                "(record contents altered)"
            )
        return refresh


def volatile_refresh_path(authoritative_root: Path, session_id: str) -> Path:
    """Durable path for the session-bound SessionVolatileRefresh record."""
    return (
        Path(authoritative_root).resolve()
        / "auth_volatile"
        / f"{session_id}.refresh.json"
    )


def persist_session_volatile_refresh(
    *,
    authoritative_root: Path,
    session_id: str,
    refresh: SessionVolatileRefresh,
) -> Path:
    """Persist the actual SessionVolatileRefresh (digest alone is insufficient)."""
    if not isinstance(session_id, str) or not session_id.strip():
        raise PermissionError("session_id required for volatile refresh persistence")
    path = volatile_refresh_path(authoritative_root, session_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise PermissionError(
            f"volatile refresh for session {session_id!r} already persisted"
        )
    atomic_write_json(path, refresh.to_dict())
    return path


def load_session_volatile_refresh(
    *,
    authoritative_root: Path,
    session_id: str,
) -> SessionVolatileRefresh:
    """Load and validate the persisted SessionVolatileRefresh record."""
    path = volatile_refresh_path(authoritative_root, session_id)
    if not path.is_file():
        raise PermissionError(
            f"no durable SessionVolatileRefresh for session {session_id!r}; "
            "a non-empty digest alone is insufficient"
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise PermissionError(f"volatile refresh unreadable: {e}") from e
    if not isinstance(data, dict):
        raise PermissionError("volatile refresh must be a JSON object")
    return SessionVolatileRefresh.from_dict(data)


def validate_session_volatile_refresh_for_authorisation(
    refresh: SessionVolatileRefresh,
    *,
    authorisation_volatile_digest: str,
    o5_daemon_tls_uncertainty_accepted: bool,
) -> None:
    """Verify refresh contents and digest against the authorised session contract."""
    if refresh.contract_digest() != authorisation_volatile_digest:
        raise PermissionError(
            "SessionVolatileRefresh digest mismatch vs authorised session"
        )
    if o5_daemon_tls_uncertainty_accepted is not True:
        raise PermissionError(
            "authorisation o5_daemon_tls_uncertainty_accepted must be Boolean True"
        )
    if refresh.o5_daemon_tls_uncertainty_accepted is not True:
        raise PermissionError(
            "SessionVolatileRefresh o5_daemon_tls_uncertainty_accepted must be True"
        )


@dataclass(frozen=True)
class BootstrapPreTelemetryRecord:
    """Pre-baseline uncertainty for unattended bounded bootstrap discovery.

    Does **not** require current console memory/responsiveness observations.
    Historical preflight timestamps may be referenced but are not current.
    Current telemetry is obtained by the authorised ``amiga_baseline``.
    """

    historical_preflight_record_id: str
    historical_o7_observed_at_utc: str
    historical_o8_observed_at_utc: str
    unattended_bootstrap_accepted: bool
    no_competing_clients_policy: bool
    residual_host_egress_accepted_for_bootstrap: bool
    o5_daemon_tls_uncertainty_accepted: bool
    limited_resource_effects_acknowledged: bool
    physical_recovery_known_available: bool
    recorded_at_utc: str = ""
    current_memory_telemetry: str = "deferred_to_amiga_baseline"
    current_responsiveness_telemetry: str = "deferred_to_amiga_baseline"

    def __post_init__(self) -> None:
        for name in (
            "unattended_bootstrap_accepted",
            "no_competing_clients_policy",
            "residual_host_egress_accepted_for_bootstrap",
            "o5_daemon_tls_uncertainty_accepted",
            "limited_resource_effects_acknowledged",
            "physical_recovery_known_available",
        ):
            if getattr(self, name) is not True:
                raise PermissionError(f"{name} must be Boolean True (strict)")
        if self.current_memory_telemetry != "deferred_to_amiga_baseline":
            raise PermissionError(
                "bootstrap current_memory_telemetry must be deferred_to_amiga_baseline"
            )
        if self.current_responsiveness_telemetry != "deferred_to_amiga_baseline":
            raise PermissionError(
                "bootstrap current_responsiveness_telemetry must be "
                "deferred_to_amiga_baseline"
            )
        if not self.historical_preflight_record_id.strip():
            raise PermissionError("historical_preflight_record_id required")

    def _digest_payload(self) -> dict[str, Any]:
        return {
            "historical_preflight_record_id": self.historical_preflight_record_id,
            "historical_o7_observed_at_utc": self.historical_o7_observed_at_utc,
            "historical_o8_observed_at_utc": self.historical_o8_observed_at_utc,
            "current_memory_telemetry": self.current_memory_telemetry,
            "current_responsiveness_telemetry": self.current_responsiveness_telemetry,
            "unattended_bootstrap_accepted": self.unattended_bootstrap_accepted,
            "no_competing_clients_policy": self.no_competing_clients_policy,
            "residual_host_egress_accepted_for_bootstrap": (
                self.residual_host_egress_accepted_for_bootstrap
            ),
            "o5_daemon_tls_uncertainty_accepted": (
                self.o5_daemon_tls_uncertainty_accepted
            ),
            "limited_resource_effects_acknowledged": (
                self.limited_resource_effects_acknowledged
            ),
            "physical_recovery_known_available": self.physical_recovery_known_available,
            "recorded_at_utc": self.recorded_at_utc,
        }

    def contract_digest(self) -> str:
        blob = json.dumps(
            self._digest_payload(), sort_keys=True, separators=(",", ":")
        ).encode()
        return hashlib.sha256(blob).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        payload = self._digest_payload()
        payload["contract_digest"] = self.contract_digest()
        payload["epistemic_label"] = "bootstrap-pre-telemetry-uncertainty"
        return payload

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "BootstrapPreTelemetryRecord":
        if not isinstance(data, Mapping):
            raise PermissionError("bootstrap pre-telemetry must be a mapping")
        record = cls(
            historical_preflight_record_id=str(
                data.get("historical_preflight_record_id") or ""
            ),
            historical_o7_observed_at_utc=str(
                data.get("historical_o7_observed_at_utc") or ""
            ),
            historical_o8_observed_at_utc=str(
                data.get("historical_o8_observed_at_utc") or ""
            ),
            unattended_bootstrap_accepted=data.get("unattended_bootstrap_accepted"),  # type: ignore[arg-type]
            no_competing_clients_policy=data.get("no_competing_clients_policy"),  # type: ignore[arg-type]
            residual_host_egress_accepted_for_bootstrap=data.get(
                "residual_host_egress_accepted_for_bootstrap"
            ),  # type: ignore[arg-type]
            o5_daemon_tls_uncertainty_accepted=data.get(
                "o5_daemon_tls_uncertainty_accepted"
            ),  # type: ignore[arg-type]
            limited_resource_effects_acknowledged=data.get(
                "limited_resource_effects_acknowledged"
            ),  # type: ignore[arg-type]
            physical_recovery_known_available=data.get(
                "physical_recovery_known_available"
            ),  # type: ignore[arg-type]
            recorded_at_utc=str(data.get("recorded_at_utc") or ""),
            current_memory_telemetry=str(
                data.get("current_memory_telemetry") or "deferred_to_amiga_baseline"
            ),
            current_responsiveness_telemetry=str(
                data.get("current_responsiveness_telemetry")
                or "deferred_to_amiga_baseline"
            ),
        )
        stored = data.get("contract_digest")
        if stored is not None and stored != record.contract_digest():
            raise PermissionError(
                "persisted bootstrap pre-telemetry contract_digest mismatch"
            )
        return record


def bootstrap_pre_telemetry_path(authoritative_root: Path, session_id: str) -> Path:
    return (
        Path(authoritative_root).resolve()
        / "auth_volatile"
        / f"{session_id}.bootstrap.json"
    )


def persist_bootstrap_pre_telemetry(
    *,
    authoritative_root: Path,
    session_id: str,
    record: BootstrapPreTelemetryRecord,
) -> Path:
    if not isinstance(session_id, str) or not session_id.strip():
        raise PermissionError("session_id required for bootstrap pre-telemetry")
    path = bootstrap_pre_telemetry_path(authoritative_root, session_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise PermissionError(
            f"bootstrap pre-telemetry for session {session_id!r} already persisted"
        )
    atomic_write_json(path, record.to_dict())
    return path


def load_bootstrap_pre_telemetry(
    *,
    authoritative_root: Path,
    session_id: str,
) -> BootstrapPreTelemetryRecord:
    path = bootstrap_pre_telemetry_path(authoritative_root, session_id)
    if not path.is_file():
        raise PermissionError(
            f"no durable BootstrapPreTelemetryRecord for session {session_id!r}"
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise PermissionError(f"bootstrap pre-telemetry unreadable: {e}") from e
    if not isinstance(data, dict):
        raise PermissionError("bootstrap pre-telemetry must be a JSON object")
    return BootstrapPreTelemetryRecord.from_dict(data)


def validate_bootstrap_pre_telemetry_for_authorisation(
    record: BootstrapPreTelemetryRecord,
    *,
    authorisation_volatile_digest: str,
) -> None:
    if record.contract_digest() != authorisation_volatile_digest:
        raise PermissionError(
            "BootstrapPreTelemetryRecord digest mismatch vs authorised session"
        )


@dataclass(frozen=True)
class ReadonlyDiscoveryPreEvidence:
    """Pre-operation evidence for autonomous Stage 2 read-only discovery.

    References retained Observed baseline evidence and its actual timestamps.
    Does **not** require fresh manual O7/O8 console telemetry or another
    bootstrap ``amiga_baseline``. Does **not** invent current freshness.
    """

    retained_observed_baseline_run_id: str
    retained_baseline_observed_at_utc: str
    retained_baseline_provenance_tier: str
    retained_baseline_evidence_ref: str
    unattended_readonly_discovery_accepted: bool
    no_competing_clients_policy: bool
    residual_host_egress_accepted_for_readonly_discovery: bool
    o5_daemon_tls_uncertainty_accepted: bool
    limited_resource_effects_acknowledged: bool
    physical_recovery_known_available: bool
    no_fresh_console_telemetry_required: bool
    no_rebootstrap_required: bool
    recorded_at_utc: str = ""

    def __post_init__(self) -> None:
        for name in (
            "unattended_readonly_discovery_accepted",
            "no_competing_clients_policy",
            "residual_host_egress_accepted_for_readonly_discovery",
            "o5_daemon_tls_uncertainty_accepted",
            "limited_resource_effects_acknowledged",
            "physical_recovery_known_available",
            "no_fresh_console_telemetry_required",
            "no_rebootstrap_required",
        ):
            if getattr(self, name) is not True:
                raise PermissionError(f"{name} must be Boolean True (strict)")
        if self.retained_baseline_provenance_tier != "observed":
            raise PermissionError(
                "readonly discovery pre-evidence requires retained baseline "
                "provenance_tier='observed'"
            )
        if not self.retained_observed_baseline_run_id.strip():
            raise PermissionError("retained_observed_baseline_run_id required")
        if not self.retained_baseline_observed_at_utc.strip():
            raise PermissionError("retained_baseline_observed_at_utc required")
        if not self.retained_baseline_evidence_ref.strip():
            raise PermissionError("retained_baseline_evidence_ref required")
        if self.no_fresh_console_telemetry_required is not True:
            raise PermissionError("no_fresh_console_telemetry_required must be True")
        if self.no_rebootstrap_required is not True:
            raise PermissionError("no_rebootstrap_required must be True")

    def _digest_payload(self) -> dict[str, Any]:
        return {
            "retained_observed_baseline_run_id": self.retained_observed_baseline_run_id,
            "retained_baseline_observed_at_utc": self.retained_baseline_observed_at_utc,
            "retained_baseline_provenance_tier": self.retained_baseline_provenance_tier,
            "retained_baseline_evidence_ref": self.retained_baseline_evidence_ref,
            "unattended_readonly_discovery_accepted": (
                self.unattended_readonly_discovery_accepted
            ),
            "no_competing_clients_policy": self.no_competing_clients_policy,
            "residual_host_egress_accepted_for_readonly_discovery": (
                self.residual_host_egress_accepted_for_readonly_discovery
            ),
            "o5_daemon_tls_uncertainty_accepted": (
                self.o5_daemon_tls_uncertainty_accepted
            ),
            "limited_resource_effects_acknowledged": (
                self.limited_resource_effects_acknowledged
            ),
            "physical_recovery_known_available": self.physical_recovery_known_available,
            "no_fresh_console_telemetry_required": (
                self.no_fresh_console_telemetry_required
            ),
            "no_rebootstrap_required": self.no_rebootstrap_required,
            "recorded_at_utc": self.recorded_at_utc,
        }

    def contract_digest(self) -> str:
        blob = json.dumps(
            self._digest_payload(), sort_keys=True, separators=(",", ":")
        ).encode()
        return hashlib.sha256(blob).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        payload = self._digest_payload()
        payload["contract_digest"] = self.contract_digest()
        payload["epistemic_label"] = (
            "readonly-discovery-retained-observed-baseline-reference"
        )
        return payload

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ReadonlyDiscoveryPreEvidence":
        if not isinstance(data, Mapping):
            raise PermissionError("readonly discovery pre-evidence must be a mapping")
        record = cls(
            retained_observed_baseline_run_id=str(
                data.get("retained_observed_baseline_run_id") or ""
            ),
            retained_baseline_observed_at_utc=str(
                data.get("retained_baseline_observed_at_utc") or ""
            ),
            retained_baseline_provenance_tier=str(
                data.get("retained_baseline_provenance_tier") or ""
            ),
            retained_baseline_evidence_ref=str(
                data.get("retained_baseline_evidence_ref") or ""
            ),
            unattended_readonly_discovery_accepted=data.get(
                "unattended_readonly_discovery_accepted"
            ),  # type: ignore[arg-type]
            no_competing_clients_policy=data.get("no_competing_clients_policy"),  # type: ignore[arg-type]
            residual_host_egress_accepted_for_readonly_discovery=data.get(
                "residual_host_egress_accepted_for_readonly_discovery"
            ),  # type: ignore[arg-type]
            o5_daemon_tls_uncertainty_accepted=data.get(
                "o5_daemon_tls_uncertainty_accepted"
            ),  # type: ignore[arg-type]
            limited_resource_effects_acknowledged=data.get(
                "limited_resource_effects_acknowledged"
            ),  # type: ignore[arg-type]
            physical_recovery_known_available=data.get(
                "physical_recovery_known_available"
            ),  # type: ignore[arg-type]
            no_fresh_console_telemetry_required=data.get(
                "no_fresh_console_telemetry_required"
            ),  # type: ignore[arg-type]
            no_rebootstrap_required=data.get("no_rebootstrap_required"),  # type: ignore[arg-type]
            recorded_at_utc=str(data.get("recorded_at_utc") or ""),
        )
        stored = data.get("contract_digest")
        if stored is not None and stored != record.contract_digest():
            raise PermissionError(
                "persisted readonly discovery pre-evidence contract_digest mismatch"
            )
        return record


def readonly_discovery_pre_evidence_path(
    authoritative_root: Path, session_id: str
) -> Path:
    return (
        Path(authoritative_root).resolve()
        / "auth_volatile"
        / f"{session_id}.readonly_discovery.json"
    )


def persist_readonly_discovery_pre_evidence(
    *,
    authoritative_root: Path,
    session_id: str,
    record: ReadonlyDiscoveryPreEvidence,
) -> Path:
    if not isinstance(session_id, str) or not session_id.strip():
        raise PermissionError("session_id required for readonly discovery pre-evidence")
    path = readonly_discovery_pre_evidence_path(authoritative_root, session_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise PermissionError(
            f"readonly discovery pre-evidence for session {session_id!r} "
            "already persisted"
        )
    atomic_write_json(path, record.to_dict())
    return path


def load_readonly_discovery_pre_evidence(
    *,
    authoritative_root: Path,
    session_id: str,
) -> ReadonlyDiscoveryPreEvidence:
    path = readonly_discovery_pre_evidence_path(authoritative_root, session_id)
    if not path.is_file():
        raise PermissionError(
            f"no durable ReadonlyDiscoveryPreEvidence for session {session_id!r}"
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise PermissionError(
            f"readonly discovery pre-evidence unreadable: {e}"
        ) from e
    if not isinstance(data, dict):
        raise PermissionError("readonly discovery pre-evidence must be a JSON object")
    return ReadonlyDiscoveryPreEvidence.from_dict(data)


def _resolve_retained_baseline_path(
    *,
    authoritative_root: Path,
    evidence_ref: str,
) -> Path:
    """Resolve a retained baseline evidence ref under the authoritative root."""
    if not isinstance(evidence_ref, str) or not evidence_ref.strip():
        raise PermissionError("retained_baseline_evidence_ref required")
    ref = evidence_ref.strip().replace("\\", "/")
    if ref.startswith("/") or Path(ref).is_absolute():
        raise PermissionError(
            "retained_baseline_evidence_ref must be relative to authoritative root"
        )
    parts = Path(ref).parts
    if ".." in parts or parts[:1] == ("",):
        raise PermissionError(
            "retained_baseline_evidence_ref must not escape authoritative root"
        )
    root = Path(authoritative_root).resolve()
    path = (root / ref).resolve()
    try:
        path.relative_to(root)
    except ValueError as e:
        raise PermissionError(
            "retained_baseline_evidence_ref escapes authoritative root"
        ) from e
    if path.name != "baseline_result.json":
        raise PermissionError(
            "retained baseline evidence must be baseline_result.json "
            f"(got {path.name!r})"
        )
    if not path.is_file():
        raise PermissionError(
            f"retained Observed baseline evidence missing at {ref!r}"
        )
    return path


def validate_readonly_discovery_pre_evidence_for_authorisation(
    record: ReadonlyDiscoveryPreEvidence,
    *,
    authorisation_volatile_digest: str,
    authoritative_root: Path,
    authorisation: Any,
) -> None:
    """Validate the reference digest **and** underlying retained baseline evidence.

    Resolves ``retained_baseline_evidence_ref`` under the authoritative root and
    checks run/session/result/disposition associations, Observed physical
    provenance, successful baseline collection, target/registration match, and
    observation timestamp equality. Does not invent freshness or rewrite history.
    """
    if record.contract_digest() != authorisation_volatile_digest:
        raise PermissionError(
            "ReadonlyDiscoveryPreEvidence digest mismatch vs authorised session"
        )

    from atestframework.adapt.amigent.baseline_map import (
        ADMITTED_PHYSICAL_OBSERVATION_SOURCES,
        resolve_baseline_provenance_tier,
    )
    from atestframework.adapt.amigent.physical_authorisation import (
        registration_contract_digest,
    )
    from atestframework.adapt.amigent.physical_registration import (
        PhysicalRegistrationStore,
    )
    from atestframework.capability.classification import CapabilityTier
    from atestframework.results.types import InfrastructureOutcome

    root = Path(authoritative_root).resolve()
    baseline_path = _resolve_retained_baseline_path(
        authoritative_root=root,
        evidence_ref=record.retained_baseline_evidence_ref,
    )
    try:
        payload = json.loads(baseline_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise PermissionError(
            f"retained baseline_result.json unreadable: {e}"
        ) from e
    if not isinstance(payload, dict):
        raise PermissionError("retained baseline_result.json must be a JSON object")

    if payload.get("run_id") != record.retained_observed_baseline_run_id:
        raise PermissionError(
            "retained baseline run_id mismatch vs ReadonlyDiscoveryPreEvidence"
        )
    if payload.get("framework_target_id") != authorisation.framework_target_id:
        raise PermissionError(
            "retained baseline framework_target_id mismatch vs authorisation"
        )
    session_id = payload.get("session_id")
    if not isinstance(session_id, str) or not session_id.strip():
        raise PermissionError("retained baseline_result.json missing session_id")
    # Evidence path must stay under sessions/<session_id>/evidence/.
    expected_rel = Path("sessions") / session_id / "evidence" / "baseline_result.json"
    try:
        actual_rel = baseline_path.relative_to(root)
    except ValueError as e:
        raise PermissionError(
            "retained baseline path not under authoritative root"
        ) from e
    if actual_rel != expected_rel and actual_rel.as_posix() != expected_rel.as_posix():
        raise PermissionError(
            "retained baseline evidence path does not match session association "
            f"(expected {expected_rel.as_posix()!r}, got {actual_rel.as_posix()!r})"
        )

    observed_at = payload.get("observed_at_utc")
    if observed_at != record.retained_baseline_observed_at_utc:
        raise PermissionError(
            "retained baseline observed_at_utc mismatch vs "
            "ReadonlyDiscoveryPreEvidence timestamp"
        )

    baseline_obj = payload.get("baseline")
    if not isinstance(baseline_obj, dict):
        raise PermissionError(
            "retained baseline_result.json missing baseline outcome payload"
        )
    tier = baseline_obj.get("provenance_tier", payload.get("provenance_tier"))
    source = baseline_obj.get("provenance_source", payload.get("provenance_source"))
    if tier != "observed":
        raise PermissionError(
            "retained baseline provenance_tier must be 'observed'; "
            f"got {tier!r}"
        )
    if tier != record.retained_baseline_provenance_tier:
        raise PermissionError(
            "retained baseline provenance_tier mismatch vs "
            "ReadonlyDiscoveryPreEvidence"
        )
    if not isinstance(source, str) or not source.strip():
        raise PermissionError(
            "retained baseline provenance_source required for Observed validation"
        )
    if source not in ADMITTED_PHYSICAL_OBSERVATION_SOURCES:
        raise PermissionError(
            "retained baseline provenance_source is not an admitted physical "
            f"observation path: {source!r}"
        )
    # Reuse baseline mapping gate (caller Observed cannot promote simulated).
    resolve_baseline_provenance_tier(
        provenance_tier=CapabilityTier.OBSERVED,
        provenance_source=source,
    )

    # Associated run result under the authoritative disposition store.
    result_path = root / "runs" / record.retained_observed_baseline_run_id / "result.json"
    if not result_path.is_file():
        raise PermissionError(
            "retained baseline run result.json missing under authoritative store"
        )
    try:
        result = json.loads(result_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise PermissionError(f"retained baseline result.json unreadable: {e}") from e
    if not isinstance(result, dict):
        raise PermissionError("retained baseline result.json must be a JSON object")
    if result.get("run_id") != record.retained_observed_baseline_run_id:
        raise PermissionError("retained baseline result.json run_id mismatch")
    if result.get("target_id") != authorisation.framework_target_id:
        raise PermissionError(
            "retained baseline result.json target_id mismatch vs authorisation"
        )
    if result.get("tainted") is True:
        raise PermissionError("retained baseline run result is tainted")
    if result.get("infrastructure") != InfrastructureOutcome.COMPLETED.value:
        raise PermissionError(
            "retained baseline run infrastructure must be COMPLETED; "
            f"got {result.get('infrastructure')!r}"
        )

    # Session final disposition — successful collection, not verified operational.
    final_path = baseline_path.parent / "final_disposition.json"
    if not final_path.is_file():
        raise PermissionError(
            "retained baseline final_disposition.json missing beside baseline_result"
        )
    try:
        final = json.loads(final_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise PermissionError(
            f"retained baseline final_disposition.json unreadable: {e}"
        ) from e
    if not isinstance(final, dict):
        raise PermissionError("retained baseline final_disposition.json must be an object")
    if final.get("run_id") != record.retained_observed_baseline_run_id:
        raise PermissionError("retained baseline final_disposition run_id mismatch")
    if final.get("session_id") != session_id:
        raise PermissionError("retained baseline final_disposition session_id mismatch")
    if final.get("framework_target_id") != authorisation.framework_target_id:
        raise PermissionError(
            "retained baseline final_disposition framework_target_id mismatch"
        )
    if final.get("successful_baseline_collection") is not True:
        raise PermissionError(
            "retained baseline final_disposition did not record successful "
            "baseline collection"
        )
    if final.get("is_verified_operational_baseline") is True:
        # Epistemic honesty: collection success must not be treated as verified
        # operational baseline; refuse inconsistent retained records.
        raise PermissionError(
            "retained baseline final_disposition claims verified operational "
            "baseline; refusing inconsistent historical record"
        )

    # Registration association with the intended physical target.
    try:
        registered = PhysicalRegistrationStore(root).load(
            authorisation.framework_target_id
        )
    except FileNotFoundError as e:
        raise PermissionError(
            "retained baseline target has no durable registration under "
            "authoritative root"
        ) from e
    binding = registered.binding
    if binding.framework_target_id != authorisation.framework_target_id:
        raise PermissionError("registration framework_target_id mismatch")
    if binding.amigent_roster_id != authorisation.amigent_roster_id:
        raise PermissionError("registration amigent_roster_id mismatch vs authorisation")
    if binding.machine_selector != authorisation.machine_selector:
        raise PermissionError("registration machine_selector mismatch vs authorisation")
    if binding.network_endpoint != authorisation.network_endpoint:
        raise PermissionError("registration network_endpoint mismatch vs authorisation")
    if binding.tls_peer_identity != authorisation.tls_certificate_fingerprint:
        raise PermissionError(
            "registration tls_peer_identity mismatch vs authorisation pin"
        )
    if registration_contract_digest(binding) != authorisation.registration_contract_digest:
        raise PermissionError(
            "registration_contract_digest mismatch vs authorisation"
        )


def build_operator_preflight_from_console_package(
    *,
    framework_target_id: str,
    record_id: str,
    o1_session_header: str,
    o2_environment: str,
    o3_os_identity: str,
    o6_host_runtime: str,
    o7_memory_and_reserve: str,
    o8_responsiveness_and_ram: str,
    o9_physical_recovery: str,
    o10_binding: str,
    o11_package_seal: str,
    no_concurrent_amigents_confirmed: bool,
    o4_notes: str = "baseline-only; EXEC remains blocked",
    o5_notes: str = (
        "baseline-only; daemon TLS/identity unknown until authorised observation"
    ),
    notes: tuple[str, ...] = (),
) -> OperatorPreflightRecord:
    """Build a non-fictional preflight from operator-confirmed console records.

    Does not invent freshness. Volatile O7/O8 values are recorded as supplied;
    callers must refresh them immediately before any eventual authorised session.
    """
    fields = (
        PreflightField("O1_session_header", "confirmed", o1_session_header),
        PreflightField("O2_environment", "confirmed", o2_environment),
        PreflightField("O3_os_identity", "confirmed", o3_os_identity),
        PreflightField("O4_T_assign", "unavailable", "", notes=o4_notes),
        PreflightField("O5_daemon_flags", "unavailable", "", notes=o5_notes),
        PreflightField("O6_host_runtime", "confirmed", o6_host_runtime),
        PreflightField(
            "O7_memory_and_reserve",
            "confirmed",
            o7_memory_and_reserve,
            notes="operator-confirmed; volatile — refresh before eventual session",
        ),
        PreflightField(
            "O8_responsiveness_and_ram",
            "confirmed",
            o8_responsiveness_and_ram,
            notes="operator-confirmed; volatile — refresh before eventual session",
        ),
        PreflightField("O9_physical_recovery", "confirmed", o9_physical_recovery),
        PreflightField("O10_binding", "confirmed", o10_binding),
        PreflightField("O11_package_seal", "confirmed", o11_package_seal),
    )
    record = OperatorPreflightRecord(
        record_id=record_id,
        framework_target_id=framework_target_id,
        fields=fields,
        no_concurrent_amigents_confirmed=no_concurrent_amigents_confirmed,
        fictional=False,
        notes=notes
        + (
            "operator-confirmed console package; not framework Observed telemetry",
            "volatile fields: " + ", ".join(VOLATILE_PREFLIGHT_FIELDS),
        ),
    )
    record.assert_admissible()
    return record


__all__ = [
    "BASELINE_RESOURCE_EFFECTS",
    "REQUIRED_FIELD_NAMES",
    "VOLATILE_PREFLIGHT_FIELDS",
    "BootstrapPreTelemetryRecord",
    "OperatorPreflightRecord",
    "PreflightField",
    "ReadonlyDiscoveryPreEvidence",
    "SessionVolatileRefresh",
    "bootstrap_pre_telemetry_path",
    "build_operator_preflight_from_console_package",
    "fictional_complete_preflight",
    "load_bootstrap_pre_telemetry",
    "load_readonly_discovery_pre_evidence",
    "load_session_volatile_refresh",
    "persist_bootstrap_pre_telemetry",
    "persist_readonly_discovery_pre_evidence",
    "persist_session_volatile_refresh",
    "readonly_discovery_pre_evidence_path",
    "validate_bootstrap_pre_telemetry_for_authorisation",
    "validate_readonly_discovery_pre_evidence_for_authorisation",
    "validate_session_volatile_refresh_for_authorisation",
    "volatile_refresh_path",
]
