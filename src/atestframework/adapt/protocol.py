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
    scratch_used_bytes: int = 0
    volumes: dict[str, int] = field(default_factory=dict)
    # False = fictional / unobserved figures. Non-fictional adapters must
    # present verified=True or admission fails closed.
    verified: bool = False


@dataclass
class BaselineSnapshot:
    free_bytes: int
    paths: tuple[str, ...]
    owned_paths: tuple[str, ...]
    environment: str
    notes: str = ""


@dataclass
class AdapterStateView:
    """Read-only view for assertions / cleanup verification (no private access)."""

    free_bytes: int
    paths: tuple[str, ...]
    owned_paths: tuple[str, ...]
    last_output: str
    scratch_used_bytes: int
    # AmigaDOS-style return code from the last execute op when the adapter
    # records one; None means the adapter does not expose rc (assertion must fail).
    last_rc: int | None = None
    # Destination bytes retrieved after sealed Sort/Copy (empty when unused).
    last_file_bytes: dict[str, bytes] = field(default_factory=dict)


@runtime_checkable
class TargetAdapter(Protocol):
    def probe_capabilities(self) -> CapabilitySet: ...
    def read_resources(self) -> ResourceSnapshot: ...
    def capture_baseline(self) -> BaselineSnapshot: ...
    def prepare(self, ops: tuple[Operation, ...], *, max_scratch_bytes: int) -> dict[str, Any]: ...
    def execute(self, ops: tuple[Operation, ...], *, max_scratch_bytes: int) -> dict[str, Any]: ...
    def signal_stage(self, stage: int) -> None: ...
    def fetch_evidence(self, kinds: tuple[str, ...]) -> dict[str, Any]: ...
    def cleanup(self, ops: tuple[Operation, ...]) -> dict[str, Any]: ...
    def cleanup_safe(self) -> tuple[bool, str]: ...
    def state_view(self) -> AdapterStateView: ...
    def verify_cleanup(self, baseline: BaselineSnapshot) -> tuple[bool, list[str]]: ...
    def transfer_ok(self) -> bool: ...
    def host_persist_ok(self) -> bool: ...
    def result_write_ok(self) -> bool: ...
    def perform_recovery_checks(self) -> dict[str, Any]: ...
