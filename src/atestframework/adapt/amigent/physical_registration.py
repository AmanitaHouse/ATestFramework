"""Persistent physical target registration under the authoritative disposition root.

Registration changes must not silently create a new identity that bypasses
unresolved disposition. Session paths cannot escape the authoritative root.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from atestframework.adapt.amigent.physical_binding import PhysicalTargetBinding
from atestframework.adapt.amigent.physical_session import (
    PhysicalSessionLayout,
    inspect_before_session,
    refuse_fresh_dir_bypass,
    session_evidence_paths,
)
from atestframework.adapt.paths import validate_target_id
from atestframework.disposition.store import DispositionStore
from atestframework.persist import atomic_write_json

SAFE_SESSION = __import__("re").compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def validate_session_id(session_id: str) -> str:
    if not isinstance(session_id, str) or not SAFE_SESSION.match(session_id):
        raise ValueError(f"invalid session_id {session_id!r}")
    return session_id


@dataclass(frozen=True)
class RegisteredPhysicalTarget:
    binding: PhysicalTargetBinding
    authoritative_root: Path

    def to_dict(self) -> dict[str, Any]:
        return {
            "binding": self.binding.to_dict(),
            "authoritative_root": str(self.authoritative_root),
        }


class PhysicalRegistrationStore:
    """One registration file per framework target under the authoritative root."""

    def __init__(self, authoritative_root: Path) -> None:
        self.root = Path(authoritative_root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self._reg_dir = self.root / "registration"
        self._reg_dir.mkdir(parents=True, exist_ok=True)

    def _path(self, framework_target_id: str) -> Path:
        tid = validate_target_id(framework_target_id)
        return self._reg_dir / f"{tid}.json"

    def _iter_registrations(self) -> list[RegisteredPhysicalTarget]:
        found: list[RegisteredPhysicalTarget] = []
        for path in sorted(self._reg_dir.glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            binding = PhysicalTargetBinding(
                framework_target_id=data["framework_target_id"],
                amigent_roster_id=data["amigent_roster_id"],
                machine_selector=data["machine_selector"],
                network_endpoint=data["network_endpoint"],
                tls_peer_identity=data["tls_peer_identity"],
                operator_hardware_identity=data["operator_hardware_identity"],
                status=data.get("status", "draft"),
                notes=tuple(data.get("notes") or ()),
            )
            found.append(
                RegisteredPhysicalTarget(binding=binding, authoritative_root=self.root)
            )
        return found

    def register(self, binding: PhysicalTargetBinding) -> RegisteredPhysicalTarget:
        binding.assert_not_roster_only_hardware_claim()
        store = DispositionStore(self.root)
        ok, reason, snap = inspect_before_session(store, binding.framework_target_id)
        path = self._path(binding.framework_target_id)
        if path.exists():
            existing = self.load(binding.framework_target_id)
            # Identity-changing re-registration refused while disposition blocks.
            if not ok:
                if (
                    existing.binding.amigent_roster_id != binding.amigent_roster_id
                    or existing.binding.network_endpoint != binding.network_endpoint
                    or existing.binding.tls_peer_identity != binding.tls_peer_identity
                    or existing.binding.operator_hardware_identity
                    != binding.operator_hardware_identity
                ):
                    raise PermissionError(
                        "refusing registration identity change that would bypass "
                        f"unresolved disposition: {reason}; snapshot={snap}"
                    )
        # Same physical hardware must not acquire an alternate framework identity
        # that bypasses unresolved disposition on the existing registration.
        for other in self._iter_registrations():
            if (
                other.binding.operator_hardware_identity
                == binding.operator_hardware_identity
                and other.binding.framework_target_id != binding.framework_target_id
            ):
                other_ok, other_reason, other_snap = inspect_before_session(
                    store, other.binding.framework_target_id
                )
                if not other_ok or not ok:
                    raise PermissionError(
                        "refusing alternate framework identity for the same "
                        f"operator_hardware_identity={binding.operator_hardware_identity!r} "
                        f"while disposition is unresolved "
                        f"(existing={other.binding.framework_target_id!r} "
                        f"ok={other_ok}/{other_reason}; "
                        f"proposed={binding.framework_target_id!r} ok={ok}/{reason}); "
                        f"snapshots={{existing:{other_snap}, proposed:{snap}}}"
                    )
        atomic_write_json(path, binding.to_dict())
        return RegisteredPhysicalTarget(binding=binding, authoritative_root=self.root)

    def load(self, framework_target_id: str) -> RegisteredPhysicalTarget:
        path = self._path(framework_target_id)
        if not path.is_file():
            raise FileNotFoundError(f"no registration for {framework_target_id!r}")
        data = json.loads(path.read_text(encoding="utf-8"))
        binding = PhysicalTargetBinding(
            framework_target_id=data["framework_target_id"],
            amigent_roster_id=data["amigent_roster_id"],
            machine_selector=data["machine_selector"],
            network_endpoint=data["network_endpoint"],
            tls_peer_identity=data["tls_peer_identity"],
            operator_hardware_identity=data["operator_hardware_identity"],
            status=data.get("status", "draft"),
            notes=tuple(data.get("notes") or ()),
        )
        return RegisteredPhysicalTarget(binding=binding, authoritative_root=self.root)

    def open_session_layout(self, framework_target_id: str, session_id: str) -> PhysicalSessionLayout:
        validate_session_id(session_id)
        layout = PhysicalSessionLayout(
            authoritative_root=self.root,
            framework_target_id=validate_target_id(framework_target_id),
            session_id=session_id,
        )
        # Ensure evidence path stays under authoritative root.
        evidence = Path(session_evidence_paths(layout)["evidence_dir"]).resolve()
        auth = self.root.resolve()
        try:
            evidence.relative_to(auth)
        except ValueError as e:
            raise PermissionError(
                "session evidence path escaped authoritative root"
            ) from e
        return layout


def require_registration_admissible(
    *,
    store: PhysicalRegistrationStore,
    framework_target_id: str,
    proposed_fresh_root: Path | None = None,
) -> DispositionStore:
    store.root.mkdir(parents=True, exist_ok=True)
    disp = DispositionStore(store.root)
    refuse_fresh_dir_bypass(
        authoritative_store=disp,
        framework_target_id=framework_target_id,
        proposed_fresh_root=proposed_fresh_root,
    )
    return disp


__all__ = [
    "PhysicalRegistrationStore",
    "RegisteredPhysicalTarget",
    "require_registration_admissible",
    "validate_session_id",
]
