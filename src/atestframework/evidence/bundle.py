from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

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

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["status"] = self.status.value
        return d


@dataclass
class EvidenceBundle:
    run_dir: Path
    items: list[EvidenceItem] = field(default_factory=list)
    host_persist_blocked: bool = False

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
        """Attempt durable host persistence. Returns False on failure."""
        if self.host_persist_blocked:
            return False
        if item.status in (EvidenceStatus.INACCESSIBLE, EvidenceStatus.LOST):
            return False
        path = self.run_dir / "evidence" / f"{item.stage:02d}_{item.name}.json"
        try:
            path.write_text(
                json.dumps({
                    "name": item.name,
                    "stage": item.stage,
                    "payload": item.payload,
                    "note": item.note,
                }, indent=2) + "\n",
                encoding="utf-8",
            )
            item.status = EvidenceStatus.DURABLY_PERSISTED
            self._rewrite_index()
            return True
        except OSError:
            return False

    def transfer_and_persist(self, item: EvidenceItem, *,
                             transfer_ok: bool = True) -> EvidenceStatus:
        if not transfer_ok:
            item.status = EvidenceStatus.COLLECTED_NOT_TRANSFERRED
            item.note = (item.note + " transfer failed").strip()
            self._rewrite_index()
            return item.status
        self.mark_transferred(item)
        if not self.persist(item):
            item.status = EvidenceStatus.TRANSFERRED_NOT_PERSISTED
            item.note = (item.note + " host persist failed").strip()
            self._rewrite_index()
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

    def completeness(self) -> EvidenceCompleteness:
        if not self.items:
            return EvidenceCompleteness.NONE
        statuses = {i.status for i in self.items}
        if statuses == {EvidenceStatus.DURABLY_PERSISTED}:
            return EvidenceCompleteness.COMPLETE
        if EvidenceStatus.DURABLY_PERSISTED in statuses:
            return EvidenceCompleteness.PARTIAL
        if self.host_persist_blocked:
            return EvidenceCompleteness.UNVERIFIED
        return EvidenceCompleteness.PARTIAL

    def _rewrite_index(self) -> None:
        if self.host_persist_blocked:
            return
        index = self.run_dir / "evidence_index.json"
        try:
            index.write_text(
                json.dumps([i.to_dict() for i in self.items], indent=2) + "\n",
                encoding="utf-8",
            )
        except OSError:
            pass
