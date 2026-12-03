from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

from atestframework.adapt.simulated import SimulatedAdapter
from atestframework.disposition.store import DispositionStore, TargetDisposition
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.model.types import TestDefinition
from atestframework.results.types import (
    CleanupDisposition,
    FunctionalVerdict,
    InfrastructureOutcome,
    RunResult,
)


class QueueState(str, Enum):
    IDLE = "idle"
    RUNNING = "running"
    SUSPENDED = "suspended"
    TERMINATED = "terminated"


@dataclass
class QueueEntry:
    test: TestDefinition
    status: str = "pending"  # pending | completed | skipped_terminated
    run_id: str | None = None


@dataclass
class SequentialQueue:
    store: DispositionStore
    adapter: SimulatedAdapter
    target_id: str = "sim-target"
    entries: list[QueueEntry] = field(default_factory=list)
    state: QueueState = QueueState.IDLE
    results: list[RunResult] = field(default_factory=list)
    suspend_reason: str = ""

    def enqueue(self, *tests: TestDefinition) -> None:
        for t in tests:
            self.entries.append(QueueEntry(test=t))

    def run(self) -> list[RunResult]:
        if self.state == QueueState.TERMINATED:
            return list(self.results)
        self.state = QueueState.RUNNING
        runner = LifecycleRunner(self.store, self.adapter, target_id=self.target_id)
        for entry in self.entries:
            if entry.status != "pending":
                continue
            if self.state == QueueState.SUSPENDED:
                break
            result = runner.run(entry.test)
            entry.run_id = result.run_id
            entry.status = "completed"
            self.results.append(result)
            self._persist()
            if self._should_suspend(result):
                self.state = QueueState.SUSPENDED
                self.suspend_reason = result.taint_reason or result.infrastructure.value
                self._persist()
                break
            # Ordinary assertion failure may continue if cleanup/baseline/infra OK.
            continue
        if self.state == QueueState.RUNNING:
            self.state = QueueState.IDLE
        self._persist()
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
        }:
            return True
        if result.cleanup in {
            CleanupDisposition.CLEANUP_FAILED,
            CleanupDisposition.CLEANUP_WITHHELD,
            CleanupDisposition.UNCERTAIN,
        }:
            return True
        return False

    def authorised_retry(self, test: TestDefinition) -> RunResult:
        """Retry creates a distinct execution record after verified recovery."""
        if self.state != QueueState.SUSPENDED and self.state != QueueState.IDLE:
            raise RuntimeError(f"queue state {self.state.value} does not allow retry")
        ok, reason = self.store.is_admissible(self.target_id)
        if not ok:
            raise PermissionError(f"retry refused: {reason}")
        self.state = QueueState.RUNNING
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
        """End suspended queue without clearing taint; pending are not failures."""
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
                }
                for e in self.entries
            ],
            "results": [r.to_dict() for r in self.results],
        }
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
