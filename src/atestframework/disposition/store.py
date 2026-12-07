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
from atestframework.lifecycle.application_lifecycle import (
    ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
)
from atestframework.persist import atomic_write_json

RECLAIM_REQUIREMENT = "reclaim_verified"
RECLAIM_BINDING_UNMET = "reclaim_verified:tainting_run_binding"


class TargetDisposition(str, Enum):
    CLEAN = "CLEAN"
    TAINTED = "TAINTED"
    UNKNOWN = "UNKNOWN"
    RECOVERY_REQUIRED = "RECOVERY_REQUIRED"
    # Successful physical baseline collected; ordinary ops blocked until operator
    # post-session observations are recorded and assessed.
    PENDING_OPERATOR_CONFIRMATION = "PENDING_OPERATOR_CONFIRMATION"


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
    recovery_requirements: list[str] = field(default_factory=list)
    taint_run_id: str = ""
    updated_at: str = field(default_factory=_now)
    # Written once when a registered disposable target is initialised (ADR-0014);
    # every later transition preserves it via load_target/save_target.
    registration_binding: dict[str, Any] = field(default_factory=dict)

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
            recovery_requirements=list(data.get("recovery_requirements") or []),
            taint_run_id=str(data.get("taint_run_id") or ""),
            updated_at=str(data.get("updated_at") or _now()),
            registration_binding=dict(data.get("registration_binding") or {}),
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

    # Test hooks (host harness only).
    fail_completion_record: bool = False
    fail_taint_persist: bool = False
    fail_pending_disposition_persist: bool = False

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
                     disposition: TargetDisposition = TargetDisposition.TAINTED,
                     *, run_id: str | None = None) -> None:
        if self.fail_taint_persist:
            raise OSError("injected durable taint persistence failure")
        rec = self.load_target(target_id)
        rec.disposition = disposition
        rec.reason = reason
        rec.recovery_verified = False
        rec.operator_confirmed = False
        rec.recovery_evidence_path = ""
        rec.taint_run_id = run_id or ""
        self.save_target(rec)

    def _tainting_run_candidates(self, rec: TargetRecord) -> list[str]:
        """Runs whose durable result is the taint currently recorded on ``rec``."""
        found: list[str] = []
        if not rec.reason:
            return found
        for run_dir in sorted(self.runs.iterdir()):
            try:
                result = json.loads((run_dir / "result.json").read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            taint_reason = str(result.get("taint_reason") or "")
            if (
                result.get("tainted") is True
                and result.get("target_id") == rec.target_id
                and result.get("run_id") == run_dir.name
                and taint_reason
                and rec.reason.startswith(taint_reason)
            ):
                found.append(run_dir.name)
        return found

    def resolve_taint_run(self, target_id: str) -> str:
        """Return (and durably bind) the run that tainted ``target_id``.

        A record tainted with a run id is already bound. A legacy record is bound
        only when exactly one durable tainted run result matches the recorded
        taint reason; otherwise the binding is refused rather than guessed.
        """
        rec = self.load_target(target_id)
        if rec.disposition == TargetDisposition.CLEAN:
            raise PermissionError(f"{target_id} is CLEAN; there is no tainting run")
        if rec.taint_run_id:
            if rec.taint_run_id not in self._tainting_run_candidates(rec):
                raise PermissionError(
                    f"bound tainting run {rec.taint_run_id} has no matching durable "
                    "tainted result for this target"
                )
            return rec.taint_run_id
        candidates = self._tainting_run_candidates(rec)
        if len(candidates) != 1:
            raise PermissionError(
                f"cannot bind tainting run for {target_id}: {len(candidates)} matching "
                "durable tainted results"
            )
        rec.taint_run_id = candidates[0]
        self.save_target(rec)
        return rec.taint_run_id

    def reclaim_baseline(self, target_id: str) -> dict[str, Any]:
        """Pre-run free memory recorded by the run that tainted ``target_id`` (stage 3)."""
        run_id = self.resolve_taint_run(target_id)
        path = self.runs / run_id / "evidence" / "03_baseline.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            raise PermissionError(f"tainting run {run_id} baseline unreadable: {e}") from e
        return {
            "source_run_id": run_id,
            "source_path": str(path),
            "baseline_free_bytes": (data.get("payload") or {}).get("free_bytes"),
            "tolerance_bytes": ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
        }

    def _reclaim_bound_to_tainting_run(self, rec: TargetRecord, evidence: dict[str, Any]) -> bool:
        """Reclaim evidence must use the bound tainting run's own baseline and clamp."""
        if not rec.taint_run_id:
            return False
        reclaim = evidence.get("reclaim") or {}
        try:
            expected = self.reclaim_baseline(rec.target_id)
        except PermissionError:
            return False
        return (
            expected["source_run_id"] == rec.taint_run_id
            and reclaim.get("source_run_id") == rec.taint_run_id
            and reclaim.get("baseline_free_bytes") == expected["baseline_free_bytes"]
            and reclaim.get("tolerance_bytes") == expected["tolerance_bytes"]
        )

    def _unmet_requirements(self, rec: TargetRecord, evidence: dict[str, Any]) -> list[str]:
        unmet = [k for k in rec.recovery_requirements if evidence.get(k) is not True]
        if RECLAIM_REQUIREMENT in rec.recovery_requirements and not (
            self._reclaim_bound_to_tainting_run(rec, evidence)
        ):
            unmet.append(RECLAIM_BINDING_UNMET)
        return unmet

    def _read_marker(self, target_id: str) -> dict[str, Any] | None:
        meta = self._meta_path(target_id)
        if not meta.exists():
            return None
        try:
            return json.loads(meta.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            raise CorruptStateError(f"corrupt in-progress marker: {e}") from e

    def marker_holder_state(self, target_id: str) -> str | None:
        """Return holder state or None if no exclusion present.

        States:
        - ``active``: lock/meta present and recorded PID still alive
        - ``incomplete_metadata``: lock present without complete holder metadata
          (treated conservatively — not abandoned, not removable by recovery)
        - ``abandoned``: complete metadata present but holder PID is gone
        """
        lock_exists = self._lock_path(target_id).exists()
        meta_exists = self._meta_path(target_id).exists()
        if not lock_exists and not meta_exists:
            return None
        if lock_exists and not meta_exists:
            return "incomplete_metadata"
        data = self._read_marker(target_id)
        if data is None:
            return "incomplete_metadata" if lock_exists else None
        if "run_id" not in data or "pid" not in data or "target_id" not in data:
            return "incomplete_metadata"
        pid = int(data.get("pid") or 0)
        if pid and _pid_alive(pid):
            return "active"
        if not lock_exists and meta_exists:
            # Orphan meta without lock — treat as abandoned incomplete record.
            return "abandoned"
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

    def _persist_run_status(
        self, target_id: str, run_id: str, *, status: str, extra: dict[str, Any] | None = None
    ) -> None:
        result_path = self.runs / run_id / "result.json"
        if not result_path.exists():
            raise RuntimeError(
                f"refuse to finalise run {run_id}: durable result.json missing"
            )
        if self.fail_completion_record:
            raise OSError("injected completion-record failure")
        run_marker = self.runs / run_id / "marker.json"
        payload = {
            "run_id": run_id,
            "target_id": target_id,
            "status": status,
            "completed_at": _now(),
        }
        if extra:
            payload.update(extra)
        if run_marker.exists():
            data = json.loads(run_marker.read_text(encoding="utf-8"))
            data.update(payload)
            atomic_write_json(run_marker, data)
        else:
            atomic_write_json(run_marker, payload)

    def _release_exclusion_for_run(self, target_id: str, run_id: str) -> None:
        meta = self._meta_path(target_id)
        lock = self._lock_path(target_id)
        if meta.exists():
            data = json.loads(meta.read_text(encoding="utf-8"))
            holder_run = data.get("run_id")
            if holder_run != run_id:
                raise RuntimeError(
                    f"refuse to complete run {run_id}: exclusion belongs to "
                    f"other run {holder_run!r}"
                )
            meta.unlink()
            if lock.exists():
                lock.unlink()
        elif lock.exists():
            raise RuntimeError(
                f"refuse to complete run {run_id}: exclusion lock present without "
                "matching meta for this run"
            )

    def complete_execution(self, target_id: str, run_id: str) -> None:
        """Finalise only after durable result.json exists; then release lock.

        Order: verify result → persist completion on run marker → release
        exclusion. Incomplete-run state is not removed before completion
        records are safely persisted.
        """
        target_id = self._safe_id(target_id)
        self._persist_run_status(target_id, run_id, status="completed")
        # Release exclusion only after completion record is persisted, and only
        # for this run — never release another run's exclusion.
        self._release_exclusion_for_run(target_id, run_id)

    def complete_execution_pending_operator_confirmation(
        self,
        target_id: str,
        run_id: str,
        *,
        session_id: str,
        authorisation_id: str,
    ) -> None:
        """Persist pending disposition before releasing exclusion.

        Order: run/session pending records → durable PENDING disposition →
        verify → release exclusion. Persistence failure retains exclusion.
        Never leaves an intermediate admissible CLEAN state.
        """
        target_id = self._safe_id(target_id)
        rec = self.load_target(target_id)
        if rec.disposition in {
            TargetDisposition.TAINTED,
            TargetDisposition.UNKNOWN,
            TargetDisposition.RECOVERY_REQUIRED,
        }:
            raise PermissionError(
                f"refuse pending-confirmation transition while disposition is "
                f"{rec.disposition.value}: {rec.reason}"
            )
        # Hold exclusion until pending disposition is durable.
        holder = self.marker_holder_state(target_id)
        if holder != "active":
            raise PermissionError(
                f"pending confirmation requires active exclusion holder; got {holder!r}"
            )
        meta = self._read_marker(target_id) or {}
        if meta.get("run_id") != run_id:
            raise PermissionError(
                "pending confirmation exclusion run_id mismatch; refuse release"
            )
        self._persist_run_status(
            target_id,
            run_id,
            status="awaiting_physical_confirmation",
            extra={
                "session_id": session_id,
                "authorisation_id": authorisation_id,
                "framework_target_id": target_id,
                "pending_operator_confirmation": True,
            },
        )
        if self.fail_pending_disposition_persist:
            raise OSError("injected pending disposition persistence failure")
        rec = self.load_target(target_id)
        rec.disposition = TargetDisposition.PENDING_OPERATOR_CONFIRMATION
        rec.reason = (
            f"successful baseline collection for session {session_id} / run {run_id}; "
            "awaiting operator post-session physical confirmation"
        )
        rec.operator_confirmed = False
        # Do not set recovery_verified — confirmation is not recovery clear_taint.
        self.save_target(rec)
        # Re-read before release — no CLEAN intermediate.
        stored = self.load_target(target_id)
        if stored.disposition != TargetDisposition.PENDING_OPERATOR_CONFIRMATION:
            raise OSError(
                "pending disposition not durable before exclusion release; "
                "exclusion retained"
            )
        run_marker = json.loads(
            (self.runs / run_id / "marker.json").read_text(encoding="utf-8")
        )
        if run_marker.get("status") != "awaiting_physical_confirmation":
            raise OSError(
                "pending run status not durable before exclusion release; "
                "exclusion retained"
            )
        if run_marker.get("session_id") != session_id:
            raise OSError("pending run session_id mismatch; exclusion retained")
        # Only now release exclusion — target remains non-admissible via PENDING.
        self._release_exclusion_for_run(target_id, run_id)
        # Post-release: still must not be CLEAN / admissible.
        after = self.load_target(target_id)
        if after.disposition != TargetDisposition.PENDING_OPERATOR_CONFIRMATION:
            raise OSError(
                "pending disposition lost after exclusion release; "
                "fail closed — re-mark PENDING"
            )

    def is_execution_fully_complete(self, target_id: str, run_id: str) -> bool:
        """True only when completion records and exclusion release both succeeded.

        A present ``result.json`` alone is insufficient: an incomplete completion
        record or retained exclusion means the run is not fully successful.
        """
        target_id = self._safe_id(target_id)
        result_path = self.runs / run_id / "result.json"
        marker_path = self.runs / run_id / "marker.json"
        if not result_path.exists() or not marker_path.exists():
            return False
        try:
            marker = json.loads(marker_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return False
        if marker.get("status") != "completed":
            return False
        # Retained exclusion ⇒ incomplete.
        if self._lock_path(target_id).exists() or self._meta_path(target_id).exists():
            return False
        return True

    def detect_incomplete(self) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = []
        for lock in sorted(self.in_progress.glob("*.lock")):
            target_id = lock.stem
            try:
                validate_target_id(target_id)
            except ValueError:
                raise CorruptStateError(f"invalid lock name {lock}")
            state = self.marker_holder_state(target_id)
            data = self._read_marker(target_id) or {
                "target_id": target_id,
                "run_id": "unknown",
            }
            data = dict(data)
            data["holder"] = state
            found.append(data)
            if state in {"active", "incomplete_metadata"}:
                # Live runner or incomplete metadata — do not remove / do not
                # treat as abandoned. Still fail-closed disposition when metadata
                # is incomplete so admission refuses further ordinary runs.
                if state == "incomplete_metadata":
                    rec = self.load_target(target_id)
                    rec.disposition = TargetDisposition.UNKNOWN
                    rec.reason = (
                        f"exclusion lock present without complete holder metadata"
                    )
                    rec.recovery_verified = False
                    rec.operator_confirmed = False
                    self.save_target(rec)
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
        required = {
            "ok",
            "operational_ok",
            "infrastructure_restored",
            "free_bytes",
            "reserve_bytes",
            "owned_remaining",
            "scratch_used_bytes",
            "foreign_intact",
            "fictional",
            "comms_clear",
            "reserve_ok",
            "verification_complete",
        }
        missing = sorted(required - set(evidence))
        payload = {
            "target_id": target_id,
            "verified": verified,
            "note": note,
            "evidence": evidence,
            "missing_fields": missing,
            "recorded_at": _now(),
        }
        rec = self.load_target(target_id)
        unmet = self._unmet_requirements(rec, evidence)
        payload["recovery_requirements"] = list(rec.recovery_requirements)
        payload["taint_run_id"] = rec.taint_run_id
        payload["unmet_requirements"] = unmet
        atomic_write_json(path, payload)
        operational = evidence.get("operational_ok")
        infra = evidence.get("infrastructure_restored")
        complete = evidence.get("verification_complete") is True and not missing
        rec.recovery_verified = bool(
            verified
            and complete
            and not unmet
            and operational is True
            and infra is True
            and evidence.get("ok") is True
            and evidence.get("comms_clear") is True
            and evidence.get("reserve_ok") is True
        )
        rec.recovery_evidence_path = str(path)
        # The taint reason is authoritative until taint is cleared; recovery notes
        # live in the recovery evidence payload.
        if rec.disposition == TargetDisposition.CLEAN:
            if note:
                rec.reason = note
            if missing:
                rec.reason = (
                    f"recovery evidence missing required fields: {missing}"
                )
        self.save_target(rec)
        return path

    def require_recovery_evidence(self, target_id: str, keys: list[str]) -> None:
        """Require ``evidence[key] is True`` for every key before taint may be cleared.

        Invalidates any prior recovery verification that does not satisfy the
        requirements. Requirements persist until taint is cleared.
        """
        rec = self.load_target(target_id)
        for key in keys:
            if key not in rec.recovery_requirements:
                rec.recovery_requirements.append(key)
        if rec.recovery_verified and not self._evidence_meets_requirements(rec):
            rec.recovery_verified = False
        self.save_target(rec)

    def _evidence_meets_requirements(self, rec: TargetRecord) -> bool:
        if not rec.recovery_evidence_path:
            return False
        try:
            payload = json.loads(Path(rec.recovery_evidence_path).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return False
        evidence = payload.get("evidence") or {}
        return payload.get("verified") is True and not self._unmet_requirements(rec, evidence)

    def record_operator_confirmation(self, target_id: str, confirmed: bool) -> None:
        rec = self.load_target(target_id)
        rec.operator_confirmed = confirmed
        self.save_target(rec)

    def resolve_pending_operator_confirmation(
        self,
        target_id: str,
        *,
        run_id: str,
        session_id: str,
        observations_ok: bool,
        reason: str,
        evidence_path: str,
    ) -> TargetDisposition:
        """Complete or retain hold after post-session physical observations.

        Favourable observations never clear pre-existing taint / UNKNOWN /
        RECOVERY_REQUIRED. Only ``PENDING_OPERATOR_CONFIRMATION`` may become
        CLEAN through this path.
        """
        target_id = self._safe_id(target_id)
        holder = self.marker_holder_state(target_id)
        if holder is not None:
            raise PermissionError(
                f"cannot resolve pending confirmation while exclusion holder is {holder}"
            )
        rec = self.load_target(target_id)
        if rec.disposition in {
            TargetDisposition.TAINTED,
            TargetDisposition.UNKNOWN,
            TargetDisposition.RECOVERY_REQUIRED,
        }:
            raise PermissionError(
                "pre-existing taint/UNKNOWN/recovery disposition cannot be cleared "
                f"by post-session confirmation alone (disposition={rec.disposition.value}); "
                "use the established recovery procedure"
            )
        if rec.disposition != TargetDisposition.PENDING_OPERATOR_CONFIRMATION:
            raise PermissionError(
                f"target disposition is {rec.disposition.value}, not "
                "PENDING_OPERATOR_CONFIRMATION"
            )
        marker_path = self.runs / run_id / "marker.json"
        if not marker_path.is_file():
            raise PermissionError(f"run marker missing for {run_id}")
        marker = json.loads(marker_path.read_text(encoding="utf-8"))
        if marker.get("target_id") != target_id:
            raise PermissionError(
                "pending confirmation refused: run marker target_id mismatch"
            )
        if marker.get("session_id") != session_id:
            raise PermissionError("pending confirmation session_id mismatch")
        if marker.get("status") != "awaiting_physical_confirmation":
            raise PermissionError(
                f"run status is {marker.get('status')!r}, not awaiting_physical_confirmation"
            )
        # Stale confirmation: another confirmation already recorded for a different run.
        if (
            rec.recovery_evidence_path
            and observations_ok
            and "post-session-" in str(rec.recovery_evidence_path)
            and run_id not in str(rec.recovery_evidence_path)
        ):
            raise PermissionError(
                "pending confirmation refused: stale confirmation evidence for another run"
            )
        if observations_ok:
            rec.disposition = TargetDisposition.CLEAN
            rec.reason = (
                f"operator post-session confirmation recorded for session {session_id}; "
                f"{reason}"
            )
            rec.operator_confirmed = True
            rec.recovery_evidence_path = evidence_path
            self._persist_run_status(
                target_id,
                run_id,
                status="completed",
                extra={
                    "session_id": session_id,
                    "pending_operator_confirmation": False,
                    "operator_confirmation_path": evidence_path,
                },
            )
        else:
            rec.disposition = TargetDisposition.UNKNOWN
            rec.reason = (
                f"post-session confirmation retained hold for session {session_id}: "
                f"{reason}"
            )
            rec.operator_confirmed = False
            rec.recovery_evidence_path = evidence_path
            self._persist_run_status(
                target_id,
                run_id,
                status="awaiting_physical_confirmation",
                extra={
                    "session_id": session_id,
                    "pending_operator_confirmation": True,
                    "operator_confirmation_path": evidence_path,
                    "confirmation_retained_hold": True,
                },
            )
        self.save_target(rec)
        return rec.disposition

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
        if holder == "incomplete_metadata":
            raise PermissionError(
                "recovery must not remove an exclusion lock without complete "
                "holder metadata"
            )
        rec = self.load_target(target_id)
        if not rec.recovery_verified or not rec.operator_confirmed:
            raise PermissionError(
                "clearing taint requires successful independent recovery "
                "verification and explicit operator confirmation"
            )
        if not rec.recovery_evidence_path:
            raise PermissionError("recovery evidence path missing")
        if rec.recovery_requirements and not self._evidence_meets_requirements(rec):
            raise PermissionError(
                "recovery evidence does not satisfy recorded requirements "
                f"{rec.recovery_requirements}"
            )
        history = list(rec.incomplete_run_ids)
        rec.disposition = TargetDisposition.CLEAN
        rec.reason = f"cleared; prior incomplete runs retained: {history}"
        rec.recovery_verified = False
        rec.operator_confirmed = False
        rec.recovery_requirements = []
        rec.taint_run_id = ""
        # Remove abandoned exclusion only (never incomplete_metadata / active).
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
