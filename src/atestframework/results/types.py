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

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["functional"] = self.functional.value
        data["infrastructure"] = self.infrastructure.value
        data["cleanup"] = self.cleanup.value
        data["evidence_completeness"] = self.evidence_completeness.value
        return data
