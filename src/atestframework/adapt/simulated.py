from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from atestframework.model.types import Operation

from .protocol import BaselineSnapshot, CapabilitySet, ResourceSnapshot


class SimulatedFault(str, Enum):
    """Deterministic fault injection points (no sleeps)."""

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


class CommunicationsError(RuntimeError):
    pass


class ResourceBreach(RuntimeError):
    pass


class BaselineError(RuntimeError):
    pass


@dataclass
class SimulatedAdapter:
    """Offline fictional target. Never opens network sockets."""

    environment: str = "cli_without_workbench"
    capabilities: frozenset[str] = field(default_factory=lambda: frozenset({
        "sim.echo", "sim.filesystem", "sim.baseline", "sim.cleanup",
    }))
    free_bytes: int = 8 * 1024 * 1024
    reserve_bytes: int = 1 * 1024 * 1024
    faults: set[SimulatedFault] = field(default_factory=set)
    paths: set[str] = field(default_factory=set)
    last_output: str = ""
    baseline: BaselineSnapshot | None = None
    contact_count: int = 0
    transfer_calls: int = 0
    network_attempted: bool = False  # must remain False

    def inject(self, *faults: SimulatedFault) -> None:
        self.faults.update(faults)

    def clear_faults(self) -> None:
        self.faults.clear()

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
            volumes={"RAM:": self.free_bytes},
        )

    def capture_baseline(self) -> BaselineSnapshot:
        self._contact(3)
        if SimulatedFault.BASELINE_FAIL in self.faults:
            raise BaselineError("simulated baseline capture failure")
        if SimulatedFault.RESOURCE_BREACH_BASELINE in self.faults:
            # Significant baseline capture consumes beyond reserve.
            self.free_bytes = max(0, self.reserve_bytes - 1)
            raise ResourceBreach("simulated resource breach during baseline capture")
        snap = BaselineSnapshot(
            free_bytes=self.free_bytes,
            paths=tuple(sorted(self.paths)),
            environment=self.environment,
            notes="fictional baseline; does not authorise physical operations",
        )
        self.baseline = snap
        return snap

    def prepare(self, ops: tuple[Operation, ...]) -> dict[str, Any]:
        self._contact(4)
        return self._run_ops(ops, phase="prepare")

    def execute(self, ops: tuple[Operation, ...]) -> dict[str, Any]:
        self._contact(5)
        if SimulatedFault.RESOURCE_BREACH_EXECUTE in self.faults:
            self.free_bytes = max(0, self.reserve_bytes - 1)
            raise ResourceBreach("simulated resource breach during execution")
        return self._run_ops(ops, phase="execute")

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
            raise RuntimeError("simulated cleanup failure")
        return self._run_ops(ops, phase="cleanup")

    def transfer_ok(self) -> bool:
        self.transfer_calls += 1
        if SimulatedFault.EVIDENCE_TRANSFER_FAIL not in self.faults:
            return True
        # Allow the first persist (baseline); fail later transfers.
        return self.transfer_calls <= 1

    def host_persist_ok(self) -> bool:
        return SimulatedFault.HOST_PERSIST_FAIL not in self.faults

    def _run_ops(self, ops: tuple[Operation, ...], *, phase: str) -> dict[str, Any]:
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
                path = str(op.args.get("path", ""))
                self.paths.add(path.rstrip("/") + "/")
            elif name == "write":
                path = str(op.args.get("path", ""))
                self.paths.add(path)
                self.last_output = str(op.args.get("data", ""))
            elif name == "rmdir":
                path = str(op.args.get("path", "")).rstrip("/") + "/"
                self.paths = {p for p in self.paths if not p.startswith(path.rstrip("/"))}
                self.paths.discard(path)
            elif name == "consume_memory":
                amount = int(op.args.get("bytes", 0))
                self.free_bytes = max(0, self.free_bytes - amount)
            else:
                raise ValueError(f"unsupported simulated op {op.op!r}")
        if outputs:
            self.last_output = outputs[-1]
        return {"phase": phase, "output": self.last_output, "paths": sorted(self.paths)}
