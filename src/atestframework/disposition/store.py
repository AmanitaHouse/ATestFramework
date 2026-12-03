from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any


class TargetDisposition(str, Enum):
    CLEAN = "CLEAN"
    TAINTED = "TAINTED"
    UNKNOWN = "UNKNOWN"
    RECOVERY_REQUIRED = "RECOVERY_REQUIRED"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class TargetRecord:
    target_id: str
    disposition: TargetDisposition = TargetDisposition.CLEAN
    reason: str = ""
    recovery_verified: bool = False
    operator_confirmed: bool = False
    incomplete_run_ids: list[str] = field(default_factory=list)
    updated_at: str = field(default_factory=_now)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["disposition"] = self.disposition.value
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TargetRecord":
        return cls(
            target_id=str(data["target_id"]),
            disposition=TargetDisposition(data.get("disposition", "CLEAN")),
            reason=str(data.get("reason") or ""),
            recovery_verified=bool(data.get("recovery_verified")),
            operator_confirmed=bool(data.get("operator_confirmed")),
            incomplete_run_ids=list(data.get("incomplete_run_ids") or []),
            updated_at=str(data.get("updated_at") or _now()),
        )


class DispositionStore:
    """Host-durable target disposition and in-progress execution markers."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.targets = self.root / "targets"
        self.in_progress = self.root / "in_progress"
        self.runs = self.root / "runs"
        self.targets.mkdir(parents=True, exist_ok=True)
        self.in_progress.mkdir(parents=True, exist_ok=True)
        self.runs.mkdir(parents=True, exist_ok=True)

    def _target_path(self, target_id: str) -> Path:
        return self.targets / f"{target_id}.json"

    def load_target(self, target_id: str) -> TargetRecord:
        path = self._target_path(target_id)
        if not path.exists():
            return TargetRecord(target_id=target_id)
        return TargetRecord.from_dict(json.loads(path.read_text(encoding="utf-8")))

    def save_target(self, record: TargetRecord) -> None:
        record.updated_at = _now()
        path = self._target_path(record.target_id)
        path.write_text(json.dumps(record.to_dict(), indent=2) + "\n", encoding="utf-8")

    def mark_tainted(self, target_id: str, reason: str,
                     disposition: TargetDisposition = TargetDisposition.TAINTED) -> None:
        rec = self.load_target(target_id)
        rec.disposition = disposition
        rec.reason = reason
        rec.recovery_verified = False
        rec.operator_confirmed = False
        self.save_target(rec)

    def begin_execution(self, target_id: str, test_id: str) -> str:
        """Persist execution-in-progress before any simulated target interaction."""
        run_id = str(uuid.uuid4())
        marker = {
            "run_id": run_id,
            "target_id": target_id,
            "test_id": test_id,
            "started_at": _now(),
            "status": "in_progress",
        }
        path = self.in_progress / f"{target_id}.json"
        path.write_text(json.dumps(marker, indent=2) + "\n", encoding="utf-8")
        run_dir = self.runs / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "marker.json").write_text(
            json.dumps(marker, indent=2) + "\n", encoding="utf-8"
        )
        return run_id

    def complete_execution(self, target_id: str, run_id: str) -> None:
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
            run_marker.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    def detect_incomplete(self) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = []
        for path in sorted(self.in_progress.glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            found.append(data)
            target_id = str(data.get("target_id") or path.stem)
            rec = self.load_target(target_id)
            run_id = str(data.get("run_id") or "")
            if run_id and run_id not in rec.incomplete_run_ids:
                rec.incomplete_run_ids.append(run_id)
            rec.disposition = TargetDisposition.UNKNOWN
            rec.reason = f"incomplete execution detected ({run_id or path.name})"
            rec.recovery_verified = False
            rec.operator_confirmed = False
            self.save_target(rec)
        return found

    def record_recovery_verification(self, target_id: str, verified: bool,
                                     note: str = "") -> None:
        rec = self.load_target(target_id)
        rec.recovery_verified = verified
        if note:
            rec.reason = note
        self.save_target(rec)

    def record_operator_confirmation(self, target_id: str, confirmed: bool) -> None:
        rec = self.load_target(target_id)
        rec.operator_confirmed = confirmed
        self.save_target(rec)

    def clear_taint(self, target_id: str) -> None:
        """Clear taint only after verified recovery AND operator confirmation."""
        rec = self.load_target(target_id)
        if not rec.recovery_verified or not rec.operator_confirmed:
            raise PermissionError(
                "clearing taint requires successful independent recovery "
                "verification and explicit operator confirmation"
            )
        rec.disposition = TargetDisposition.CLEAN
        rec.reason = ""
        rec.incomplete_run_ids = []
        rec.recovery_verified = False
        rec.operator_confirmed = False
        # Remove stale in-progress markers after authorised clear.
        marker = self.in_progress / f"{target_id}.json"
        if marker.exists():
            marker.unlink()
        self.save_target(rec)

    def is_admissible(self, target_id: str) -> tuple[bool, str]:
        rec = self.load_target(target_id)
        if rec.disposition == TargetDisposition.CLEAN:
            return True, ""
        return False, f"target disposition is {rec.disposition.value}: {rec.reason}"
