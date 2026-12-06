from __future__ import annotations

import socket
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from atestframework.adapt.errors import (
    AdapterError,
    BaselineError,
    CleanupError,
    CommunicationsError,
    ResourceBreach,
)
from atestframework.adapt.observation import (
    ObservationError,
    public_directory_listing_observation,
    validate_public_directory_listing_observation,
)
from atestframework.adapt.paths import WORKSPACE_PREFIX, is_path_under, path_in_workspace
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
    "LIFECYCLE_SCENARIO_OK",
    "LIFECYCLE_SCENARIO_CRASH_AFTER_PROTOCOL",
    "LIFECYCLE_SCENARIO_PORT_CLOSED_WITHOUT_ORDERLY",
    "LIFECYCLE_SCENARIO_CLEANUP_FAIL",
    "LIFECYCLE_SCENARIO_MISSING_HEALTH",
    "path_in_workspace",
]

# Fictional fixtures — not physical Observed RAM: entry counts.
# ``RAM:`` mirrors the synthetic FakeAmiga-style single DIR entry used by the
# isolated observation example (dual-run with the AmiGent bridge).
DEFAULT_DIRECTORY_LISTING_FIXTURES: dict[str, dict[str, Any]] = {
    "RAM:atest/fixture/": {
        "empty_directory": False,
        "entry_count": 2,
        "unparsed_line_count": 0,
    },
    "RAM:": {
        "empty_directory": False,
        "entry_count": 1,
        "unparsed_line_count": 0,
    },
}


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
    OBSERVATION_MISSING = "observation_missing"
    OBSERVATION_MALFORMED = "observation_malformed"
    ECHO_TRANSCRIPT = "echo_transcript"
    ECHO_BAD_RC = "echo_bad_rc"


# Injectable application-lifecycle scenarios (fictional harness only).
LIFECYCLE_SCENARIO_OK = "ok"
LIFECYCLE_SCENARIO_CRASH_AFTER_PROTOCOL = "crash_after_protocol"
LIFECYCLE_SCENARIO_PORT_CLOSED_WITHOUT_ORDERLY = "port_closed_without_orderly"
LIFECYCLE_SCENARIO_CLEANUP_FAIL = "cleanup_fail"
LIFECYCLE_SCENARIO_MISSING_HEALTH = "missing_health"

_LIFECYCLE_SESSION_PATH = "RAM:atest/lifecycle-session/"


def _norm_dir(path: str) -> str:
    return path.rstrip("/") + "/"


@dataclass
class SimulatedAdapter:
    """Offline fictional target. Never opens network sockets."""

    environment: str = "cli_without_workbench"
    capabilities: frozenset[str] = field(default_factory=lambda: frozenset({
        "sim.echo",
        "sim.filesystem",
        "sim.baseline",
        "sim.cleanup",
        "obs.directory_listing",
        "obs.amiga_dos_command",
        "obs.confined_shell_app",
        "lifecycle.application",
    }))
    free_bytes: int = 8 * 1024 * 1024
    reserve_bytes: int = 1 * 1024 * 1024
    scratch_used_bytes: int = 0
    faults: set[SimulatedFault] = field(default_factory=set)
    # Default lifecycle scenario; execute op args.scenario may override.
    lifecycle_scenario: str = LIFECYCLE_SCENARIO_OK
    last_lifecycle_evidence: dict[str, Any] | None = None
    # Generic lifecycle contract opt-in (not product-specific).
    application_lifecycle_contract: bool = True
    # Pre-existing foreign artefacts (never owned by the test).
    foreign_paths: set[str] = field(default_factory=set)
    # Optional sizes for foreign/pre-existing objects (not owned scratch).
    foreign_sizes: dict[str, int] = field(default_factory=dict)
    paths: set[str] = field(default_factory=set)
    owned_paths: set[str] = field(default_factory=set)
    # Exact allocation size for every owned object.
    allocations: dict[str, int] = field(default_factory=dict)
    last_output: str = ""
    last_rc: int | None = None
    # Adapter-local observation cache (not authoritative for assertions).
    last_observation: dict[str, Any] | None = None
    directory_listing_fixtures: dict[str, dict[str, Any]] = field(
        default_factory=lambda: dict(DEFAULT_DIRECTORY_LISTING_FIXTURES)
    )
    baseline: BaselineSnapshot | None = None
    contact_count: int = 0
    transfer_calls: int = 0
    # Fail transfer_ok once transfer_calls exceeds this (stage-5 observation tests).
    transfer_fail_after: int | None = None
    allocation_stopped: bool = False
    _sockets_opened: int = 0

    def clear_run_local_observation_state(self) -> None:
        """Clear prior-run observation/output so they cannot leak into this run."""
        self.last_observation = None
        self.last_lifecycle_evidence = None
        self.last_output = ""
        self.last_rc = None

    def __post_init__(self) -> None:
        for p in list(self.foreign_paths):
            self.paths.add(p)
            self.foreign_sizes.setdefault(p, 0)

    def inject(self, *faults: SimulatedFault) -> None:
        self.faults.update(faults)

    def clear_faults(self) -> None:
        self.faults.clear()

    def open_network_would_be_detected(self) -> None:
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
        from atestframework.extensions.registry import get_operation, known_ops

        caps = set(self.capabilities)
        for name in known_ops():
            ext = get_operation(name)
            if ext is not None:
                caps.add(ext.capability)
        return CapabilitySet(
            capabilities=frozenset(caps),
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
            # Simulated figures are explicitly fictional; paired with fictional caps.
            verified=True,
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
        # Drop prior-run observation before stage 4 so prepare evidence stays clean.
        self.clear_run_local_observation_state()
        self._contact(4)
        payload = self._run_ops(ops, phase="prepare", max_scratch_bytes=max_scratch_bytes)
        payload.pop("observation", None)
        return payload

    def execute(self, ops: tuple[Operation, ...], *, max_scratch_bytes: int) -> dict[str, Any]:
        # Prevent stale observations / generic output from a prior run.
        self.clear_run_local_observation_state()
        self._contact(5)
        if SimulatedFault.RESOURCE_BREACH_EXECUTE in self.faults:
            self.free_bytes = max(0, self.reserve_bytes - 1)
            self.allocation_stopped = True
            raise ResourceBreach("simulated resource breach during execution")
        return self._run_ops(ops, phase="execute", max_scratch_bytes=max_scratch_bytes)

    def fetch_evidence(self, kinds: tuple[str, ...]) -> dict[str, Any]:
        self._contact(7)
        if SimulatedFault.LOSE_EVIDENCE_ON_REBOOT in self.faults:
            raise CommunicationsError("simulated reboot; evidence lost")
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
            elif kind == "directory_listing_observation":
                # Adapter cache only — runner must replace with authoritative snapshot.
                if self.last_observation is None:
                    raise ObservationError(
                        "directory_listing_observation evidence missing for this run"
                    )
                out[kind] = dict(self.last_observation)
            elif kind == "application_lifecycle":
                if self.last_lifecycle_evidence is None:
                    raise AdapterError(
                        "application_lifecycle evidence missing for this run"
                    )
                out[kind] = dict(self.last_lifecycle_evidence)
        return out

    def cleanup_safe(self) -> tuple[bool, str]:
        if SimulatedFault.CLEANUP_UNSAFE in self.faults:
            return False, "cleanup safety could not be established (simulated)"
        return True, ""

    def cleanup(self, ops: tuple[Operation, ...]) -> dict[str, Any]:
        self._contact(8)
        if SimulatedFault.CLEANUP_FAIL in self.faults:
            raise CleanupError("simulated cleanup failure")
        for op in ops:
            name = op.op.lower()
            if name in {"mkdir", "write", "consume_memory"}:
                raise CleanupError("cleanup cannot perform new allocations")
            if name == "rmdir":
                path = _norm_dir(str(op.args.get("path", "")))
                if self._is_foreign(path):
                    raise CleanupError(f"refusing to delete foreign artefact {path}")
                if path in self.paths and path not in self.owned_paths:
                    if not any(is_path_under(o, path) for o in self.owned_paths):
                        raise CleanupError(f"refusing to delete non-owned artefact {path}")
        return self._run_ops(ops, phase="cleanup", max_scratch_bytes=0, cleanup_mode=True)

    def state_view(self) -> AdapterStateView:
        return AdapterStateView(
            free_bytes=self.free_bytes,
            paths=tuple(sorted(self.paths)),
            owned_paths=tuple(sorted(self.owned_paths)),
            last_output=self.last_output,
            scratch_used_bytes=self.scratch_used_bytes,
            last_rc=self.last_rc,
        )

    def verify_cleanup(self, baseline: BaselineSnapshot) -> tuple[bool, list[str]]:
        details: list[str] = []
        if self.owned_paths or self.allocations:
            details.append(
                f"owned artefacts remain: {sorted(self.owned_paths)}; "
                f"allocations={dict(self.allocations)}"
            )
        if self.scratch_used_bytes != 0:
            details.append(f"scratch_used_bytes still {self.scratch_used_bytes}")
        if self.free_bytes != baseline.free_bytes:
            details.append(
                f"free_bytes {self.free_bytes} != baseline {baseline.free_bytes}"
            )
        for fp in self.foreign_paths:
            if fp not in self.paths:
                details.append(f"foreign artefact missing after cleanup: {fp}")
        for bp in baseline.paths:
            if bp not in self.owned_paths and bp not in self.paths:
                details.append(f"pre-existing path missing: {bp}")
        return (not details), details

    def transfer_ok(self) -> bool:
        self.transfer_calls += 1
        if SimulatedFault.EVIDENCE_TRANSFER_FAIL in self.faults:
            return self.transfer_calls <= 1
        if self.transfer_fail_after is not None:
            return self.transfer_calls <= self.transfer_fail_after
        return True

    def host_persist_ok(self) -> bool:
        return SimulatedFault.HOST_PERSIST_FAIL not in self.faults

    def result_write_ok(self) -> bool:
        return SimulatedFault.RESULT_WRITE_FAIL not in self.faults

    def perform_recovery_checks(self) -> dict[str, Any]:
        """Independent simulated recovery checks against operational state."""
        self.contact_count += 1
        view = self.state_view()
        foreign_ok = all(fp in self.paths for fp in self.foreign_paths)
        baseline_ok = True
        free_restored = True
        if self.baseline is not None:
            free_restored = view.free_bytes == self.baseline.free_bytes
            for bp in self.baseline.paths:
                if bp not in self.owned_paths and bp not in self.paths:
                    baseline_ok = False
        reserve_ok = view.free_bytes >= self.reserve_bytes
        comms_clear = not any(
            f.value.startswith("comms_stage") for f in self.faults
        )
        operational_ok = (
            not self.owned_paths
            and not self.allocations
            and view.scratch_used_bytes == 0
            and foreign_ok
            and baseline_ok
            and free_restored
            and reserve_ok
            and not self.allocation_stopped
            and SimulatedFault.CLEANUP_UNSAFE not in self.faults
            and comms_clear
        )
        infra_ok = (
            SimulatedFault.HOST_PERSIST_FAIL not in self.faults
            and SimulatedFault.RESULT_WRITE_FAIL not in self.faults
            and SimulatedFault.EVIDENCE_TRANSFER_FAIL not in self.faults
            and comms_clear
        )
        evidence = {
            "ok": False,  # filled below
            "operational_ok": operational_ok,
            "infrastructure_restored": infra_ok,
            "free_bytes": view.free_bytes,
            "baseline_free_bytes": self.baseline.free_bytes if self.baseline else None,
            "owned_remaining": sorted(self.owned_paths),
            "allocations_remaining": dict(self.allocations),
            "scratch_used_bytes": view.scratch_used_bytes,
            "foreign_intact": foreign_ok,
            "baseline_paths_intact": baseline_ok,
            "allocation_stopped": self.allocation_stopped,
            "reserve_bytes": self.reserve_bytes,
            "reserve_ok": reserve_ok,
            "comms_clear": comms_clear,
            "environment": self.environment,
            "fictional": True,
            "verification_complete": True,
        }
        evidence["ok"] = bool(operational_ok and infra_ok and reserve_ok and comms_clear)
        return evidence

    def _is_foreign(self, path: str) -> bool:
        candidates = {path, _norm_dir(path), path.rstrip("/")}
        foreign_norm = set()
        for fp in self.foreign_paths:
            foreign_norm.add(fp)
            foreign_norm.add(_norm_dir(fp))
            foreign_norm.add(fp.rstrip("/"))
        return bool(candidates & foreign_norm)

    def _is_preexisting_unowned(self, path: str) -> bool:
        if self._is_foreign(path):
            return True
        if path in self.paths and path not in self.owned_paths:
            return True
        if _norm_dir(path) in self.paths and _norm_dir(path) not in self.owned_paths:
            return True
        return False

    def _budget_ok(self, add: int, max_scratch_bytes: int) -> None:
        if self.allocation_stopped:
            raise ResourceBreach("allocation stopped after prior resource breach")
        if add < 0:
            raise ValueError("negative allocation refused")
        # Zero scratch allowance means no allocation — not unlimited (R26).
        if self.scratch_used_bytes + add > max_scratch_bytes:
            self.allocation_stopped = True
            raise ResourceBreach(
                f"scratch budget exceeded: used {self.scratch_used_bytes}+{add} "
                f"> max {max_scratch_bytes}"
            )
        usable = self.free_bytes - self.reserve_bytes
        if add > usable:
            self.allocation_stopped = True
            raise ResourceBreach(
                f"allocation {add} would breach memory reserve "
                f"(free={self.free_bytes}, reserve={self.reserve_bytes})"
            )

    def _allocate(self, path: str, size: int, max_scratch_bytes: int) -> None:
        if self._is_preexisting_unowned(path):
            raise AdapterError(
                f"refusing to create or claim foreign/pre-existing object {path}"
            )
        self._budget_ok(size, max_scratch_bytes)
        self.free_bytes -= size
        self.scratch_used_bytes += size
        self.paths.add(path)
        self.owned_paths.add(path)
        self.allocations[path] = self.allocations.get(path, 0) + size

    def _reclaim_owned_under(self, root: str) -> int:
        root = _norm_dir(root)
        removed = {p for p in self.owned_paths if is_path_under(p, root)}
        reclaimed = 0
        for p in removed:
            size = self.allocations.pop(p, 0)
            reclaimed += size
            self.owned_paths.discard(p)
            self.paths.discard(p)
        self.paths.discard(root)
        self.owned_paths.discard(root)
        if root in self.allocations:
            reclaimed += self.allocations.pop(root)
        if reclaimed:
            self.free_bytes += reclaimed
            self.scratch_used_bytes = max(0, self.scratch_used_bytes - reclaimed)
        return reclaimed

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
                text = op.args.get("text", "")
                if not isinstance(text, str):
                    raise TypeError("echo text must be str")
                rc = op.args.get("rc", 0)
                if not isinstance(rc, int) or isinstance(rc, bool):
                    raise TypeError("echo rc must be int")
                self.last_output = text
                self.last_rc = rc
                outputs.append(text)
            elif name == "mkdir":
                if cleanup_mode:
                    raise CleanupError("cleanup cannot perform new allocations")
                path = _norm_dir(str(op.args["path"]))
                size = op.args.get("bytes", 64)
                if not isinstance(size, int) or isinstance(size, bool):
                    raise TypeError("mkdir bytes must be int")
                self._allocate(path, size, max_scratch_bytes)
            elif name == "write":
                if cleanup_mode:
                    raise CleanupError("cleanup cannot perform new allocations")
                path = str(op.args["path"])
                data = op.args.get("data", "")
                if not isinstance(data, str):
                    raise TypeError("write data must be str")
                size = op.args.get("bytes", max(len(data), 1))
                if not isinstance(size, int) or isinstance(size, bool):
                    raise TypeError("write bytes must be int")
                self._allocate(path, size, max_scratch_bytes)
                self.last_output = data
            elif name == "rmdir":
                path = _norm_dir(str(op.args["path"]))
                if self._is_foreign(path):
                    raise CleanupError(f"refusing to delete foreign artefact {path}")
                if cleanup_mode or phase == "cleanup":
                    if path not in self.owned_paths and not any(
                        is_path_under(o, path) for o in self.owned_paths
                    ):
                        raise CleanupError(f"refusing to delete non-owned artefact {path}")
                elif self._is_preexisting_unowned(path):
                    raise AdapterError(f"refusing to delete foreign/pre-existing {path}")
                self._reclaim_owned_under(path)
            elif name == "consume_memory":
                if cleanup_mode:
                    raise CleanupError("cleanup cannot perform new allocations")
                amount = op.args["bytes"]
                if not isinstance(amount, int) or isinstance(amount, bool):
                    raise TypeError("consume_memory bytes must be int")
                if amount < 0:
                    raise ValueError("negative consume_memory refused")
                # Track as anonymous owned allocation key.
                key = f"__scratch__/{phase}/{len(self.allocations)}"
                self._allocate(key, amount, max_scratch_bytes)
            elif name == "observe_directory_listing":
                if cleanup_mode or phase != "execute":
                    raise AdapterError(
                        "observe_directory_listing is only admitted during execute"
                    )
                if SimulatedFault.OBSERVATION_MISSING in self.faults:
                    # Leave last_observation cleared — runner must not invent a verdict.
                    continue
                if SimulatedFault.OBSERVATION_MALFORMED in self.faults:
                    self.last_observation = {
                        "observation_kind": "directory_listing",
                        "path": op.args.get("path", ""),
                        "entry_names": ["secret-entry"],  # non-public; invalid
                        "raw_listing": "DIR secret-entry",
                    }
                    continue
                path = op.args["path"]
                recursive = op.args["recursive"]
                if not isinstance(path, str):
                    raise ObservationError("observe_directory_listing path must be str")
                if not isinstance(recursive, bool):
                    raise ObservationError(
                        "observe_directory_listing recursive must be bool"
                    )
                if recursive is not False:
                    raise ObservationError(
                        "recursive listings are not admitted in this observation slice"
                    )
                key = path if path in self.directory_listing_fixtures else _norm_dir(path)
                fixture = self.directory_listing_fixtures.get(key)
                if fixture is None:
                    raise ObservationError(
                        f"no simulated directory listing fixture for {path!r}"
                    )
                if not isinstance(fixture, dict):
                    raise ObservationError("directory listing fixture must be an object")
                for req in ("empty_directory", "entry_count"):
                    if req not in fixture:
                        raise ObservationError(
                            f"directory listing fixture missing {req!r}"
                        )
                empty_directory = fixture["empty_directory"]
                entry_count = fixture["entry_count"]
                unparsed = fixture.get("unparsed_line_count", 0)
                # Strict fixture types — no bool()/int() coercion of malformed values.
                if not isinstance(empty_directory, bool):
                    raise ObservationError("fixture empty_directory must be bool")
                if not isinstance(entry_count, int) or isinstance(entry_count, bool):
                    raise ObservationError("fixture entry_count must be int")
                if not isinstance(unparsed, int) or isinstance(unparsed, bool):
                    raise ObservationError("fixture unparsed_line_count must be int")
                observation = public_directory_listing_observation(
                    path=path,
                    recursive=False,
                    empty_directory=empty_directory,
                    entry_count=entry_count,
                    unparsed_line_count=unparsed,
                )
                self.last_observation = validate_public_directory_listing_observation(
                    observation
                )
            elif name == "observe_amiga_dos_command":
                if cleanup_mode or phase != "execute":
                    raise AdapterError(
                        "observe_amiga_dos_command is only admitted during execute"
                    )
                from atestframework.amiga_dos_oracle import (
                    ORACLE_COMMAND,
                    ORACLE_COMMAND_ABSOLUTE,
                    ORACLE_RC,
                    ORACLE_STDOUT,
                    require_admitted_oracle_command,
                )

                require_admitted_oracle_command(str(op.args.get("command", "")))
                if SimulatedFault.ECHO_TRANSCRIPT in self.faults:
                    # Command transcript must fail output_equals / oracle eval.
                    self.last_output = ORACLE_COMMAND
                    self.last_rc = ORACLE_RC
                elif SimulatedFault.ECHO_BAD_RC in self.faults:
                    self.last_output = ORACLE_STDOUT
                    self.last_rc = 10
                else:
                    self.last_output = ORACLE_STDOUT
                    self.last_rc = ORACLE_RC
                outputs.append(self.last_output)
                _ = ORACLE_COMMAND_ABSOLUTE
            elif name == "observe_confined_shell_app":
                if cleanup_mode or phase != "execute":
                    raise AdapterError(
                        "observe_confined_shell_app is only admitted during execute"
                    )
                from atestframework.adapt.amigent.app_shell_route import APP_TOKEN

                self.last_output = APP_TOKEN
                self.last_rc = 0
                outputs.append(self.last_output)
            elif name == "observe_amiga_dos_regression":
                if cleanup_mode or phase != "execute":
                    raise AdapterError(
                        "observe_amiga_dos_regression is only admitted during execute"
                    )
                from atestframework.amiga_dos_regression import (
                    SUITE_FAIL_TOKEN,
                    SUITE_PASS_TOKEN,
                )

                if str(op.args.get("suite", "")) != "amiga_dos_small":
                    raise AdapterError("only suite amiga_dos_small admitted")
                if SimulatedFault.ECHO_TRANSCRIPT in self.faults:
                    self.last_output = SUITE_FAIL_TOKEN
                    self.last_rc = 10
                elif SimulatedFault.ECHO_BAD_RC in self.faults:
                    self.last_output = SUITE_PASS_TOKEN
                    self.last_rc = 10
                else:
                    self.last_output = SUITE_PASS_TOKEN
                    self.last_rc = 0
                outputs.append(self.last_output)
            elif name == "observe_apolloos_native_coverage":
                if cleanup_mode or phase != "execute":
                    raise AdapterError(
                        "observe_apolloos_native_coverage is only admitted "
                        "during execute"
                    )
                from atestframework.apolloos_native_coverage import (
                    SUITE_FAIL_TOKEN as NATIVE_FAIL,
                    SUITE_PASS_TOKEN as NATIVE_PASS,
                )

                if str(op.args.get("suite", "")) != "apolloos_native_coverage":
                    raise AdapterError(
                        "only suite apolloos_native_coverage admitted"
                    )
                if SimulatedFault.ECHO_TRANSCRIPT in self.faults:
                    self.last_output = NATIVE_FAIL
                    self.last_rc = 10
                elif SimulatedFault.ECHO_BAD_RC in self.faults:
                    self.last_output = NATIVE_PASS
                    self.last_rc = 10
                else:
                    self.last_output = NATIVE_PASS
                    self.last_rc = 0
                outputs.append(self.last_output)
            elif name == "observe_application_lifecycle":
                if cleanup_mode or phase != "execute":
                    raise AdapterError(
                        "observe_application_lifecycle is only admitted during "
                        "execute"
                    )
                scenario = str(
                    op.args.get("scenario") or self.lifecycle_scenario
                    or LIFECYCLE_SCENARIO_OK
                )
                life = self._simulate_application_lifecycle(
                    scenario, max_scratch_bytes=max_scratch_bytes
                )
                self.last_lifecycle_evidence = life
                # Adapter may claim success even when independent evidence fails.
                self.last_output = "LIFECYCLE_PROTOCOL_OK"
                self.last_rc = 0
                outputs.append(self.last_output)
            else:
                from atestframework.extensions.registry import get_operation

                ext = get_operation(name)
                if ext is None or ext.simulate is None:
                    raise ValueError(f"unsupported simulated op {op.op!r}")
                if cleanup_mode and not ext.allow_in_cleanup:
                    raise CleanupError(
                        f"extension operation {op.op!r} refused in cleanup"
                    )
                if cleanup_mode and ext.mutating:
                    raise CleanupError("cleanup cannot perform new allocations")
                ext.simulate(
                    self,
                    op,
                    phase=phase,
                    max_scratch_bytes=max_scratch_bytes,
                    cleanup_mode=cleanup_mode,
                    outputs=outputs,
                )
        if outputs:
            self.last_output = outputs[-1]
        result: dict[str, Any] = {
            "phase": phase,
            "output": self.last_output,
            "paths": sorted(self.paths),
            "owned_paths": sorted(self.owned_paths),
            "allocations": dict(self.allocations),
            "scratch_used_bytes": self.scratch_used_bytes,
            "free_bytes": self.free_bytes,
        }
        if phase == "execute" and self.last_observation is not None:
            result["observation"] = dict(self.last_observation)
        if phase == "execute" and self.last_lifecycle_evidence is not None:
            result["application_lifecycle"] = dict(self.last_lifecycle_evidence)
            result["adapter_declared_success"] = bool(
                self.last_lifecycle_evidence.get("adapter_declared_success", False)
            )
            result["session_ownership"] = {
                "owned_paths": sorted(self.owned_paths),
                "mutated": True,
                "stateful": True,
            }
        return result

    def _simulate_application_lifecycle(
        self, scenario: str, *, max_scratch_bytes: int
    ) -> dict[str, Any]:
        """Build independent lifecycle evidence for regression scenarios."""
        from atestframework.lifecycle.application_lifecycle import (
            ApplicationLifecycleEvidence,
            FilesystemCleanupObservation,
            PhaseRecord,
            ProcessTerminationObservation,
            ResourceReclaimObservation,
            TargetHealthObservation,
            TerminationClass,
            build_orderly_lifecycle_evidence,
            missing_phase,
            ok_phase,
        )

        observer = "simulated.independent"
        path = _LIFECYCLE_SESSION_PATH
        baseline_free = (
            self.baseline.free_bytes if self.baseline is not None else self.free_bytes
        )
        # Session ownership: allocate stateful scratch.
        self._allocate(path, 128, max_scratch_bytes)

        if scenario == LIFECYCLE_SCENARIO_OK:
            self._reclaim_owned_under(path)
            evidence = build_orderly_lifecycle_evidence(
                observer=observer,
                owned_paths=(path,),
                baseline_free_bytes=baseline_free,
                final_free_bytes=self.free_bytes,
                adapter_declared_success=True,
            )
            return evidence.to_public_dict()

        if scenario == LIFECYCLE_SCENARIO_CRASH_AFTER_PROTOCOL:
            evidence = ApplicationLifecycleEvidence(
                startup=ok_phase(observer),
                readiness=ok_phase(observer),
                execution=ok_phase(observer, "protocol completed before crash"),
                shutdown=missing_phase(observer),
                reclamation=missing_phase(observer),
                target_health=TargetHealthObservation(
                    observed=True,
                    healthy=False,
                    software_failure_detected=True,
                    software_failure_code="#80000008",
                    alert_text="simulated Software Failure requester",
                    observer=observer,
                ),
                termination=ProcessTerminationObservation(
                    observed=True,
                    classification=TerminationClass.CRASH,
                    listen_port_open=False,
                    orderly_shutdown_acknowledged=False,
                    observer=observer,
                    detail="crash after successful protocol exchange",
                ),
                filesystem=FilesystemCleanupObservation(
                    observed=True,
                    owned_paths=(path,),
                    still_present=(path,),
                    observer=observer,
                ),
                resources=ResourceReclaimObservation(
                    observed=True,
                    baseline_free_bytes=baseline_free,
                    final_free_bytes=self.free_bytes,
                    observer=observer,
                ),
                session_owned_paths=(path,),
                adapter_declared_success=True,
                notes="adapter claimed success despite crash",
            )
            return evidence.to_public_dict()

        if scenario == LIFECYCLE_SCENARIO_PORT_CLOSED_WITHOUT_ORDERLY:
            evidence = ApplicationLifecycleEvidence(
                startup=ok_phase(observer),
                readiness=ok_phase(observer),
                execution=ok_phase(observer),
                shutdown=PhaseRecord(
                    completed=True,
                    observer=observer,
                    detail="port closed without ack",
                    adapter_claimed_ok=True,
                ),
                reclamation=missing_phase(observer),
                target_health=TargetHealthObservation(
                    observed=True,
                    healthy=True,
                    software_failure_detected=False,
                    observer=observer,
                ),
                termination=ProcessTerminationObservation(
                    observed=True,
                    classification=TerminationClass.PORT_CLOSED_WITHOUT_ORDERLY,
                    listen_port_open=False,
                    orderly_shutdown_acknowledged=False,
                    observer=observer,
                ),
                filesystem=FilesystemCleanupObservation(
                    observed=True,
                    owned_paths=(path,),
                    still_present=(path,),
                    observer=observer,
                ),
                resources=ResourceReclaimObservation(
                    observed=True,
                    baseline_free_bytes=baseline_free,
                    final_free_bytes=self.free_bytes,
                    observer=observer,
                ),
                session_owned_paths=(path,),
                adapter_declared_success=True,
            )
            return evidence.to_public_dict()

        if scenario == LIFECYCLE_SCENARIO_CLEANUP_FAIL:
            evidence = ApplicationLifecycleEvidence(
                startup=ok_phase(observer),
                readiness=ok_phase(observer),
                execution=ok_phase(observer),
                shutdown=ok_phase(observer),
                reclamation=PhaseRecord(
                    completed=True,
                    observer=observer,
                    detail="reclamation claimed",
                    adapter_claimed_ok=True,
                ),
                target_health=TargetHealthObservation(
                    observed=True,
                    healthy=True,
                    software_failure_detected=False,
                    observer=observer,
                ),
                termination=ProcessTerminationObservation(
                    observed=True,
                    classification=TerminationClass.ORDERLY,
                    listen_port_open=False,
                    orderly_shutdown_acknowledged=True,
                    observer=observer,
                ),
                filesystem=FilesystemCleanupObservation(
                    observed=True,
                    owned_paths=(path,),
                    still_present=(path,),
                    observer=observer,
                ),
                resources=ResourceReclaimObservation(
                    observed=True,
                    baseline_free_bytes=baseline_free,
                    final_free_bytes=self.free_bytes,
                    observer=observer,
                ),
                session_owned_paths=(path,),
                adapter_declared_success=True,
                notes="stateful artefacts remain",
            )
            return evidence.to_public_dict()

        if scenario == LIFECYCLE_SCENARIO_MISSING_HEALTH:
            self._reclaim_owned_under(path)
            evidence = ApplicationLifecycleEvidence(
                startup=ok_phase(observer),
                readiness=ok_phase(observer),
                execution=ok_phase(observer),
                shutdown=ok_phase(observer),
                reclamation=ok_phase(observer),
                target_health=TargetHealthObservation(
                    observed=False,
                    healthy=False,
                    software_failure_detected=False,
                    observer="none",
                ),
                termination=ProcessTerminationObservation(
                    observed=True,
                    classification=TerminationClass.ORDERLY,
                    listen_port_open=False,
                    orderly_shutdown_acknowledged=True,
                    observer=observer,
                ),
                filesystem=FilesystemCleanupObservation(
                    observed=True,
                    owned_paths=(path,),
                    still_present=(),
                    observer=observer,
                ),
                resources=ResourceReclaimObservation(
                    observed=True,
                    baseline_free_bytes=baseline_free,
                    final_free_bytes=self.free_bytes,
                    observer=observer,
                ),
                session_owned_paths=(path,),
                adapter_declared_success=True,
            )
            return evidence.to_public_dict()

        raise AdapterError(f"unknown lifecycle scenario {scenario!r}")


_ = socket
