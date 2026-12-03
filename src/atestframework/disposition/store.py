from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from atestframework.persist import atomic_write_json


class TargetDisposition(str, Enum):
    CLEAN = "CLEAN"
    TAINTED = "TAINTED"
    UNKNOWN = "UNKNOWN"
    RECOVERY_REQUIRED = "RECOVERY_REQUIRED"


class OverlappingExecutionError(RuntimeError):
    """Another execution is already in progress for this target on this host."""


class CorruptStateError(RuntimeError):
    """Host disposition/in-progress state is corrupt or incomplete."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class TargetRecord:
    target_id: str
    disposition: TargetDisposition = TargetDisposition.CLEAN
    reason: str = ""
    recovery_verified: bool = False
    operator_confirmed: bool = False
    recovery_evidence_path: str = ""
    incomplete_run_ids: list[str] = field(default_factory=list)
    updated_at: str = field(default_factory=_now)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["disposition"] = self.disposition.value
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TargetRecord":
        if "target_id" not in data or "disposition" not in data:
            raise CorruptStateError("target record missing required fields")
        return cls(
            target_id=str(data["target_id"]),
            disposition=TargetDisposition(data.get("disposition", "CLEAN")),
            reason=str(data.get("reason") or ""),
            recovery_verified=bool(data.get("recovery_verified")),
            operator_confirmed=bool(data.get("operator_confirmed")),
            recovery_evidence_path=str(data.get("recovery_evidence_path") or ""),
            incomplete_run_ids=list(data.get("incomplete_run_ids") or []),
            updated_at=str(data.get("updated_at") or _now()),
        )


class DispositionStore:
    """Host-durable target disposition and in-progress execution markers.

    Concurrency model (documented limit): this store prevents overlapping
    executions against the same target **within a single host process tree
    sharing this state directory** via an exclusive in-progress marker.
    It is not distributed locking across hosts or machines.
    """

    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.targets = self.root / "targets"
        self.in_progress = self.root / "in_progress"
        self.runs = self.root / "runs"
        self.recovery = self.root / "recovery"
        self.targets.mkdir(parents=True, exist_ok=True)
        self.in_progress.mkdir(parents=True, exist_ok=True)
        self.runs.mkdir(parents=True, exist_ok=True)
        self.recovery.mkdir(parents=True, exist_ok=True)

    def _target_path(self, target_id: str) -> Path:
        return self.targets / f"{target_id}.json"

    def load_target(self, target_id: str) -> TargetRecord:
        path = self._target_path(target_id)
        if not path.exists():
            return TargetRecord(target_id=target_id)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            raise CorruptStateError(f"corrupt target record {path}: {e}") from e
        try:
            return TargetRecord.from_dict(data)
        except (KeyError, ValueError) as e:
            raise CorruptStateError(f"incomplete target record {path}: {e}") from e

    def save_target(self, record: TargetRecord) -> None:
        record.updated_at = _now()
        atomic_write_json(self._target_path(record.target_id), record.to_dict())

    def mark_tainted(self, target_id: str, reason: str,
                     disposition: TargetDisposition = TargetDisposition.TAINTED) -> None:
        rec = self.load_target(target_id)
        rec.disposition = disposition
        rec.reason = reason
        rec.recovery_verified = False
        rec.operator_confirmed = False
        rec.recovery_evidence_path = ""
        self.save_target(rec)

    def begin_execution(self, target_id: str, test_id: str) -> str:
        """Persist execution-in-progress before any target-adapter interaction."""
        path = self.in_progress / f"{target_id}.json"
        if path.exists():
            try:
                existing = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as e:
                raise CorruptStateError(f"corrupt in-progress marker: {e}") from e
            raise OverlappingExecutionError(
                f"target {target_id!r} already has in-progress run "
                f"{existing.get('run_id')}; refuse overlapping execution"
            )
        run_id = str(uuid.uuid4())
        marker = {
            "run_id": run_id,
            "target_id": target_id,
            "test_id": test_id,
            "started_at": _now(),
            "status": "in_progress",
        }
        atomic_write_json(path, marker)
        run_dir = self.runs / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        atomic_write_json(run_dir / "marker.json", marker)
        return run_id

    def complete_execution(self, target_id: str, run_id: str) -> None:
        """Mark complete only after durable result.json exists for the run."""
        result_path = self.runs / run_id / "result.json"
        if not result_path.exists():
            raise RuntimeError(
                f"refuse to complete run {run_id}: durable result.json missing"
            )
        path = self.in_progress / f"{target_id}.json"
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("run_id") == run_id:
                path.unlink()
        run_marker = self.runs / run_id / "marker.json"
        if run_marker.exists():
            data = json.loads(run_marker.read_text(encoding="utf-8"))
            data["status"] = "completed"
            data["completed_at"] = _now()
            atomic_write_json(run_marker, data)

    def detect_incomplete(self) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = []
        for path in sorted(self.in_progress.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as e:
                raise CorruptStateError(f"corrupt in-progress marker {path}: {e}") from e
            if "run_id" not in data or "target_id" not in data:
                raise CorruptStateError(f"incomplete in-progress marker {path}")
            found.append(data)
            target_id = str(data["target_id"])
            rec = self.load_target(target_id)
            run_id = str(data["run_id"])
            if run_id not in rec.incomplete_run_ids:
                rec.incomplete_run_ids.append(run_id)
            rec.disposition = TargetDisposition.UNKNOWN
            rec.reason = f"incomplete execution detected ({run_id})"
            rec.recovery_verified = False
            rec.operator_confirmed = False
            self.save_target(rec)
        return found

    def record_recovery_verification(
        self,
        target_id: str,
        evidence: dict[str, Any],
        *,
        verified: bool,
        note: str = "",
    ) -> Path:
        """Persist independent recovery-check evidence; set verified from that evidence."""
        path = self.recovery / f"{target_id}-{uuid.uuid4().hex[:8]}.json"
        payload = {
            "target_id": target_id,
            "verified": verified,
            "note": note,
            "evidence": evidence,
            "recorded_at": _now(),
        }
        atomic_write_json(path, payload)
        rec = self.load_target(target_id)
        rec.recovery_verified = bool(verified and evidence.get("ok") is True)
        rec.recovery_evidence_path = str(path)
        if note:
            rec.reason = note
        self.save_target(rec)
        return path

    def record_operator_confirmation(self, target_id: str, confirmed: bool) -> None:
        rec = self.load_target(target_id)
        rec.operator_confirmed = confirmed
        self.save_target(rec)

    def clear_taint(self, target_id: str) -> None:
        """Clear taint only after verified recovery AND operator confirmation.

        Incomplete-run history is retained on the record for audit; in-progress
        markers are removed only when clearing is authorised.
        """
        rec = self.load_target(target_id)
        if not rec.recovery_verified or not rec.operator_confirmed:
            raise PermissionError(
                "clearing taint requires successful independent recovery "
                "verification and explicit operator confirmation"
            )
        if not rec.recovery_evidence_path:
            raise PermissionError("recovery evidence path missing")
        history = list(rec.incomplete_run_ids)
        rec.disposition = TargetDisposition.CLEAN
        rec.reason = f"cleared; prior incomplete runs retained: {history}"
        # Keep history — do not silently erase interrupted-run ids.
        rec.recovery_verified = False
        rec.operator_confirmed = False
        marker = self.in_progress / f"{target_id}.json"
        if marker.exists():
            marker.unlink()
        self.save_target(rec)

    def is_admissible(self, target_id: str) -> tuple[bool, str]:
        rec = self.load_target(target_id)
        if rec.disposition == TargetDisposition.CLEAN:
            # Still refuse if a live in-progress marker exists.
            if (self.in_progress / f"{target_id}.json").exists():
                return False, f"target {target_id!r} has an in-progress execution"
            return True, ""
        return False, f"target disposition is {rec.disposition.value}: {rec.reason}"
