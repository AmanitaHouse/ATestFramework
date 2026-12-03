from __future__ import annotations

import json
import os
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from atestframework.adapt.paths import validate_target_id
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


def _pid_alive(pid: int) -> bool:
    """Best-effort check whether a host PID still exists."""
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        handle = ctypes.windll.kernel32.OpenProcess(
            PROCESS_QUERY_LIMITED_INFORMATION, False, wintypes.DWORD(pid),
        )
        if handle:
            ctypes.windll.kernel32.CloseHandle(handle)
            return True
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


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
    """Host-durable target disposition and exclusive in-progress markers.

    Concurrency model (documented limit): exclusive acquisition uses
    ``O_CREAT|O_EXCL`` lock files under a **single host / shared state
    directory**. This is not distributed locking across hosts or machines.

    Active vs abandoned: a marker whose recorded PID still exists is *active*;
    recovery must not remove an active runner's exclusion marker. Markers whose
    PID is gone are *abandoned* and may be recorded as incomplete / UNKNOWN.
    """

    # Test hook: when True, complete_execution fails after result exists but
    # before releasing the exclusion lock / finalising completion records.
    fail_completion_record: bool = False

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

    def _safe_id(self, target_id: str) -> str:
        return validate_target_id(target_id)

    def _lock_path(self, target_id: str) -> Path:
        return self.in_progress / f"{self._safe_id(target_id)}.lock"

    def _meta_path(self, target_id: str) -> Path:
        return self.in_progress / f"{self._safe_id(target_id)}.json"

    def _target_path(self, target_id: str) -> Path:
        return self.targets / f"{self._safe_id(target_id)}.json"

    def load_target(self, target_id: str) -> TargetRecord:
        target_id = self._safe_id(target_id)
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

    def _read_marker(self, target_id: str) -> dict[str, Any] | None:
        meta = self._meta_path(target_id)
        if not meta.exists():
            return None
        try:
            return json.loads(meta.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            raise CorruptStateError(f"corrupt in-progress marker: {e}") from e

    def marker_holder_state(self, target_id: str) -> str | None:
        """Return 'active', 'abandoned', or None if no marker."""
        if not self._lock_path(target_id).exists() and not self._meta_path(target_id).exists():
            return None
        data = self._read_marker(target_id) or {}
        pid = int(data.get("pid") or 0)
        if pid and _pid_alive(pid):
            return "active"
        return "abandoned"

    def begin_execution(self, target_id: str, test_id: str) -> str:
        """Exclusively acquire execution for target before adapter interaction."""
        target_id = self._safe_id(target_id)
        lock_path = self._lock_path(target_id)
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError as e:
            existing = self._read_marker(target_id) or {}
            state = self.marker_holder_state(target_id) or "unknown"
            raise OverlappingExecutionError(
                f"target {target_id!r} already has {state} in-progress run "
                f"{existing.get('run_id')}; refuse overlapping execution"
            ) from e
        run_id = str(uuid.uuid4())
        marker = {
            "run_id": run_id,
            "target_id": target_id,
            "test_id": test_id,
            "started_at": _now(),
            "status": "in_progress",
            "pid": os.getpid(),
            "holder": "active",
        }
        try:
            os.write(fd, (json.dumps({"run_id": run_id, "pid": os.getpid()}) + "\n").encode())
            os.fsync(fd)
        finally:
            os.close(fd)
        try:
            atomic_write_json(self._meta_path(target_id), marker)
            run_dir = self.runs / run_id
            run_dir.mkdir(parents=True, exist_ok=True)
            atomic_write_json(run_dir / "marker.json", marker)
        except OSError:
            # Roll back exclusive lock if metadata could not be recorded.
            try:
                lock_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        return run_id

    def allocate_blocked_run_id(self, target_id: str, test_id: str) -> str:
        """Unique run id for blocked attempts (no exclusion lock)."""
        target_id = self._safe_id(target_id)
        run_id = f"blocked-{uuid.uuid4()}"
        run_dir = self.runs / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        atomic_write_json(run_dir / "marker.json", {
            "run_id": run_id,
            "target_id": target_id,
            "test_id": test_id,
            "started_at": _now(),
            "status": "blocked",
            "pid": os.getpid(),
        })
        return run_id

    def complete_execution(self, target_id: str, run_id: str) -> None:
        """Finalise only after durable result.json exists; then release lock.

        Order: verify result → persist completion on run marker → release
        exclusion. Incomplete-run state is not removed before completion
        records are safely persisted.
        """
        target_id = self._safe_id(target_id)
        result_path = self.runs / run_id / "result.json"
        if not result_path.exists():
            raise RuntimeError(
                f"refuse to complete run {run_id}: durable result.json missing"
            )
        if self.fail_completion_record:
            raise OSError("injected completion-record failure")

        run_marker = self.runs / run_id / "marker.json"
        completed = {
            "run_id": run_id,
            "target_id": target_id,
            "status": "completed",
            "completed_at": _now(),
        }
        if run_marker.exists():
            data = json.loads(run_marker.read_text(encoding="utf-8"))
            data.update(completed)
            atomic_write_json(run_marker, data)
        else:
            atomic_write_json(run_marker, completed)

        # Release exclusion only after completion record is persisted.
        meta = self._meta_path(target_id)
        if meta.exists():
            data = json.loads(meta.read_text(encoding="utf-8"))
            if data.get("run_id") == run_id:
                meta.unlink()
        lock = self._lock_path(target_id)
        if lock.exists():
            # Only release if meta matches or meta already gone for this run.
            lock.unlink()

    def detect_incomplete(self) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = []
        for lock in sorted(self.in_progress.glob("*.lock")):
            target_id = lock.stem
            try:
                validate_target_id(target_id)
            except ValueError:
                raise CorruptStateError(f"invalid lock name {lock}")
            data = self._read_marker(target_id) or {
                "target_id": target_id,
                "run_id": "unknown",
            }
            state = self.marker_holder_state(target_id)
            data = dict(data)
            data["holder"] = state
            found.append(data)
            if state == "active":
                # Live runner — do not treat as abandoned / do not alter lock.
                continue
            # Abandoned: record incomplete history and fail closed to UNKNOWN.
            if "run_id" not in data:
                raise CorruptStateError(f"incomplete in-progress marker for {target_id}")
            rec = self.load_target(target_id)
            run_id = str(data["run_id"])
            if run_id not in rec.incomplete_run_ids:
                rec.incomplete_run_ids.append(run_id)
            rec.disposition = TargetDisposition.UNKNOWN
            rec.reason = f"abandoned incomplete execution detected ({run_id})"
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
        target_id = self._safe_id(target_id)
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
        operational = evidence.get("operational_ok", evidence.get("ok"))
        infra = evidence.get("infrastructure_restored", True)
        rec.recovery_verified = bool(
            verified and operational is True and infra is True and evidence.get("ok") is True
        )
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
        """Clear taint after verified recovery AND operator confirmation.

        Must not remove an *active* runner's exclusion marker.
        """
        target_id = self._safe_id(target_id)
        holder = self.marker_holder_state(target_id)
        if holder == "active":
            raise PermissionError(
                "recovery must not remove an active runner's exclusion marker"
            )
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
        rec.recovery_verified = False
        rec.operator_confirmed = False
        # Remove abandoned exclusion only.
        meta = self._meta_path(target_id)
        if meta.exists():
            meta.unlink()
        lock = self._lock_path(target_id)
        if lock.exists():
            lock.unlink()
        self.save_target(rec)

    def is_admissible(self, target_id: str) -> tuple[bool, str]:
        target_id = self._safe_id(target_id)
        rec = self.load_target(target_id)
        holder = self.marker_holder_state(target_id)
        if holder is not None:
            return False, (
                f"target {target_id!r} has {holder} in-progress execution"
            )
        if rec.disposition == TargetDisposition.CLEAN:
            return True, ""
        return False, f"target disposition is {rec.disposition.value}: {rec.reason}"
