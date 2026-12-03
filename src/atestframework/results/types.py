from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class FunctionalVerdict(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    NOT_EXECUTED = "NOT_EXECUTED"


class InfrastructureOutcome(str, Enum):
    COMPLETED = "COMPLETED"
    PREREQUISITE_BLOCKED = "PREREQUISITE_BLOCKED"
    COMMUNICATIONS_LOST = "COMMUNICATIONS_LOST"
    RESOURCE_BREACH = "RESOURCE_BREACH"
    SETUP_FAILED = "SETUP_FAILED"
    INTERRUPTED = "INTERRUPTED"
    HOST_PERSISTENCE_FAILED = "HOST_PERSISTENCE_FAILED"
    EVIDENCE_TRANSFER_FAILED = "EVIDENCE_TRANSFER_FAILED"
    NOT_ATTEMPTED = "NOT_ATTEMPTED"


class CleanupDisposition(str, Enum):
    CLEAN = "CLEAN"
    CLEANUP_FAILED = "CLEANUP_FAILED"
    CLEANUP_WITHHELD = "CLEANUP_WITHHELD"
    CLEANUP_NOT_REQUIRED = "CLEANUP_NOT_REQUIRED"
    UNCERTAIN = "UNCERTAIN"


class EvidenceCompleteness(str, Enum):
    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"
    NONE = "NONE"
    UNVERIFIED = "UNVERIFIED"


@dataclass
class StageRecord:
    stage: int
    name: str
    status: str  # completed | skipped | failed | withheld
    detail: str = ""


@dataclass
class RunResult:
    run_id: str
    test_id: str
    target_id: str
    functional: FunctionalVerdict = FunctionalVerdict.NOT_EXECUTED
    infrastructure: InfrastructureOutcome = InfrastructureOutcome.NOT_ATTEMPTED
    cleanup: CleanupDisposition = CleanupDisposition.CLEANUP_NOT_REQUIRED
    evidence_completeness: EvidenceCompleteness = EvidenceCompleteness.NONE
    stages: list[StageRecord] = field(default_factory=list)
    messages: list[str] = field(default_factory=list)
    tainted: bool = False
    taint_reason: str = ""
    # True when in-memory taint could not be durably recorded on the host.
    disposition_persist_failed: bool = False

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["functional"] = self.functional.value
        data["infrastructure"] = self.infrastructure.value
        data["cleanup"] = self.cleanup.value
        data["evidence_completeness"] = self.evidence_completeness.value
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RunResult":
        stages = [
            StageRecord(
                stage=int(s["stage"]),
                name=str(s.get("name") or ""),
                status=str(s.get("status") or ""),
                detail=str(s.get("detail") or ""),
            )
            for s in (data.get("stages") or [])
        ]
        return cls(
            run_id=str(data["run_id"]),
            test_id=str(data["test_id"]),
            target_id=str(data["target_id"]),
            functional=FunctionalVerdict(data.get("functional", "NOT_EXECUTED")),
            infrastructure=InfrastructureOutcome(
                data.get("infrastructure", "NOT_ATTEMPTED")
            ),
            cleanup=CleanupDisposition(data.get("cleanup", "CLEANUP_NOT_REQUIRED")),
            evidence_completeness=EvidenceCompleteness(
                data.get("evidence_completeness", "NONE")
            ),
            stages=stages,
            messages=list(data.get("messages") or []),
            tainted=bool(data.get("tainted")),
            taint_reason=str(data.get("taint_reason") or ""),
            disposition_persist_failed=bool(data.get("disposition_persist_failed")),
        )
