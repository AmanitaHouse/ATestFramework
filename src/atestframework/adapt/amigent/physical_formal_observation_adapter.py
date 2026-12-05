"""Lifecycle ``TargetAdapter`` for Phase 3 physical formal observation.

Runs one approved, digest-bound observation test through ``LifecycleRunner``
under a sealed ``FormalObservationExecutionLease``:

- stages 1–2 come from the authorisation and retained registration. The
  environment is the **declared test context** of the approved specification,
  not newly verified Workbench state; free/reserve/scratch are 0 meaning
  **no current telemetry**, not measured available memory;
- stage 3 makes **no** ``amiga_baseline`` call — it projects the retained
  Observed baseline referenced by ``ReadonlyDiscoveryPreEvidence``;
- stage 5 makes exactly one admitted ``amiga_list(RAM:, recursive=False)``,
  only after the runner consumed and admitted the execution lease;
- stages 4 and 8 are empty.

``CapabilitySet(fictional=False)`` is advertised only after the runner's lease
was verified against genuine non-fictional sealed physical ownership. When a
genuine authorisation's ownership does not verify, stage 1 is refused — there
is no fictional fallback. Path verification stays fictional with Simulated
provenance. Not imported by the core lifecycle runner.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from atestframework.adapt.amigent.binding import TargetBinding
from atestframework.adapt.amigent.compatibility import RuntimeCompatibilityAssertions
from atestframework.adapt.amigent.lifecycle_bridge import LifecycleBridgeError
from atestframework.adapt.amigent.list_admission import (
    assert_exact_list_contract_arguments,
)
from atestframework.adapt.amigent.observation_privacy import (
    public_observation_failure_message,
)
from atestframework.adapt.amigent.physical_authorisation import (
    SessionAuthorisation,
    requires_issued_approval,
    verify_admitted_execution_ownership,
)
from atestframework.adapt.amigent.physical_formal_observation_ops import (
    CONTEXT_OBSERVED,
    CONTEXT_OFFLINE,
    AdmittedFormalObservationListOps,
)
from atestframework.adapt.errors import (
    AdapterError,
    BaselineError,
    ClassifiedLifecycleError,
    CleanupError,
    CommunicationsError,
)
from atestframework.adapt.mcp.exchange import McpExchange
from atestframework.adapt.observation import (
    OBSERVED_PROVENANCE_TIER,
    PATH_VERIFICATION_PROVENANCE_SOURCE,
    PATH_VERIFICATION_PROVENANCE_TIER,
    OFFLINE_MCP_PROVENANCE_SOURCE,
    OFFLINE_MCP_PROVENANCE_TIER,
    PHYSICAL_OBSERVATION_PROVENANCE_SOURCE,
    ObservationError,
)
from atestframework.adapt.protocol import (
    AdapterStateView,
    BaselineSnapshot,
    CapabilitySet,
    ResourceSnapshot,
)
from atestframework.admit.gates import AdmissionError
from atestframework.lifecycle.lease import is_genuine_execution_lease
from atestframework.model.digest import (
    FrozenTestSpecification,
    canonical_operations,
    test_specification_digest,
)
from atestframework.model.types import Operation, TestDefinition
from atestframework.validate.validate import OBSERVATION_ASSERTIONS

FORMAL_OBSERVATION_CAPABILITIES = frozenset({
    "obs.directory_listing",
    "sim.baseline",
})
FORMAL_OBSERVATION_EVIDENCE = frozenset({
    "directory_listing_observation",
    "baseline",
})


def declared_test_context(environment: str) -> dict[str, Any]:
    """Stage 1–2 basis: a declared test context, not verified target state."""
    return {
        "environment": environment,
        "environment_basis": "declared_test_context",
        "workbench_state_verified": False,
        "current_telemetry_collected": False,
        "resource_values": "zero_means_no_current_telemetry",
        "free_bytes_measured": False,
    }


def validate_formal_observation_scope(
    defn: TestDefinition,
    *,
    authorisation: SessionAuthorisation,
    environment: str,
) -> None:
    """Exact approved RAM: observation scope (before any claim or launch)."""
    if not authorisation.is_formal_observation():
        raise LifecycleBridgeError(
            "discovery-only contracts do not authorise formal execution"
        )
    assert_exact_list_contract_arguments(
        authorisation.permitted_arguments,
        label="formal observation contract",
    )
    if test_specification_digest(defn) != authorisation.test_specification_digest:
        raise LifecycleBridgeError(
            "test specification digest mismatch: substituted assertions, "
            "evidence, paths, resources or arguments are refused"
        )
    if defn.environment != environment:
        raise LifecycleBridgeError(
            f"formal observation environment {defn.environment!r} != "
            f"adapter {environment!r}"
        )
    if defn.prepare or defn.cleanup or defn.cleanup_verify:
        raise LifecycleBridgeError(
            "formal observation admits empty prepare/cleanup only"
        )
    if defn.safety.write_scope != "none" or defn.safety.allow_unclassified_writes:
        raise LifecycleBridgeError("formal observation requires write_scope none")
    if defn.resources.min_free_bytes != 0 or defn.resources.max_scratch_bytes != 0:
        raise LifecycleBridgeError(
            "formal observation requires min_free_bytes=0 and "
            "max_scratch_bytes=0 (stage 2 does not fabricate memory)"
        )
    if len(defn.execute) != 1:
        raise LifecycleBridgeError(
            "formal observation requires exactly one execute operation"
        )
    op = defn.execute[0]
    if op.op.lower() != "observe_directory_listing":
        raise LifecycleBridgeError(
            "formal observation requires observe_directory_listing"
        )
    if set(op.args) != {"path", "recursive"}:
        raise ObservationError(
            "formal observation admits exactly path and recursive arguments"
        )
    if op.args.get("path") != "RAM:":
        raise ObservationError(
            f"formal observation admits path=RAM: only (refused "
            f"{op.args.get('path')!r})"
        )
    if op.args.get("recursive") is not False:
        raise ObservationError("formal observation admits recursive=false only")
    if any(a.kind not in OBSERVATION_ASSERTIONS for a in defn.assertions):
        raise LifecycleBridgeError(
            "formal observation admits observation assertions only"
        )
    kinds = {e.kind for e in defn.evidence}
    if not kinds or not kinds <= FORMAL_OBSERVATION_EVIDENCE:
        raise LifecycleBridgeError(
            "formal observation evidence must be directory_listing_observation "
            "and/or baseline"
        )


@dataclass
class PhysicalFormalObservationAdapter:
    """Formal observation adapter over the restricted physical exchange."""

    exchange: McpExchange
    binding: TargetBinding
    authorisation: SessionAuthorisation
    # ReadonlyDiscoveryPreEvidence (validated by prepare) — retained baseline ref.
    retained_baseline: Any
    admission_ownership: Any = None
    environment: str = "workbench"
    runtime_assertions: RuntimeCompatibilityAssertions | None = None
    pre_transmission_guard: Callable[[str], None] | None = field(
        default=None, repr=False
    )
    lease_guard: Callable[[str], None] | None = field(default=None, repr=False)
    on_startup_failure: Callable[[], Any] | None = field(default=None, repr=False)
    # Private frozen snapshot of the approved specification (set by prepare).
    approved_specification: FrozenTestSpecification | None = field(
        default=None, repr=False
    )
    # Receives the mapped listing for local-only session retention; never public.
    retain_local_listing: Callable[[Any], None] | None = field(
        default=None, repr=False
    )
    local_listing_error: str | None = None
    # Host harness fault injection (offline tests).
    transfer_fail_after: int | None = None
    host_persist_fail: bool = False
    result_write_fail: bool = False
    comms_fail_stage: int | None = None
    ops: AdmittedFormalObservationListOps = field(init=False)
    last_observation: dict[str, Any] | None = None
    last_output: str = ""
    baseline: BaselineSnapshot | None = None
    transfer_calls: int = 0
    contact_count: int = 0
    _verified_lease: Any = field(default=None, init=False, repr=False)
    _retained_markers: dict[str, Any] | None = field(
        default=None, init=False, repr=False
    )

    def __post_init__(self) -> None:
        if not self.authorisation.is_formal_observation():
            raise LifecycleBridgeError(
                "formal observation adapter requires a formal_observation "
                "authorisation (discovery-only contracts do not authorise "
                "formal execution)"
            )
        if self.binding.machine_selector != self.authorisation.machine_selector:
            raise LifecycleBridgeError(
                "formal observation binding machine selector mismatch vs "
                "authorisation"
            )
        if self.binding.framework_target_id != self.authorisation.framework_target_id:
            raise LifecycleBridgeError(
                "formal observation binding target mismatch vs authorisation"
            )
        self.ops = AdmittedFormalObservationListOps(
            exchange=self.exchange,
            binding=self.binding,
            runtime_assertions=self.runtime_assertions,
            on_startup_failure=self.on_startup_failure,
            pre_transmission_guard=self.pre_transmission_guard,
            lease_guard=self.lease_guard,
        )

    @property
    def framework_target_id(self) -> str:
        return self.binding.framework_target_id

    # ---- ownership / lease -------------------------------------------------

    def _verify_ownership(self) -> Any:
        return verify_admitted_execution_ownership(
            authorisation=self.authorisation,
            admission_ownership=self.admission_ownership,
        )

    def verify_execution_lease(self, lease: Any, defn: TestDefinition) -> None:
        """Bind a genuine lease to this adapter's sealed physical ownership."""
        if not is_genuine_execution_lease(lease):
            raise PermissionError("genuine sealed execution lease required")
        if self.ops.context == CONTEXT_OFFLINE:
            raise PermissionError(
                "offline simulated exchanges cannot own a formal execution lease"
            )
        if self.admission_ownership is None or lease.ownership is not (
            self.admission_ownership
        ):
            raise PermissionError("lease ownership is not this adapter's ownership")
        ownership = self._verify_ownership()
        for name, left, right in (
            ("run_id", lease.run_id, ownership.run_id),
            ("claim_path", lease.claim_path, ownership.claim_path),
            ("contract_digest", lease.contract_digest, ownership.contract_digest),
            ("authorisation_id", lease.authorisation_id, ownership.authorisation_id),
            ("session_id", lease.session_id, ownership.session_id),
            ("target_id", lease.target_id, ownership.framework_target_id),
            (
                "test_specification_digest",
                lease.test_specification_digest,
                ownership.test_specification_digest,
            ),
        ):
            if left != right:
                raise PermissionError(f"lease {name} does not match sealed ownership")
        digest = test_specification_digest(defn)
        if digest != self.authorisation.test_specification_digest:
            raise PermissionError(
                "test specification digest does not match the approved contract"
            )
        approved = self.approved_specification
        if approved is not None:
            approved.revalidate(self.authorisation.test_specification_digest)
            if not approved.matches(defn):
                raise PermissionError(
                    "test specification differs from the frozen approved snapshot"
                )
        if lease.fictional is not (self.ops.context != CONTEXT_OBSERVED):
            raise PermissionError(
                "lease fictional flag does not match the exchange provenance context"
            )
        self._verified_lease = lease

    def admitted_execution_lease(self) -> Any:
        """The verified lease, once the runner consumed and admitted it."""
        lease = self._verified_lease
        if lease is None:
            raise PermissionError(
                "no verified execution lease: direct adapter invocation before "
                "formal lifecycle admission is refused"
            )
        if not lease.consumed or not lease.admitted:
            raise PermissionError(
                "execution lease not yet consumed and admitted by the formal "
                "lifecycle; direct invocation refused"
            )
        ownership = self._verify_ownership()
        if lease.ownership is not ownership or lease.run_id != ownership.run_id:
            raise PermissionError("admitted lease no longer matches sealed ownership")
        return lease

    def declared_test_context(self) -> dict[str, Any]:
        return declared_test_context(self.environment)

    def physical_contact_allowed(self) -> bool:
        """True only for verified genuine non-fictional physical ownership."""
        if self._verified_lease is None or self.ops.context != CONTEXT_OBSERVED:
            return False
        if (
            self.authorisation.contact_mode != "physical"
            or self.authorisation.fictional
            or self.authorisation.path_verification
        ):
            return False
        try:
            self._verify_ownership()
        except PermissionError:
            return False
        return True

    # ---- scope -------------------------------------------------------------

    def validate_run_scope(self, defn: TestDefinition) -> None:
        """Refuse anything but the approved exact RAM: observation spec."""
        validate_formal_observation_scope(
            defn, authorisation=self.authorisation, environment=self.environment
        )

    # ---- stages ------------------------------------------------------------

    def probe_capabilities(self) -> CapabilitySet:
        self._contact(1)
        allowed = self.physical_contact_allowed()
        if not allowed and (
            requires_issued_approval(self.authorisation)
            or self.ops.context == CONTEXT_OBSERVED
        ):
            raise AdmissionError(
                "genuine physical ownership verification failed; fictional "
                "capability fallback refused",
                test_specific=False,
            )
        # Environment is the approved spec's declared test context only.
        return CapabilitySet(
            capabilities=FORMAL_OBSERVATION_CAPABILITIES,
            environment=self.environment,
            fictional=not allowed,
        )

    def read_resources(self) -> ResourceSnapshot:
        self._contact(2)
        # No telemetry is collected: zeros mean "no current telemetry", not
        # measured available memory. Do not fabricate memory figures.
        return ResourceSnapshot(
            free_bytes=0,
            reserve_bytes=0,
            scratch_used_bytes=0,
            volumes={},
            verified=True,  # zeros are explicit "no telemetry", not fabricated figures
        )

    def _retained_baseline_markers(self) -> dict[str, Any]:
        rb = self.retained_baseline
        run_id = getattr(rb, "retained_observed_baseline_run_id", None)
        observed_at = getattr(rb, "retained_baseline_observed_at_utc", None)
        tier = getattr(rb, "retained_baseline_provenance_tier", None)
        if (
            not isinstance(run_id, str)
            or not run_id.strip()
            or not isinstance(observed_at, str)
            or not observed_at.strip()
            or tier != OBSERVED_PROVENANCE_TIER
        ):
            raise ObservationError("retained Observed baseline reference incomplete")
        genuine = self.physical_contact_allowed()
        if genuine:
            pub_tier, pub_source = (
                OBSERVED_PROVENANCE_TIER,
                PHYSICAL_OBSERVATION_PROVENANCE_SOURCE,
            )
        elif self.ops.context == CONTEXT_OFFLINE:
            pub_tier, pub_source = (
                OFFLINE_MCP_PROVENANCE_TIER,
                OFFLINE_MCP_PROVENANCE_SOURCE,
            )
        else:
            pub_tier, pub_source = (
                PATH_VERIFICATION_PROVENANCE_TIER,
                PATH_VERIFICATION_PROVENANCE_SOURCE,
            )
        return {
            "retained_observed_baseline": genuine,
            "historical_evidence": True,
            "current_run_observation": False,
            "retained_baseline_provenance_tier": pub_tier,
            "retained_baseline_provenance_source": pub_source,
            "retained_baseline_run_id": run_id,
            "retained_baseline_observed_at_utc": observed_at,
        }

    def capture_baseline(self) -> BaselineSnapshot:
        """Project the retained baseline — no ``amiga_baseline`` call."""
        self._contact(3)
        try:
            self._retained_markers = self._retained_baseline_markers()
        except ObservationError as e:
            raise BaselineError(str(e)) from None
        snap = BaselineSnapshot(
            free_bytes=0,
            paths=(),
            owned_paths=(),
            environment=self.environment,
            notes=(
                "retained baseline projection; no amiga_baseline call in this run; "
                "historical evidence only; environment is the declared test "
                "context; zero memory means no current telemetry"
            ),
        )
        self.baseline = snap
        return snap

    def public_baseline_metadata(self) -> dict[str, Any] | None:
        if self._retained_markers is None:
            return None
        return {
            "fictional": not bool(self._retained_markers["retained_observed_baseline"]),
            "retained": dict(self._retained_markers),
        }

    def prepare(self, ops: tuple[Operation, ...], *, max_scratch_bytes: int) -> dict[str, Any]:
        del max_scratch_bytes
        self.last_observation = None
        self.last_output = ""
        self._contact(4)
        if ops:
            raise AdapterError("formal observation admits empty prepare only")
        return {"phase": "prepare", "output": "", "paths": [], "owned_paths": []}

    def execute(self, ops: tuple[Operation, ...], *, max_scratch_bytes: int) -> dict[str, Any]:
        del max_scratch_bytes
        self.last_observation = None
        self.last_output = ""
        self._contact(5)
        try:
            self.admitted_execution_lease()
        except PermissionError as e:
            raise ObservationError(
                f"formal observation refused before provider contact: {e}"
            ) from None
        if len(ops) != 1 or ops[0].op.lower() != "observe_directory_listing":
            raise AdapterError(
                "formal observation requires exactly one observe_directory_listing "
                "execute op"
            )
        op = ops[0]
        if op.args.get("path") != "RAM:" or op.args.get("recursive") is not False:
            raise ObservationError(
                "formal observation admits path=RAM: recursive=false only"
            )
        approved = self.approved_specification
        if approved is not None and (
            canonical_operations(ops) != approved.canonical()["execute"]
        ):
            raise ObservationError(
                "formal observation execute operations differ from the frozen "
                "approved specification"
            )
        try:
            listing, public = self.ops.observe_ram_list()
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
        # The mapped listing goes to local-only session retention (never the
        # public lifecycle tree); only the public observation is returned.
        if self.retain_local_listing is not None:
            try:
                self.retain_local_listing(listing)
            except Exception as e:  # noqa: BLE001 — finaliser treats as incomplete
                self.local_listing_error = type(e).__name__
        del listing
        self.last_observation = dict(public)
        return {
            "phase": "execute",
            "output": "",
            "paths": [],
            "owned_paths": [],
            "allocations": {},
            "scratch_used_bytes": 0,
            "free_bytes": 0,
            "observation": dict(public),
        }

    def signal_stage(self, stage: int) -> None:
        self._contact(stage)

    def fetch_evidence(self, kinds: tuple[str, ...]) -> dict[str, Any]:
        self._contact(7)
        del kinds
        return {}

    def cleanup(self, ops: tuple[Operation, ...]) -> dict[str, Any]:
        if ops:
            raise CleanupError("formal observation admits empty cleanup only")
        return {"phase": "cleanup"}

    def cleanup_safe(self) -> tuple[bool, str]:
        return True, "no owned scratch"

    def state_view(self) -> AdapterStateView:
        return AdapterStateView(
            free_bytes=0,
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
        """Provider termination is not target recovery; nothing is verified."""
        return {
            "ok": False,
            "verified": False,
            "note": "recovery checks not verified for formal observation adapter",
        }

    def automatic_recovery_action_counts(self) -> dict[str, int]:
        return {
            "retries": 0,
            "reconnects": 0,
            "recovery_actions": 0,
            "ordinary_requests_after_hold": self.ops.ordinary_requests_after_hold,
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


__all__ = [
    "FORMAL_OBSERVATION_CAPABILITIES",
    "PhysicalFormalObservationAdapter",
    "validate_formal_observation_scope",
]
