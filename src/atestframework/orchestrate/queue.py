from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

from atestframework.adapt.protocol import TargetAdapter
from atestframework.disposition.store import DispositionStore
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.model.load import load_test_definition
from atestframework.model.types import TestDefinition
from atestframework.persist import atomic_write_json
from atestframework.results.types import (
    CleanupDisposition,
    InfrastructureOutcome,
    RunResult,
)


class QueueState(str, Enum):
    IDLE = "idle"
    RUNNING = "running"
    SUSPENDED = "suspended"
    TERMINATED = "terminated"
    INCOMPLETE = "incomplete"


@dataclass
class QueueEntry:
    test: TestDefinition
    status: str = "pending"  # pending | completed | skipped_terminated
    run_id: str | None = None


def _definition_to_raw(defn: TestDefinition) -> dict[str, Any]:
    """Minimal raw dict for persistence / reconstruction."""
    def ops(items):
        return [{"op": o.op, **o.args} for o in items]

    def specs(items, key="kind"):
        return [{key: s.kind, **s.args} for s in items]

    return {
        "id": defn.id,
        "description": defn.description,
        "environment": defn.environment,
        "required_capabilities": list(defn.required_capabilities),
        "resources": {
            "min_free_bytes": defn.resources.min_free_bytes,
            "max_scratch_bytes": defn.resources.max_scratch_bytes,
        },
        "safety": {
            "write_scope": defn.safety.write_scope,
            "allow_unclassified_writes": defn.safety.allow_unclassified_writes,
        },
        "prepare": ops(defn.prepare),
        "execute": ops(defn.execute),
        "assertions": specs(defn.assertions),
        "evidence": specs(defn.evidence),
        "cleanup": ops(defn.cleanup),
        "cleanup_verify": specs(defn.cleanup_verify),
    }


@dataclass
class SequentialQueue:
    store: DispositionStore
    adapter: TargetAdapter
    target_id: str = "sim-target"
    machine_id: str | None = None
    entries: list[QueueEntry] = field(default_factory=list)
    state: QueueState = QueueState.IDLE
    results: list[RunResult] = field(default_factory=list)
    suspend_reason: str = ""
    lifecycle_authorisation_provider: Any = None

    @property
    def ownership_id(self) -> str:
        return self.machine_id or self.target_id

    def enqueue(self, *tests: TestDefinition) -> None:
        for t in tests:
            self.entries.append(QueueEntry(test=t))
        try:
            self._persist()
        except OSError as e:
            self.state = QueueState.INCOMPLETE
            self.suspend_reason = f"queue persistence failed on enqueue: {e}"
            raise

    def run(self) -> list[RunResult]:
        if self.state == QueueState.TERMINATED:
            return list(self.results)
        if self.state in {QueueState.SUSPENDED, QueueState.INCOMPLETE}:
            raise RuntimeError(
                f"queue is {self.state.value}; call authorised_resume() after recovery "
                "verification, infrastructure restoration, and operator authorisation"
            )

        ownership = self.ownership_id
        # Machine-wide disposition block: suspend without consuming pending entries.
        ok, reason = self.store.is_admissible(ownership)
        if not ok:
            self.state = QueueState.SUSPENDED
            self.suspend_reason = reason
            try:
                self._persist()
            except OSError as e:
                self.state = QueueState.INCOMPLETE
                self.suspend_reason = f"{reason}; queue persist failed: {e}"
            return list(self.results)

        # Persist RUNNING before starting execution so interruption cannot
        # reconstruct an apparently idle queue (R27).
        self.state = QueueState.RUNNING
        try:
            self._persist()
        except OSError as e:
            self.state = QueueState.INCOMPLETE
            self.suspend_reason = f"failed to persist RUNNING transition: {e}"
            return list(self.results)

        runner = LifecycleRunner(
            self.store,
            self.adapter,
            target_id=self.target_id,
            machine_id=ownership,
        )
        try:
            for entry in self.entries:
                if entry.status != "pending":
                    continue
                # Re-check before each entry so a prior taint suspends remaining.
                ok, reason = self.store.is_admissible(ownership)
                if not ok:
                    self.state = QueueState.SUSPENDED
                    self.suspend_reason = reason
                    self._persist()
                    break
                life_auth = None
                if callable(self.lifecycle_authorisation_provider):
                    life_auth = self.lifecycle_authorisation_provider(entry.test)
                result = runner.run(entry.test, lifecycle_authorisation=life_auth)
                # Target-wide block from runner (should be rare after check): do not
                # consume as completed if disposition blocked without execution.
                if (
                    result.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
                    and not result.tainted
                    and any("disposition" in m.lower() for m in result.messages)
                ):
                    self.state = QueueState.SUSPENDED
                    self.suspend_reason = "; ".join(result.messages) or reason
                    self.results.append(result)
                    self._persist()
                    break
                entry.run_id = result.run_id
                entry.status = "completed"
                self.results.append(result)
                self._persist()
                if self._should_suspend(result):
                    self.state = QueueState.SUSPENDED
                    self.suspend_reason = result.taint_reason or result.infrastructure.value
                    self._persist()
                    break
            if self.state == QueueState.RUNNING:
                self.state = QueueState.IDLE
            self._persist()
        except OSError as e:
            self.state = QueueState.INCOMPLETE
            self.suspend_reason = f"queue or host persistence failed: {e}"
            try:
                self._persist()
            except OSError:
                pass
        return list(self.results)

    def _should_suspend(self, result: RunResult) -> bool:
        if result.tainted:
            return True
        if result.infrastructure in {
            InfrastructureOutcome.COMMUNICATIONS_LOST,
            InfrastructureOutcome.RESOURCE_BREACH,
            InfrastructureOutcome.HOST_PERSISTENCE_FAILED,
            InfrastructureOutcome.EVIDENCE_TRANSFER_FAILED,
            InfrastructureOutcome.INTERRUPTED,
            InfrastructureOutcome.PREREQUISITE_BLOCKED,
        }:
            # Test-specific prerequisite blocks (missing cap) also suspend to be safe
            # for target-wide; ordinary assertion FAIL does not use PREREQUISITE_BLOCKED.
            if result.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED:
                # Only suspend when target disposition is no longer clean / message is
                # target-wide; test-specific missing caps: continue? Spec says
                # "target-wide disposition block". Missing caps are test-specific.
                if not self.store.is_admissible(self.ownership_id)[0]:
                    return True
                return False
            return True
        if result.cleanup in {
            CleanupDisposition.CLEANUP_FAILED,
            CleanupDisposition.CLEANUP_WITHHELD,
            CleanupDisposition.UNCERTAIN,
        }:
            return True
        return False

    def authorised_resume(self) -> list[RunResult]:
        """Explicit resumption after recovery verification + infrastructure restore."""
        if self.state not in {QueueState.SUSPENDED, QueueState.INCOMPLETE}:
            raise RuntimeError(f"queue state {self.state.value} is not suspended")
        ok, reason = self.store.is_admissible(self.target_id)
        if not ok:
            raise PermissionError(f"resume refused: {reason}")
        evidence = self.adapter.perform_recovery_checks()
        if evidence.get("ok") is not True:
            raise PermissionError(
                f"resume refused: recovery verification failed: {evidence}"
            )
        if evidence.get("infrastructure_restored") is not True:
            raise PermissionError(
                "resume refused: infrastructure not restored"
            )
        if evidence.get("operational_ok") is not True:
            raise PermissionError(
                "resume refused: operational state not restored"
            )
        if not self.adapter.host_persist_ok() or not self.adapter.result_write_ok():
            raise PermissionError("resume refused: host persistence not restored")
        if evidence.get("comms_clear") is not True:
            raise PermissionError("resume refused: communications faults unresolved")
        if evidence.get("reserve_ok") is not True:
            raise PermissionError("resume refused: memory reserve insufficient")
        if evidence.get("verification_complete") is not True:
            raise PermissionError("resume refused: recovery verification incomplete")
        self.state = QueueState.IDLE
        self.suspend_reason = ""
        self._persist()
        return self.run()

    def authorised_retry(self, test: TestDefinition) -> RunResult:
        if self.state not in {QueueState.SUSPENDED, QueueState.IDLE, QueueState.INCOMPLETE}:
            raise RuntimeError(f"queue state {self.state.value} does not allow retry")
        ok, reason = self.store.is_admissible(self.target_id)
        if not ok:
            raise PermissionError(f"retry refused: {reason}")
        evidence = self.adapter.perform_recovery_checks()
        if evidence.get("ok") is not True or evidence.get("infrastructure_restored") is not True:
            raise PermissionError("retry refused: recovery/infrastructure checks failed")
        if evidence.get("comms_clear") is not True or evidence.get("reserve_ok") is not True:
            raise PermissionError("retry refused: reserve/comms recovery checks failed")
        self.state = QueueState.RUNNING
        try:
            self._persist()
        except OSError as e:
            self.state = QueueState.INCOMPLETE
            self.suspend_reason = f"failed to persist RUNNING transition: {e}"
            raise
        runner = LifecycleRunner(self.store, self.adapter, target_id=self.target_id)
        result = runner.run(test)
        self.results.append(result)
        self.entries.append(QueueEntry(
            test=test, status="completed", run_id=result.run_id,
        ))
        if self._should_suspend(result):
            self.state = QueueState.SUSPENDED
            self.suspend_reason = result.taint_reason or result.infrastructure.value
        else:
            self.state = QueueState.IDLE
        self._persist()
        return result

    def terminate_without_recovery(self) -> None:
        for entry in self.entries:
            if entry.status == "pending":
                entry.status = "skipped_terminated"
        self.state = QueueState.TERMINATED
        self._persist()

    def _persist(self) -> None:
        path = self.store.root / "queue.json"
        data: dict[str, Any] = {
            "state": self.state.value,
            "suspend_reason": self.suspend_reason,
            "target_id": self.target_id,
            "entries": [
                {
                    "test_id": e.test.id,
                    "status": e.status,
                    "run_id": e.run_id,
                    "definition": _definition_to_raw(e.test),
                }
                for e in self.entries
            ],
            "results": [r.to_dict() for r in self.results],
        }
        atomic_write_json(path, data)

    @classmethod
    def load(
        cls,
        store: DispositionStore,
        adapter: TargetAdapter,
        *,
        path: Path | None = None,
    ) -> "SequentialQueue":
        """Minimum reconstruction to preserve pending work across interruption."""
        path = path or (store.root / "queue.json")
        if not path.exists():
            return cls(store=store, adapter=adapter)
        data = json.loads(path.read_text(encoding="utf-8"))
        q = cls(
            store=store,
            adapter=adapter,
            target_id=str(data.get("target_id") or "sim-target"),
            state=QueueState(data.get("state") or "idle"),
            suspend_reason=str(data.get("suspend_reason") or ""),
        )
        for raw_e in data.get("entries") or []:
            defn = load_test_definition(raw_e["definition"])
            q.entries.append(QueueEntry(
                test=defn,
                status=str(raw_e.get("status") or "pending"),
                run_id=raw_e.get("run_id"),
            ))
        # Preserve completed result history across reconstruction (R27).
        for raw_r in data.get("results") or []:
            q.results.append(RunResult.from_dict(raw_r))
        if q.state == QueueState.RUNNING:
            # Interrupted mid-run → detectable incomplete (not idle).
            q.state = QueueState.INCOMPLETE
            if not q.suspend_reason:
                q.suspend_reason = "reconstructed after interruption"
            q._persist()
        return q
