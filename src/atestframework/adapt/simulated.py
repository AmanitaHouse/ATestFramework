from __future__ import annotations

import socket
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from atestframework.adapt.errors import (
    BaselineError,
    CleanupError,
    CommunicationsError,
    ResourceBreach,
)
from atestframework.adapt.paths import WORKSPACE_PREFIX, path_in_workspace
from atestframework.model.types import Operation

from .protocol import (
    AdapterStateView,
    BaselineSnapshot,
    CapabilitySet,
    ResourceSnapshot,
)

__all__ = [
    "WORKSPACE_PREFIX",
    "SimulatedAdapter",
    "SimulatedFault",
    "path_in_workspace",
]


class SimulatedFault(str, Enum):
    """Deterministic fault injection points (test harness / simulator only)."""

    COMMS_STAGE_1 = "comms_stage_1"
    COMMS_STAGE_2 = "comms_stage_2"
    COMMS_STAGE_3 = "comms_stage_3"
    COMMS_STAGE_4 = "comms_stage_4"
    COMMS_STAGE_5 = "comms_stage_5"
    COMMS_STAGE_6 = "comms_stage_6"
    COMMS_STAGE_7 = "comms_stage_7"
    COMMS_STAGE_8 = "comms_stage_8"
    BASELINE_FAIL = "baseline_fail"
    RESOURCE_BREACH_BASELINE = "resource_breach_baseline"
    RESOURCE_BREACH_EXECUTE = "resource_breach_execute"
    EVIDENCE_TRANSFER_FAIL = "evidence_transfer_fail"
    HOST_PERSIST_FAIL = "host_persist_fail"
    CLEANUP_FAIL = "cleanup_fail"
    CLEANUP_UNSAFE = "cleanup_unsafe"
    LOSE_EVIDENCE_ON_REBOOT = "lose_evidence_on_reboot"
    RESULT_WRITE_FAIL = "result_write_fail"


def _norm_dir(path: str) -> str:
    return path.rstrip("/") + "/"


@dataclass
class SimulatedAdapter:
    """Offline fictional target. Never opens network sockets."""

    environment: str = "cli_without_workbench"
    capabilities: frozenset[str] = field(default_factory=lambda: frozenset({
        "sim.echo", "sim.filesystem", "sim.baseline", "sim.cleanup",
    }))
    free_bytes: int = 8 * 1024 * 1024
    reserve_bytes: int = 1 * 1024 * 1024
    scratch_used_bytes: int = 0
    faults: set[SimulatedFault] = field(default_factory=set)
    # Pre-existing foreign artefacts (never owned by the test).
    foreign_paths: set[str] = field(default_factory=set)
    paths: set[str] = field(default_factory=set)
    owned_paths: set[str] = field(default_factory=set)
    last_output: str = ""
    baseline: BaselineSnapshot | None = None
    contact_count: int = 0
    transfer_calls: int = 0
    allocation_stopped: bool = False
    _sockets_opened: int = 0

    def __post_init__(self) -> None:
        # Seed foreign paths into the visible path set without ownership.
        for p in list(self.foreign_paths):
            self.paths.add(p)

    def inject(self, *faults: SimulatedFault) -> None:
        self.faults.update(faults)

    def clear_faults(self) -> None:
        self.faults.clear()

    def open_network_would_be_detected(self) -> None:
        """Test guard helper: any real socket use increments the counter."""
        # Deliberately unused by normal operation; tests may monkeypatch socket.
        self._sockets_opened += 1

    def signal_stage(self, stage: int) -> None:
        self._contact(stage)

    def _contact(self, stage: int) -> None:
        self.contact_count += 1
        key = {
            1: SimulatedFault.COMMS_STAGE_1,
            2: SimulatedFault.COMMS_STAGE_2,
            3: SimulatedFault.COMMS_STAGE_3,
            4: SimulatedFault.COMMS_STAGE_4,
            5: SimulatedFault.COMMS_STAGE_5,
            6: SimulatedFault.COMMS_STAGE_6,
            7: SimulatedFault.COMMS_STAGE_7,
            8: SimulatedFault.COMMS_STAGE_8,
        }.get(stage)
        if key and key in self.faults:
            raise CommunicationsError(f"simulated communications loss at stage {stage}")

    def probe_capabilities(self) -> CapabilitySet:
        self._contact(1)
        return CapabilitySet(
            capabilities=self.capabilities,
            environment=self.environment,
            fictional=True,
        )

    def read_resources(self) -> ResourceSnapshot:
        self._contact(2)
        return ResourceSnapshot(
            free_bytes=self.free_bytes,
            reserve_bytes=self.reserve_bytes,
            scratch_used_bytes=self.scratch_used_bytes,
            volumes={"RAM:": self.free_bytes},
        )

    def capture_baseline(self) -> BaselineSnapshot:
        self._contact(3)
        if SimulatedFault.BASELINE_FAIL in self.faults:
            raise BaselineError("simulated baseline capture failure")
        if SimulatedFault.RESOURCE_BREACH_BASELINE in self.faults:
            self.free_bytes = max(0, self.reserve_bytes - 1)
            self.allocation_stopped = True
            raise ResourceBreach("simulated resource breach during baseline capture")
        snap = BaselineSnapshot(
            free_bytes=self.free_bytes,
            paths=tuple(sorted(self.paths)),
            owned_paths=tuple(sorted(self.owned_paths)),
            environment=self.environment,
            notes="fictional baseline; does not authorise physical operations",
        )
        self.baseline = snap
        return snap

    def prepare(self, ops: tuple[Operation, ...], *, max_scratch_bytes: int) -> dict[str, Any]:
        self._contact(4)
        return self._run_ops(ops, phase="prepare", max_scratch_bytes=max_scratch_bytes)

    def execute(self, ops: tuple[Operation, ...], *, max_scratch_bytes: int) -> dict[str, Any]:
        self._contact(5)
        if SimulatedFault.RESOURCE_BREACH_EXECUTE in self.faults:
            self.free_bytes = max(0, self.reserve_bytes - 1)
            self.allocation_stopped = True
            raise ResourceBreach("simulated resource breach during execution")
        return self._run_ops(ops, phase="execute", max_scratch_bytes=max_scratch_bytes)

    def fetch_evidence(self, kinds: tuple[str, ...]) -> dict[str, Any]:
        self._contact(7)
        if SimulatedFault.LOSE_EVIDENCE_ON_REBOOT in self.faults:
            raise CommunicationsError("simulated reboot; evidence inaccessible")
        out: dict[str, Any] = {}
        for kind in kinds:
            if kind == "stdout":
                out[kind] = self.last_output
            elif kind == "baseline" and self.baseline:
                out[kind] = {
                    "free_bytes": self.baseline.free_bytes,
                    "paths": list(self.baseline.paths),
                    "environment": self.baseline.environment,
                }
            elif kind == "paths":
                out[kind] = sorted(self.paths)
        return out

    def cleanup_safe(self) -> tuple[bool, str]:
        if SimulatedFault.CLEANUP_UNSAFE in self.faults:
            return False, "cleanup safety could not be established (simulated)"
        return True, ""

    def cleanup(self, ops: tuple[Operation, ...]) -> dict[str, Any]:
        self._contact(8)
        if SimulatedFault.CLEANUP_FAIL in self.faults:
            raise CleanupError("simulated cleanup failure")
        # Only owned artefacts may be removed.
        for op in ops:
            if op.op.lower() == "rmdir":
                path = _norm_dir(str(op.args.get("path", "")))
                if path in self.foreign_paths or (
                    path in self.paths and path not in self.owned_paths
                    and not any(path.startswith(_norm_dir(o)) or _norm_dir(o).startswith(path)
                                for o in self.owned_paths)
                ):
                    # Refuse foreign deletion.
                    if path in self.foreign_paths or (
                        path.rstrip("/") in {p.rstrip("/") for p in self.foreign_paths}
                    ):
                        raise CleanupError(f"refusing to delete foreign artefact {path}")
                    # Also refuse paths not owned.
                    owned_hit = any(
                        path.startswith(_norm_dir(o)) or o.startswith(path.rstrip("/"))
                        for o in self.owned_paths
                    )
                    if not owned_hit and path not in self.owned_paths:
                        raise CleanupError(f"refusing to delete non-owned artefact {path}")
        return self._run_ops(ops, phase="cleanup", max_scratch_bytes=0, cleanup_mode=True)

    def state_view(self) -> AdapterStateView:
        return AdapterStateView(
            free_bytes=self.free_bytes,
            paths=tuple(sorted(self.paths)),
            owned_paths=tuple(sorted(self.owned_paths)),
            last_output=self.last_output,
            scratch_used_bytes=self.scratch_used_bytes,
        )

    def verify_cleanup(self, baseline: BaselineSnapshot) -> tuple[bool, list[str]]:
        details: list[str] = []
        if self.owned_paths:
            details.append(f"owned artefacts remain: {sorted(self.owned_paths)}")
        if self.free_bytes < baseline.free_bytes:
            details.append(
                f"free_bytes {self.free_bytes} below baseline {baseline.free_bytes}"
            )
        if self.scratch_used_bytes > 0:
            details.append(f"scratch_used_bytes still {self.scratch_used_bytes}")
        # Foreign paths must still exist if they did at baseline.
        for fp in self.foreign_paths:
            if fp not in self.paths:
                details.append(f"foreign artefact missing after cleanup: {fp}")
        return (not details), details

    def transfer_ok(self) -> bool:
        self.transfer_calls += 1
        if SimulatedFault.EVIDENCE_TRANSFER_FAIL not in self.faults:
            return True
        return self.transfer_calls <= 1

    def host_persist_ok(self) -> bool:
        return SimulatedFault.HOST_PERSIST_FAIL not in self.faults

    def result_write_ok(self) -> bool:
        return SimulatedFault.RESULT_WRITE_FAIL not in self.faults

    def perform_recovery_checks(self) -> dict[str, Any]:
        """Independent simulated recovery checks with recorded outcomes."""
        self.contact_count += 1
        view = self.state_view()
        ok = (
            not self.owned_paths
            and view.free_bytes >= self.reserve_bytes
            and SimulatedFault.CLEANUP_UNSAFE not in self.faults
        )
        return {
            "ok": ok,
            "free_bytes": view.free_bytes,
            "owned_remaining": sorted(self.owned_paths),
            "reserve_bytes": self.reserve_bytes,
            "fictional": True,
        }

    def _budget_ok(self, add: int, max_scratch_bytes: int) -> None:
        if self.allocation_stopped:
            raise ResourceBreach("allocation stopped after prior resource breach")
        if add < 0:
            raise ValueError("negative allocation refused")
        usable = self.free_bytes - self.reserve_bytes
        if add > usable:
            self.allocation_stopped = True
            raise ResourceBreach(
                f"allocation {add} would breach memory reserve "
                f"(free={self.free_bytes}, reserve={self.reserve_bytes})"
            )
        if max_scratch_bytes > 0 and self.scratch_used_bytes + add > max_scratch_bytes:
            self.allocation_stopped = True
            raise ResourceBreach(
                f"scratch budget exceeded: used {self.scratch_used_bytes}+{add} "
                f"> max {max_scratch_bytes}"
            )

    def _run_ops(
        self,
        ops: tuple[Operation, ...],
        *,
        phase: str,
        max_scratch_bytes: int,
        cleanup_mode: bool = False,
    ) -> dict[str, Any]:
        outputs: list[str] = []
        for op in ops:
            name = op.op.lower()
            if name == "noop":
                continue
            if name == "echo":
                text = str(op.args.get("text", ""))
                self.last_output = text
                outputs.append(text)
            elif name == "mkdir":
                path = _norm_dir(str(op.args.get("path", "")))
                size = int(op.args.get("bytes", 64))
                if not cleanup_mode:
                    self._budget_ok(size, max_scratch_bytes)
                    self.free_bytes -= size
                    self.scratch_used_bytes += size
                self.paths.add(path)
                self.owned_paths.add(path)
            elif name == "write":
                path = str(op.args.get("path", ""))
                data = str(op.args.get("data", ""))
                size = int(op.args.get("bytes", max(len(data), 1)))
                if not cleanup_mode:
                    self._budget_ok(size, max_scratch_bytes)
                    self.free_bytes -= size
                    self.scratch_used_bytes += size
                self.paths.add(path)
                self.owned_paths.add(path)
                self.last_output = data
            elif name == "rmdir":
                path = _norm_dir(str(op.args.get("path", "")))
                removed = {p for p in self.owned_paths if p.startswith(path.rstrip("/"))}
                # Reclaim simulated scratch for removed owned paths.
                reclaimed = 64 * len(removed) if removed else 0
                self.owned_paths -= removed
                self.paths -= removed
                self.paths.discard(path)
                self.owned_paths.discard(path)
                if reclaimed:
                    self.free_bytes += reclaimed
                    self.scratch_used_bytes = max(0, self.scratch_used_bytes - reclaimed)
            elif name == "consume_memory":
                amount = int(op.args.get("bytes", 0))
                if amount < 0:
                    raise ValueError("negative consume_memory refused")
                if not cleanup_mode:
                    self._budget_ok(amount, max_scratch_bytes)
                    self.free_bytes -= amount
                    self.scratch_used_bytes += amount
            else:
                raise ValueError(f"unsupported simulated op {op.op!r}")
        if outputs:
            self.last_output = outputs[-1]
        return {
            "phase": phase,
            "output": self.last_output,
            "paths": sorted(self.paths),
            "owned_paths": sorted(self.owned_paths),
            "scratch_used_bytes": self.scratch_used_bytes,
            "free_bytes": self.free_bytes,
        }


# Ensure socket module is importable for monkeypatch network guards in tests.
_ = socket
