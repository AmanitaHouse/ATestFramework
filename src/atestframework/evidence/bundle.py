from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

from atestframework.persist import atomic_write_json
from atestframework.results.types import EvidenceCompleteness


class EvidenceStatus(str, Enum):
    COLLECTED_NOT_TRANSFERRED = "collected_not_transferred"
    TRANSFERRED_NOT_PERSISTED = "transferred_not_persisted"
    DURABLY_PERSISTED = "durably_persisted"
    INACCESSIBLE = "inaccessible"
    LOST = "lost"


@dataclass
class EvidenceItem:
    name: str
    stage: int
    status: EvidenceStatus
    payload: Any = None
    note: str = ""

    def to_index_dict(self) -> dict[str, Any]:
        """Index entries never present unpersisted payloads as preserved."""
        d: dict[str, Any] = {
            "name": self.name,
            "stage": self.stage,
            "status": self.status.value,
            "note": self.note,
        }
        if self.status == EvidenceStatus.DURABLY_PERSISTED:
            d["payload_file"] = f"{self.stage:02d}_{self.name}.json"
        else:
            d["payload_present_on_host"] = False
        return d


@dataclass
class EvidenceBundle:
    run_dir: Path
    items: list[EvidenceItem] = field(default_factory=list)
    host_persist_blocked: bool = False
    required_kinds: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        self.run_dir = Path(self.run_dir)
        self.run_dir.mkdir(parents=True, exist_ok=True)
        (self.run_dir / "evidence").mkdir(exist_ok=True)

    def add_collected(self, name: str, stage: int, payload: Any,
                      note: str = "") -> EvidenceItem:
        item = EvidenceItem(
            name=name, stage=stage,
            status=EvidenceStatus.COLLECTED_NOT_TRANSFERRED,
            payload=payload, note=note,
        )
        self.items.append(item)
        return item

    def mark_transferred(self, item: EvidenceItem) -> None:
        if item.status == EvidenceStatus.COLLECTED_NOT_TRANSFERRED:
            item.status = EvidenceStatus.TRANSFERRED_NOT_PERSISTED

    def persist(self, item: EvidenceItem) -> bool:
        if self.host_persist_blocked:
            return False
        if item.status in (EvidenceStatus.INACCESSIBLE, EvidenceStatus.LOST):
            return False
        path = self.run_dir / "evidence" / f"{item.stage:02d}_{item.name}.json"
        try:
            atomic_write_json(path, {
                "name": item.name,
                "stage": item.stage,
                "payload": item.payload,
                "note": item.note,
            })
            item.status = EvidenceStatus.DURABLY_PERSISTED
            self._rewrite_index()
            return True
        except OSError:
            # Leave as transferred-not-persisted; caller classifies as host failure.
            return False

    def transfer_and_persist(self, item: EvidenceItem, *,
                             transfer_ok: bool = True) -> EvidenceStatus:
        if not transfer_ok:
            item.status = EvidenceStatus.COLLECTED_NOT_TRANSFERRED
            item.note = (item.note + " transfer failed").strip()
            try:
                self._rewrite_index()
            except OSError:
                # Index failure is a host persistence failure — propagate.
                raise
            return item.status
        self.mark_transferred(item)
        if not self.persist(item):
            item.status = EvidenceStatus.TRANSFERRED_NOT_PERSISTED
            item.note = (item.note + " host persist failed").strip()
            try:
                self._rewrite_index()
            except OSError:
                raise
        return item.status

    def mark_inaccessible(self, name: str, stage: int, note: str = "") -> None:
        self.items.append(EvidenceItem(
            name=name, stage=stage,
            status=EvidenceStatus.INACCESSIBLE, note=note,
        ))
        self._rewrite_index()

    def mark_lost(self, name: str, stage: int, note: str = "") -> None:
        self.items.append(EvidenceItem(
            name=name, stage=stage,
            status=EvidenceStatus.LOST, note=note,
        ))
        self._rewrite_index()

    def has_unpersisted_target_side(self) -> bool:
        return any(
            i.status in (
                EvidenceStatus.COLLECTED_NOT_TRANSFERRED,
                EvidenceStatus.TRANSFERRED_NOT_PERSISTED,
            )
            for i in self.items
        )

    def _satisfied_kinds(self) -> set[str]:
        satisfied: set[str] = set()
        for item in self.items:
            if item.status != EvidenceStatus.DURABLY_PERSISTED:
                continue
            if item.name == "baseline":
                satisfied.add("baseline")
            if item.name == "retrieved" and isinstance(item.payload, dict):
                satisfied.update(str(k) for k in item.payload.keys())
            if item.name in self.required_kinds:
                satisfied.add(item.name)
        return satisfied

    def completeness(self) -> EvidenceCompleteness:
        if self.required_kinds:
            missing = set(self.required_kinds) - self._satisfied_kinds()
        else:
            missing = set()

        if not self.items and not self.required_kinds:
            return EvidenceCompleteness.NONE
        if not self.items and self.required_kinds:
            return EvidenceCompleteness.NONE

        statuses = {i.status for i in self.items}
        if EvidenceStatus.LOST in statuses:
            return EvidenceCompleteness.PARTIAL
        if EvidenceStatus.INACCESSIBLE in statuses:
            return EvidenceCompleteness.PARTIAL
        if missing:
            if EvidenceStatus.DURABLY_PERSISTED in statuses:
                return EvidenceCompleteness.PARTIAL
            if self.host_persist_blocked:
                return EvidenceCompleteness.UNVERIFIED
            return EvidenceCompleteness.PARTIAL
        if statuses == {EvidenceStatus.DURABLY_PERSISTED} or (
            statuses <= {EvidenceStatus.DURABLY_PERSISTED} and not missing
        ):
            if statuses and statuses == {EvidenceStatus.DURABLY_PERSISTED}:
                return EvidenceCompleteness.COMPLETE
        if EvidenceStatus.DURABLY_PERSISTED in statuses and not missing:
            # Only durable items, possibly empty statuses edge
            if statuses == {EvidenceStatus.DURABLY_PERSISTED}:
                return EvidenceCompleteness.COMPLETE
        if EvidenceStatus.DURABLY_PERSISTED in statuses:
            return EvidenceCompleteness.PARTIAL
        if self.host_persist_blocked:
            return EvidenceCompleteness.UNVERIFIED
        return EvidenceCompleteness.PARTIAL

    def _rewrite_index(self) -> None:
        if self.host_persist_blocked:
            raise OSError("host persistence blocked; cannot rewrite evidence index")
        index = self.run_dir / "evidence_index.json"
        atomic_write_json(index, [i.to_index_dict() for i in self.items])
