from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from atestframework.adapt.simulated import (
    BaselineError,
    CommunicationsError,
    ResourceBreach,
    SimulatedAdapter,
)
from atestframework.admit.gates import AdmissionError, admit_test
from atestframework.disposition.store import DispositionStore, TargetDisposition
from atestframework.evidence.bundle import EvidenceBundle, EvidenceStatus
from atestframework.model.types import TestDefinition
from atestframework.results.types import (
    CleanupDisposition,
    EvidenceCompleteness,
    FunctionalVerdict,
    InfrastructureOutcome,
    RunResult,
    StageRecord,
)
from atestframework.validate.validate import validate_test_definition

STAGE_NAMES = {
    1: "capability_and_prerequisite_checks",
    2: "resource_and_safety_checks",
    3: "capture_initial_state",
    4: "prepare_test_environment",
    5: "execute_test",
    6: "evaluate_assertions",
    7: "retrieve_evidence",
    8: "cleanup_and_verify",
    9: "record_result",
}

_MUTATING_OPS = frozenset({"mkdir", "write", "rmdir", "consume_memory"})


def _ops_mutate(ops) -> bool:
    return any(op.op.lower() in _MUTATING_OPS for op in ops)


class LifecycleRunner:
    def __init__(
        self,
        store: DispositionStore,
        adapter: SimulatedAdapter,
        *,
        target_id: str = "sim-target",
    ) -> None:
        self.store = store
        self.adapter = adapter
        self.target_id = target_id

    def run(self, defn: TestDefinition) -> RunResult:
        validate_test_definition(defn)
        # Detect prior incomplete executions before admitting new work.
        self.store.detect_incomplete()

        run_id = self.store.begin_execution(self.target_id, defn.id)
        result = RunResult(run_id=run_id, test_id=defn.id, target_id=self.target_id)
        evidence = EvidenceBundle(self.store.runs / run_id)
        if not self.adapter.host_persist_ok():
            evidence.host_persist_blocked = True

        baseline_ok = False
        mutated = False
        assertions_done = False

        try:
            # ---- Stage 1 ----
            try:
                caps = self.adapter.probe_capabilities()
                self._stage(result, 1, "completed")
            except CommunicationsError as e:
                self._comms_early(result, evidence, 1, str(e))
                return self._finish(result, evidence, run_id)

            # ---- Stage 2 ----
            try:
                resources = self.adapter.read_resources()
                admit_test(
                    defn, caps=caps, resources=resources,
                    store=self.store, target_id=self.target_id,
                )
                self._stage(result, 2, "completed")
            except CommunicationsError as e:
                self._comms_early(result, evidence, 2, str(e))
                return self._finish(result, evidence, run_id)
            except AdmissionError as e:
                result.infrastructure = InfrastructureOutcome.PREREQUISITE_BLOCKED
                result.messages.append(str(e))
                self._stage(result, 2, "failed", str(e))
                for s in range(3, 9):
                    self._stage(result, s, "skipped", "admission blocked")
                result.cleanup = CleanupDisposition.CLEANUP_NOT_REQUIRED
                return self._finish(result, evidence, run_id)

            # ---- Stage 3 ----
            try:
                baseline = self.adapter.capture_baseline()
                item = evidence.add_collected("baseline", 3, {
                    "free_bytes": baseline.free_bytes,
                    "paths": list(baseline.paths),
                    "environment": baseline.environment,
                    "fictional": True,
                })
                status = evidence.transfer_and_persist(
                    item, transfer_ok=self.adapter.transfer_ok(),
                )
                if status != EvidenceStatus.DURABLY_PERSISTED:
                    result.infrastructure = (
                        InfrastructureOutcome.HOST_PERSISTENCE_FAILED
                        if evidence.host_persist_blocked
                        else InfrastructureOutcome.EVIDENCE_TRANSFER_FAILED
                    )
                    result.messages.append("baseline not durably persisted")
                    self._stage(result, 3, "failed", "baseline persistence failed")
                    self._taint(result, "baseline evidence not durably persisted")
                    for s in range(4, 9):
                        self._stage(result, s, "skipped", "baseline unavailable")
                    return self._finish(result, evidence, run_id)
                baseline_ok = True
                self._stage(result, 3, "completed")
            except CommunicationsError as e:
                self._comms_mid(result, evidence, 3, str(e), mutated=False)
                return self._finish(result, evidence, run_id)
            except BaselineError as e:
                result.infrastructure = InfrastructureOutcome.SETUP_FAILED
                result.messages.append(str(e))
                self._stage(result, 3, "failed", str(e))
                for s in range(4, 9):
                    self._stage(result, s, "skipped", "baseline capture failed")
                return self._finish(result, evidence, run_id)
            except ResourceBreach as e:
                result.infrastructure = InfrastructureOutcome.RESOURCE_BREACH
                result.messages.append(str(e))
                self._stage(result, 3, "failed", str(e))
                self._taint(result, "resource breach during baseline")
                for s in range(4, 9):
                    self._stage(result, s, "skipped", "resource breach")
                return self._finish(result, evidence, run_id)

            if not baseline_ok:
                for s in range(4, 9):
                    self._stage(result, s, "skipped", "baseline missing")
                return self._finish(result, evidence, run_id)

            # ---- Stage 4 ----
            try:
                prep = self.adapter.prepare(defn.prepare)
                mutated = mutated or _ops_mutate(defn.prepare)
                item = evidence.add_collected("prepare", 4, prep)
                evidence.transfer_and_persist(item, transfer_ok=self.adapter.transfer_ok())
                self._stage(result, 4, "completed")
            except CommunicationsError as e:
                self._comms_mid(
                    result, evidence, 4, str(e),
                    mutated=mutated or _ops_mutate(defn.prepare),
                )
                return self._finish(result, evidence, run_id)
            except Exception as e:  # noqa: BLE001 — classify setup failure
                result.infrastructure = InfrastructureOutcome.SETUP_FAILED
                result.messages.append(str(e))
                self._stage(result, 4, "failed", str(e))
                self._attempt_cleanup(
                    result, evidence, defn,
                    mutated=mutated or _ops_mutate(defn.prepare),
                )
                return self._finish(result, evidence, run_id)

            # ---- Stage 5 ----
            try:
                exe = self.adapter.execute(defn.execute)
                mutated = mutated or _ops_mutate(defn.execute)
                item = evidence.add_collected("execute", 5, exe)
                evidence.transfer_and_persist(item, transfer_ok=self.adapter.transfer_ok())
                self._stage(result, 5, "completed")
            except CommunicationsError as e:
                self._comms_mid(result, evidence, 5, str(e), mutated=True)
                return self._finish(result, evidence, run_id)
            except ResourceBreach as e:
                result.infrastructure = InfrastructureOutcome.RESOURCE_BREACH
                result.messages.append(str(e))
                self._stage(result, 5, "failed", str(e))
                self._taint(result, "resource breach during execution")
                self._attempt_cleanup(result, evidence, defn, mutated=True)
                return self._finish(result, evidence, run_id)

            # ---- Stage 6 ----
            try:
                self.adapter._contact(6)  # noqa: SLF001 — simulated stage boundary
                passed, detail = self._evaluate(defn, self.adapter.last_output)
                assertions_done = True
                result.functional = (
                    FunctionalVerdict.PASS if passed else FunctionalVerdict.FAIL
                )
                self._stage(result, 6, "completed" if passed else "failed", detail)
                item = evidence.add_collected(
                    "assertions", 6, {"passed": passed, "detail": detail},
                )
                evidence.transfer_and_persist(item, transfer_ok=self.adapter.transfer_ok())
            except CommunicationsError as e:
                # Assertions may already be known; if not, leave NOT_EXECUTED.
                if not assertions_done:
                    result.functional = FunctionalVerdict.NOT_EXECUTED
                self._comms_mid(result, evidence, 6, str(e), mutated=True)
                return self._finish(result, evidence, run_id)

            # ---- Stage 7 ----
            try:
                kinds = tuple(e.kind for e in defn.evidence) or ("stdout",)
                payload = self.adapter.fetch_evidence(kinds)
                item = evidence.add_collected("retrieved", 7, payload)
                status = evidence.transfer_and_persist(
                    item, transfer_ok=self.adapter.transfer_ok(),
                )
                if status != EvidenceStatus.DURABLY_PERSISTED:
                    result.infrastructure = (
                        InfrastructureOutcome.HOST_PERSISTENCE_FAILED
                        if evidence.host_persist_blocked
                        else InfrastructureOutcome.EVIDENCE_TRANSFER_FAILED
                    )
                    result.messages.append("evidence transfer/persist failed")
                    self._stage(result, 7, "failed", status.value)
                    self._taint(result, "unpersisted target-side evidence")
                    # Do not delete unpersisted evidence during cleanup.
                    self._attempt_cleanup(
                        result, evidence, defn, mutated=True,
                        skip_if_unpersisted=True,
                    )
                    return self._finish(result, evidence, run_id)
                self._stage(result, 7, "completed")
            except CommunicationsError as e:
                evidence.mark_inaccessible("retrieved", 7, str(e))
                self._comms_mid(result, evidence, 7, str(e), mutated=True)
                return self._finish(result, evidence, run_id)

            # ---- Stage 8 ----
            self._attempt_cleanup(result, evidence, defn, mutated=mutated)

            if result.infrastructure == InfrastructureOutcome.NOT_ATTEMPTED:
                result.infrastructure = InfrastructureOutcome.COMPLETED
            return self._finish(result, evidence, run_id)

        except Exception as e:  # noqa: BLE001
            result.messages.append(f"runner error: {e}")
            result.infrastructure = InfrastructureOutcome.INTERRUPTED
            self._taint(result, f"runner error: {e}")
            return self._finish(result, evidence, run_id)

    def _evaluate(self, defn: TestDefinition, output: str) -> tuple[bool, str]:
        if not defn.assertions:
            return True, "no assertions"
        for a in defn.assertions:
            if a.kind == "always_pass":
                continue
            if a.kind == "always_fail":
                return False, "always_fail"
            if a.kind == "output_equals":
                expected = str(a.args.get("value", ""))
                if output != expected:
                    return False, f"output_equals: got {output!r} want {expected!r}"
            elif a.kind == "output_contains":
                needle = str(a.args.get("value", ""))
                if needle not in output:
                    return False, f"output_contains: missing {needle!r}"
            elif a.kind == "path_absent":
                path = str(a.args.get("path", ""))
                if any(p.startswith(path.rstrip("/")) for p in self.adapter.paths):
                    return False, f"path_absent: {path} still present"
            elif a.kind == "path_present":
                path = str(a.args.get("path", ""))
                if path not in self.adapter.paths and (path.rstrip("/") + "/") not in self.adapter.paths:
                    return False, f"path_present: {path} missing"
        return True, "assertions satisfied"

    def _attempt_cleanup(
        self,
        result: RunResult,
        evidence: EvidenceBundle,
        defn: TestDefinition,
        *,
        mutated: bool,
        skip_if_unpersisted: bool = False,
    ) -> None:
        if not mutated and not defn.cleanup:
            result.cleanup = CleanupDisposition.CLEANUP_NOT_REQUIRED
            self._stage(result, 8, "skipped", "no target mutation")
            return

        if skip_if_unpersisted and evidence.has_unpersisted_target_side():
            result.cleanup = CleanupDisposition.CLEANUP_WITHHELD
            self._stage(
                result, 8, "withheld",
                "unpersisted target-side evidence must not be deleted",
            )
            self._taint(result, "cleanup withheld: unpersisted evidence")
            return

        safe, reason = self.adapter.cleanup_safe()
        if not safe:
            result.cleanup = CleanupDisposition.CLEANUP_WITHHELD
            self._stage(result, 8, "withheld", reason)
            item = evidence.add_collected("cleanup_withheld", 8, {"reason": reason})
            evidence.transfer_and_persist(item, transfer_ok=self.adapter.transfer_ok())
            self._taint(result, reason)
            return

        try:
            payload = self.adapter.cleanup(defn.cleanup)
            # Verify
            verify_ok = True
            details: list[str] = []
            for v in defn.cleanup_verify:
                if v.kind == "path_absent":
                    path = str(v.args.get("path", ""))
                    still = any(
                        p.startswith(path.rstrip("/")) for p in self.adapter.paths
                    )
                    if still:
                        verify_ok = False
                        details.append(f"path still present: {path}")
                elif v.kind == "memory_restored" and self.adapter.baseline:
                    if self.adapter.free_bytes < self.adapter.baseline.free_bytes:
                        # Provisional conservative check — simulated only.
                        verify_ok = False
                        details.append("free_bytes below baseline")
            item = evidence.add_collected(
                "cleanup", 8, {"result": payload, "verify": details},
            )
            evidence.transfer_and_persist(item, transfer_ok=self.adapter.transfer_ok())
            if verify_ok:
                result.cleanup = CleanupDisposition.CLEAN
                self._stage(result, 8, "completed")
            else:
                result.cleanup = CleanupDisposition.CLEANUP_FAILED
                self._stage(result, 8, "failed", "; ".join(details))
                self._taint(result, "cleanup verification failed")
        except CommunicationsError as e:
            result.cleanup = CleanupDisposition.UNCERTAIN
            self._stage(result, 8, "failed", str(e))
            if result.infrastructure == InfrastructureOutcome.NOT_ATTEMPTED:
                result.infrastructure = InfrastructureOutcome.COMMUNICATIONS_LOST
            self._taint(
                result, str(e),
                disposition=TargetDisposition.RECOVERY_REQUIRED,
            )
        except Exception as e:  # noqa: BLE001
            result.cleanup = CleanupDisposition.CLEANUP_FAILED
            self._stage(result, 8, "failed", str(e))
            self._taint(result, f"cleanup failed: {e}")

    def _comms_early(
        self, result: RunResult, evidence: EvidenceBundle, stage: int, msg: str,
    ) -> None:
        result.infrastructure = InfrastructureOutcome.COMMUNICATIONS_LOST
        result.messages.append(msg)
        self._stage(result, stage, "failed", msg)
        for s in range(stage + 1, 9):
            self._stage(result, s, "skipped", "communications lost")
        result.cleanup = CleanupDisposition.CLEANUP_NOT_REQUIRED
        self._taint(result, msg, disposition=TargetDisposition.UNKNOWN)

    def _comms_mid(
        self, result: RunResult, evidence: EvidenceBundle, stage: int, msg: str,
        *, mutated: bool,
    ) -> None:
        result.infrastructure = InfrastructureOutcome.COMMUNICATIONS_LOST
        result.messages.append(msg)
        self._stage(result, stage, "failed", msg)
        for s in range(stage + 1, 9):
            if s == 8:
                result.cleanup = CleanupDisposition.CLEANUP_WITHHELD
                self._stage(result, 8, "withheld", "target unreachable")
            else:
                self._stage(result, s, "skipped", "communications lost")
        evidence.mark_inaccessible(f"stage_{stage}", stage, msg)
        self._taint(
            result, msg,
            disposition=TargetDisposition.RECOVERY_REQUIRED if mutated
            else TargetDisposition.UNKNOWN,
        )

    def _taint(
        self,
        result: RunResult,
        reason: str,
        disposition: TargetDisposition = TargetDisposition.TAINTED,
    ) -> None:
        result.tainted = True
        result.taint_reason = reason
        self.store.mark_tainted(self.target_id, reason, disposition=disposition)

    def _stage(self, result: RunResult, stage: int, status: str, detail: str = "") -> None:
        result.stages.append(StageRecord(
            stage=stage, name=STAGE_NAMES[stage], status=status, detail=detail,
        ))

    def _finish(
        self, result: RunResult, evidence: EvidenceBundle, run_id: str,
    ) -> RunResult:
        # Stage 9 — always attempt when host persistence available.
        result.evidence_completeness = evidence.completeness()
        try:
            path = self.store.runs / run_id / "result.json"
            if evidence.host_persist_blocked:
                result.infrastructure = (
                    result.infrastructure
                    if result.infrastructure != InfrastructureOutcome.NOT_ATTEMPTED
                    else InfrastructureOutcome.HOST_PERSISTENCE_FAILED
                )
                result.evidence_completeness = EvidenceCompleteness.UNVERIFIED
                self._stage(result, 9, "failed", "host persistence blocked")
                self._taint(result, "host persistence failed during record")
            else:
                path.write_text(
                    json.dumps(result.to_dict(), indent=2) + "\n", encoding="utf-8",
                )
                self._stage(result, 9, "completed")
        except OSError as e:
            result.messages.append(f"stage 9 persist failed: {e}")
            self._stage(result, 9, "failed", str(e))
            self._taint(result, "host persistence failed during record")
        finally:
            # Only clear in-progress if we can mark completion; abrupt kill
            # leaves the marker for detect_incomplete().
            self.store.complete_execution(self.target_id, run_id)
        return result
