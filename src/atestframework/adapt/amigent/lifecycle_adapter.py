"""Lifecycle ``TargetAdapter`` for admitted AmiGent observation (host-isolated).

Composes :class:`AdmittedLifecycleObservationOps` behind the formal runner.
Does not nest discovery RunResults. Physical contact remains prohibited.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from atestframework.adapt.amigent.binding import TargetBinding
from atestframework.adapt.amigent.compatibility import RuntimeCompatibilityAssertions
from atestframework.adapt.amigent.lifecycle_bridge import (
    AdmittedLifecycleObservationOps,
    LifecycleBridgeError,
)
from atestframework.adapt.amigent.observation_privacy import (
    public_observation_failure_message,
)
from atestframework.adapt.errors import (
    AdapterError,
    BaselineError,
    ClassifiedLifecycleError,
    CleanupError,
    CommunicationsError,
)
from atestframework.adapt.mcp.exchange import McpExchange
from atestframework.adapt.observation import ObservationError
from atestframework.adapt.protocol import (
    AdapterStateView,
    BaselineSnapshot,
    CapabilitySet,
    ResourceSnapshot,
)
from atestframework.model.types import Operation, TestDefinition

# Explicitly fictional stage-2 harness figures for this non-mutating slice.
# Provider-derived baseline is captured later at stage 3 and validated honestly.
FICTIONAL_HARNESS_FREE_BYTES = 8 * 1024 * 1024
FICTIONAL_HARNESS_RESERVE_BYTES = 1 * 1024 * 1024


@dataclass
class IsolatedAmigentObservationAdapter:
    """Second ``TargetAdapter``: offline MCP fixtures or isolated FakeAmiga."""

    exchange: McpExchange
    binding: TargetBinding
    environment: str = "cli_without_workbench"
    runtime_assertions: RuntimeCompatibilityAssertions | None = None
    # Host harness fault injection (offline tests).
    transfer_fail_after: int | None = None
    host_persist_fail: bool = False
    result_write_fail: bool = False
    comms_fail_stage: int | None = None
    ops: AdmittedLifecycleObservationOps = field(init=False)
    last_observation: dict[str, Any] | None = None
    last_output: str = ""
    baseline: BaselineSnapshot | None = None
    _provider_baseline_notes: str = ""
    transfer_calls: int = 0
    contact_count: int = 0

    def __post_init__(self) -> None:
        self.ops = AdmittedLifecycleObservationOps(
            exchange=self.exchange,
            binding=self.binding,
            runtime_assertions=self.runtime_assertions,
        )

    @property
    def framework_target_id(self) -> str:
        """LifecycleRunner must bind ``target_id`` to this TargetBinding id (R85)."""
        return self.binding.framework_target_id

    def physical_contact_allowed(self) -> bool:
        return False

    def validate_run_scope(self, defn: TestDefinition) -> None:
        """Refuse adapter-incompatible specs before provider contact (R85).

        Exact ``path=RAM:`` only — otherwise-valid simulated workspace paths such
        as ``RAM:atest/...`` are refused here even when host validation admits them.
        """
        if defn.prepare:
            raise LifecycleBridgeError(
                "isolated observation adapter admits empty prepare only"
            )
        if defn.cleanup:
            raise LifecycleBridgeError(
                "isolated observation adapter admits empty cleanup only"
            )
        if len(defn.execute) != 1:
            raise LifecycleBridgeError(
                "isolated observation adapter requires exactly one execute operation"
            )
        op = defn.execute[0]
        if op.op.lower() != "observe_directory_listing":
            raise LifecycleBridgeError(
                "isolated observation adapter requires observe_directory_listing"
            )
        path = op.args.get("path")
        recursive = op.args.get("recursive")
        if path != "RAM:":
            raise ObservationError(
                "isolated observation adapter admits path=RAM: only "
                f"(refused {path!r})"
            )
        if recursive is not False:
            raise ObservationError(
                "isolated observation adapter admits recursive=false only"
            )

    def probe_capabilities(self) -> CapabilitySet:
        self._contact(1)
        # No provider tool call — static fictional capability advertisement.
        return CapabilitySet(
            capabilities=frozenset({
                "obs.directory_listing",
                "sim.baseline",
            }),
            environment=self.environment,
            fictional=True,
        )

    def read_resources(self) -> ResourceSnapshot:
        self._contact(2)
        # Stage 2 precedes provider baseline; use explicit fictional harness config.
        return ResourceSnapshot(
            free_bytes=FICTIONAL_HARNESS_FREE_BYTES,
            reserve_bytes=FICTIONAL_HARNESS_RESERVE_BYTES,
            scratch_used_bytes=0,
            volumes={"RAM:": FICTIONAL_HARNESS_FREE_BYTES},
            verified=True,  # paired with fictional=True capability advertisement
        )

    def capture_baseline(self) -> BaselineSnapshot:
        self._contact(3)
        try:
            provider = self.ops.capture_baseline()
        except ClassifiedLifecycleError:
            raise
        except CommunicationsError:
            raise
        except LifecycleBridgeError as e:
            raise BaselineError(str(e)) from None
        except BaselineError:
            raise
        except AdapterError as e:
            raise BaselineError(
                public_observation_failure_message("observation_setup_failed")
                if not str(e).startswith("restricted directory observation failed:")
                else str(e)
            ) from None
        free = _total_free_bytes(provider)
        if free is None:
            raise BaselineError(
                public_observation_failure_message("observation_host_processing_failed")
            ) from None
        snap = BaselineSnapshot(
            free_bytes=free,
            paths=(),
            owned_paths=(),
            environment=self.environment,
            notes=(
                f"provider baseline provenance={provider.provenance_source}; "
                "fictional FakeAmiga/offline path; not Observed"
            ),
        )
        self.baseline = snap
        self._provider_baseline_notes = snap.notes
        return snap

    def prepare(self, ops: tuple[Operation, ...], *, max_scratch_bytes: int) -> dict[str, Any]:
        del max_scratch_bytes
        self.last_observation = None
        self.last_output = ""
        self._contact(4)
        if ops:
            raise AdapterError(
                "isolated observation adapter admits empty prepare only"
            )
        return {"phase": "prepare", "output": "", "paths": [], "owned_paths": []}

    def execute(self, ops: tuple[Operation, ...], *, max_scratch_bytes: int) -> dict[str, Any]:
        del max_scratch_bytes
        self.last_observation = None
        self.last_output = ""
        self._contact(5)
        if len(ops) != 1 or ops[0].op.lower() != "observe_directory_listing":
            raise AdapterError(
                "isolated observation adapter requires exactly one "
                "observe_directory_listing execute op"
            )
        op = ops[0]
        path = op.args.get("path")
        recursive = op.args.get("recursive")
        if path != "RAM:" or recursive is not False:
            raise ObservationError(
                "isolated observation adapter admits path=RAM: recursive=false only"
            )
        try:
            _listing, public = self.ops.observe_ram_list()
        except ClassifiedLifecycleError:
            raise
        except CommunicationsError:
            raise
        except ObservationError:
            raise
        except LifecycleBridgeError as e:
            raise ObservationError(str(e)) from None
        except AdapterError as e:
            raise ObservationError(
                public_observation_failure_message("observation_setup_failed")
                if not str(e).startswith("restricted directory observation failed:")
                else str(e)
            ) from None
        # Discard sensitive listing; retain public observation only.
        del _listing
        self.last_observation = dict(public)
        return {
            "phase": "execute",
            "output": "",
            "paths": [],
            "owned_paths": [],
            "allocations": {},
            "scratch_used_bytes": 0,
            "free_bytes": self.baseline.free_bytes if self.baseline else 0,
            "observation": dict(public),
        }

    def signal_stage(self, stage: int) -> None:
        self._contact(stage)

    def fetch_evidence(self, kinds: tuple[str, ...]) -> dict[str, Any]:
        # Observation consolidate uses runner snapshot; keep contact semantics only.
        self._contact(7)
        del kinds
        return {}

    def cleanup(self, ops: tuple[Operation, ...]) -> dict[str, Any]:
        if ops:
            raise CleanupError("isolated observation adapter admits empty cleanup only")
        return {"phase": "cleanup"}

    def cleanup_safe(self) -> tuple[bool, str]:
        return True, "no owned scratch"

    def state_view(self) -> AdapterStateView:
        return AdapterStateView(
            free_bytes=self.baseline.free_bytes if self.baseline else FICTIONAL_HARNESS_FREE_BYTES,
            paths=(),
            owned_paths=(),
            last_output=self.last_output,
            scratch_used_bytes=0,
        )

    def verify_cleanup(self, baseline: BaselineSnapshot) -> tuple[bool, list[str]]:
        del baseline
        return True, []

    def transfer_ok(self) -> bool:
        self.transfer_calls += 1
        if self.transfer_fail_after is not None:
            return self.transfer_calls <= self.transfer_fail_after
        return True

    def host_persist_ok(self) -> bool:
        return not self.host_persist_fail

    def result_write_ok(self) -> bool:
        return not self.result_write_fail

    def perform_recovery_checks(self) -> dict[str, Any]:
        """Recovery is not verified for this observation adapter (R86)."""
        return {
            "ok": False,
            "verified": False,
            "note": "recovery checks not verified for lifecycle observation adapter",
        }

    def _contact(self, stage: int) -> None:
        self.contact_count += 1
        if self.comms_fail_stage is not None and stage == self.comms_fail_stage:
            raise CommunicationsError(
                public_observation_failure_message("observation_communications_loss")
            )
        if self.ops._held:
            self.ops.ordinary_requests_after_hold += 1
            raise CommunicationsError(
                public_observation_failure_message("observation_held")
            )


def _total_free_bytes(provider: Any) -> int | None:
    classes = getattr(provider, "memory_classes", ()) or ()
    for item in classes:
        if getattr(item, "class_name", None) == "total":
            free = getattr(item, "free", None)
            if isinstance(free, int) and not isinstance(free, bool) and free >= 0:
                return free
            return None
    return None
