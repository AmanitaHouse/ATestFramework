from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from atestframework.model.types import Operation


@dataclass(frozen=True)
class CapabilitySet:
    capabilities: frozenset[str]
    environment: str
    # Explicitly fictional — never implies physical permission.
    fictional: bool = True


@dataclass
class ResourceSnapshot:
    free_bytes: int
    reserve_bytes: int
    volumes: dict[str, int] = field(default_factory=dict)


@dataclass
class BaselineSnapshot:
    free_bytes: int
    paths: tuple[str, ...]
    environment: str
    notes: str = ""


@runtime_checkable
class TargetAdapter(Protocol):
    def probe_capabilities(self) -> CapabilitySet: ...
    def read_resources(self) -> ResourceSnapshot: ...
    def capture_baseline(self) -> BaselineSnapshot: ...
    def prepare(self, ops: tuple[Operation, ...]) -> dict[str, Any]: ...
    def execute(self, ops: tuple[Operation, ...]) -> dict[str, Any]: ...
    def fetch_evidence(self, kinds: tuple[str, ...]) -> dict[str, Any]: ...
    def cleanup(self, ops: tuple[Operation, ...]) -> dict[str, Any]: ...
    def cleanup_safe(self) -> tuple[bool, str]: ...
