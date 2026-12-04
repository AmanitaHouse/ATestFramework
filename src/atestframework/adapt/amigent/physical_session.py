"""Physical Stage 2 session layout and disposition policy (preparation).

Defines how an authoritative per-target disposition store relates to
session-specific evidence directories. Does **not** enable physical admission
or launch providers.

A fresh evidence directory must never bypass prior taint, UNKNOWN disposition,
incomplete execution, or unresolved exclusion on the authoritative store.
Manually clearing a stale lock is **not** sufficient recovery.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from atestframework.adapt.paths import validate_target_id
from atestframework.disposition.store import DispositionStore, TargetDisposition


@dataclass(frozen=True)
class PhysicalSessionLayout:
    """Authoritative disposition root + nested session evidence paths."""

    authoritative_root: Path
    framework_target_id: str
    session_id: str

    def __post_init__(self) -> None:
        validate_target_id(self.framework_target_id)
        if not self.session_id.strip():
            raise ValueError("session_id must be non-empty")
        object.__setattr__(self, "authoritative_root", Path(self.authoritative_root))

    @property
    def disposition_store_root(self) -> Path:
        return self.authoritative_root

    @property
    def session_dir(self) -> Path:
        return self.authoritative_root / "sessions" / self.session_id

    @property
    def evidence_dir(self) -> Path:
        return self.session_dir / "evidence"

    def to_dict(self) -> dict[str, Any]:
        return {
            "authoritative_root": str(self.authoritative_root),
            "framework_target_id": self.framework_target_id,
            "session_id": self.session_id,
            "session_dir": str(self.session_dir),
            "evidence_dir": str(self.evidence_dir),
            "physical_admission_enabled": False,
            "policy": {
                "fresh_session_dir_does_not_bypass_disposition": True,
                "manual_lock_clear_is_not_recovery": True,
                "no_concurrent_target_operations": True,
            },
        }


def open_authoritative_store(layout: PhysicalSessionLayout) -> DispositionStore:
    """Open the durable disposition store for the physical target identity."""
    layout.authoritative_root.mkdir(parents=True, exist_ok=True)
    return DispositionStore(layout.disposition_store_root)


def inspect_before_session(
    store: DispositionStore, framework_target_id: str
) -> tuple[bool, str, dict[str, Any]]:
    """Inspect existing disposition before starting a physical session.

    Returns (admissible, reason, snapshot). Callers must refuse a new session
    when not admissible. Creating a new session evidence directory does not
    change this result.
    """
    target_id = validate_target_id(framework_target_id)
    ok, reason = store.is_admissible(target_id)
    rec = store.load_target(target_id)
    holder = store.marker_holder_state(target_id)
    snapshot = {
        "admissible": ok,
        "reason": reason,
        "disposition": rec.disposition.value,
        "disposition_reason": rec.reason,
        "exclusion_holder": holder,
    }
    return ok, reason, snapshot


def refuse_fresh_dir_bypass(
    *,
    authoritative_store: DispositionStore,
    framework_target_id: str,
    proposed_fresh_root: Path | None,
) -> None:
    """Refuse using a fresh state directory to bypass authoritative disposition."""
    ok, reason, snap = inspect_before_session(authoritative_store, framework_target_id)
    if proposed_fresh_root is not None:
        auth = authoritative_store.root.resolve()
        prop = Path(proposed_fresh_root).resolve()
        if prop != auth and not ok:
            raise PermissionError(
                "refusing fresh state directory that would bypass authoritative "
                f"disposition for {framework_target_id!r}: {reason}; snapshot={snap}"
            )
    if not ok:
        raise PermissionError(
            "physical session refused by authoritative disposition: "
            f"{reason}; unresolved exclusion requires the established recovery "
            "and verification procedure (manual lock clear is not sufficient); "
            f"snapshot={snap}"
        )


def session_evidence_paths(
    layout: PhysicalSessionLayout,
    *,
    require_existing_session_dir: bool = False,
) -> dict[str, str]:
    """Create evidence paths under the session directory.

    When ``require_existing_session_dir`` is True (durable admission claim),
    refuse silent creation/reuse of a missing session directory.
    """
    if require_existing_session_dir:
        if not layout.session_dir.is_dir():
            raise PermissionError(
                f"session directory {layout.session_dir} missing; "
                "durable authorisation claim must create it exclusively first"
            )
    else:
        layout.session_dir.mkdir(parents=True, exist_ok=True)
    layout.evidence_dir.mkdir(parents=True, exist_ok=True)
    return {
        "session_dir": str(layout.session_dir),
        "evidence_dir": str(layout.evidence_dir),
        "note": (
            "session evidence is subordinate to the authoritative disposition "
            "store; it does not replace taint/UNKNOWN/incomplete/exclusion state"
        ),
    }


__all__ = [
    "PhysicalSessionLayout",
    "TargetDisposition",
    "inspect_before_session",
    "open_authoritative_store",
    "refuse_fresh_dir_bypass",
    "session_evidence_paths",
]
