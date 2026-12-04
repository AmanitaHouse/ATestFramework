"""Phase 3 physical formal observation: prepare-without-launch and finalise.

``prepare_physical_formal_observation`` validates the complete contract before
any provider launch (registration, retained ReadonlyDiscoveryPreEvidence,
approval/proposal revalidation, runtime/TLS binding, test specification digest
and scope), freezes a private deep snapshot of the approved specification,
claims the authorisation durably, calls ``DispositionStore.begin_execution``
exactly once (the sole run id), seals the admission ownership, opens the
restricted physical exchange with ``start=False`` (consuming the single
provider launch before any subprocess starts), arms the provider lifetime and
seals a ``FormalObservationExecutionLease``.

``PhysicalFormalObservationSession.run`` invokes ``LifecycleRunner`` with that
lease (no nested discovery RunResult; the runner defers completion) and then
always calls ``finalise``. The deferred provider start and the single list
transmission each pass the session lease guard: the lease must be the
session's own, consumed and admitted by the runner, with sealed ownership
still verified, and the prepared launch contract (spec snapshot, approval /
claim / consume associations, retained baseline, runtime identity,
registration, roster, selected TLS pin and dedicated config) must be
unchanged since prepare. Nothing is consumed a second time.

``finalise`` terminates and verifies the provider first (lifetime armed
throughout), validates the persisted result and every evidence payload with
the strict observation validators, persists and re-reads a conservative
``final_disposition.json`` (completion *eligible*, not completed), and only
then calls ``complete_execution``; the record is amended to *completed* only
after the store reports full completion. Any failure is a structured
conservative failure and retains the exclusion. Provider termination is not
target recovery. A functional assertion FAIL with completed infrastructure is
not infrastructure uncertainty.

The mapped listing is retained only as local session evidence
(``sessions/<sid>/evidence/local_listing.json``); it is never written to the
public run tree.

No retries, reconnects or automatic recovery.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from atestframework.adapt.amigent.binding import TargetBinding
from atestframework.adapt.amigent.compatibility import RuntimeCompatibilityAssertions
from atestframework.adapt.amigent.lifecycle_bridge import LifecycleBridgeError
from atestframework.adapt.amigent.observation_privacy import observation_canary_files
from atestframework.adapt.amigent.physical_admission import (
    _claim_and_begin_execution,
    _force_terminate_exchange,
    _load_identity,
    _validate_session_entry,
    terminate_provider_verified,
)
from atestframework.adapt.amigent.physical_authorisation import (
    AdmittedExecutionOwnership,
    IssuedSessionApproval,
    SessionAuthorisation,
    approval_path,
    provider_launch_consume_path,
    requires_issued_approval,
    revalidate_issued_approval_associations,
    verify_admitted_execution_ownership,
)
from atestframework.adapt.amigent.physical_binding import PhysicalTargetBinding
from atestframework.adapt.amigent.physical_formal_observation_adapter import (
    PhysicalFormalObservationAdapter,
    declared_test_context,
    validate_formal_observation_scope,
)
from atestframework.adapt.amigent.physical_limits import (
    PROVIDER_PROCESS_WALL_S,
    ProviderLifetimeGuard,
    SessionDeadline,
    apply_operation_timeouts,
)
from atestframework.adapt.amigent.physical_network import NetworkAdmissionContract
from atestframework.adapt.amigent.physical_preflight import (
    OperatorPreflightRecord,
    ReadonlyDiscoveryPreEvidence,
    _resolve_retained_baseline_path,
    load_readonly_discovery_pre_evidence,
    validate_readonly_discovery_pre_evidence_for_authorisation,
)
from atestframework.adapt.amigent.physical_registration import (
    PhysicalRegistrationStore,
)
from atestframework.adapt.mcp.physical_launch import (
    open_restricted_physical_stdio_exchange,
)
from atestframework.adapt.observation import (
    OBSERVED_PROVENANCE_TIER,
    PATH_VERIFICATION_PROVENANCE_SOURCE,
    PATH_VERIFICATION_PROVENANCE_TIER,
    PHYSICAL_OBSERVATION_PROVENANCE_SOURCE,
    ObservationError,
    bind_observation_to_request,
    build_observation_retrieved_evidence,
    build_public_baseline_payload,
    observation_supports_exact_count_assertions,
    retained_baseline_markers_from_payload,
    validate_public_directory_listing_observation,
)
from atestframework.adapt.protocol import AdapterStateView
from atestframework.capability.classification import CapabilityTier
from atestframework.disposition.store import DispositionStore
from atestframework.lifecycle.lease import (
    FormalObservationExecutionLease,
    seal_formal_observation_execution_lease,
)
from atestframework.lifecycle.runner import LifecycleRunner, evaluate_assertions
from atestframework.model.digest import (
    FrozenTestSpecification,
    freeze_test_specification,
    test_specification_digest,
)
from atestframework.model.types import TestDefinition
from atestframework.persist import atomic_write_json
from atestframework.results.types import InfrastructureOutcome, RunResult
from atestframework.validate.validate import validate_test_definition

FORMAL_OBSERVATION_DEFAULT_ENVIRONMENT = "workbench"
REQUIRED_SUCCESS_EVIDENCE = (
    "03_baseline.json",
    "05_execute.json",
    "05_directory_listing_observation.json",
    "06_assertions.json",
    "07_retrieved.json",
)
LOCAL_LISTING_FILE = "local_listing.json"
LISTING_RETENTION_POLICY = {
    "raw_listing_retained": "local_session_evidence_only",
    "location": f"sessions/<session_id>/evidence/{LOCAL_LISTING_FILE}",
    "public_run_tree": "never",
    "contents_sensitivity": "operational_local",
}
LAUNCH_GUARD_PHASES = ("provider_start", "list")


class FinalisationFailure(Exception):
    """Structured conservative finalisation failure (exclusion retained)."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail

    def to_dict(self) -> dict[str, str]:
        return {"code": self.code, "detail": self.detail[:300]}


def _sha256_file(path: Path) -> str | None:
    if not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dedicated_config_digest(xdg_config_home: Path) -> str:
    """Digest of the dedicated ``<XDG_CONFIG_HOME>/amigent`` tree (names + bytes)."""
    root = Path(xdg_config_home) / "amigent"
    h = hashlib.sha256()
    if not root.is_dir():
        h.update(b"<absent>")
        return h.hexdigest()
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix().encode()
        if p.is_file():
            h.update(b"F\0" + rel + b"\0" + hashlib.sha256(p.read_bytes()).digest())
        elif p.is_dir():
            h.update(b"D\0" + rel + b"\0")
    return h.hexdigest()


def _json_roundtrip(value: Any) -> Any:
    return json.loads(json.dumps(value))


@dataclass
class PhysicalFormalObservationSession:
    """One prepared formal observation run; the finaliser is the sole completion owner."""

    authorisation: SessionAuthorisation
    binding: PhysicalTargetBinding
    store: DispositionStore
    evidence_dir: Path
    network: NetworkAdmissionContract
    deadline: SessionDeadline
    run_id: str
    pin_selection: dict[str, Any]
    runtime_identity: dict[str, Any]
    retained_baseline: ReadonlyDiscoveryPreEvidence
    _spec: FrozenTestSpecification = field(repr=False)
    _lease: FormalObservationExecutionLease = field(repr=False)
    _exchange: Any = field(repr=False)
    _lifetime: ProviderLifetimeGuard = field(repr=False)
    _ownership: AdmittedExecutionOwnership = field(repr=False)
    _registration: PhysicalRegistrationStore = field(repr=False)
    _identity_path: Path = field(repr=False)
    _xdg: Path = field(repr=False)
    # Prepare-time snapshot of the launch contract (R90 drift detection).
    _launch_snapshot: dict[str, Any] = field(default_factory=dict, repr=False)
    _issued_approval: IssuedSessionApproval | None = field(default=None, repr=False)
    _adapter: PhysicalFormalObservationAdapter | None = field(default=None, repr=False)
    _runner_invoked: bool = False
    _closed: bool = False
    _termination: dict[str, Any] | None = None
    _final_disposition: dict[str, Any] = field(default_factory=dict)
    _operation_timing: dict[str, Any] = field(default_factory=dict)
    _launch_revalidations: list[dict[str, Any]] = field(default_factory=list)
    interrupt_reason: str | None = None
    # Test hook: inject finalisation evidence persistence failure.
    fail_finalisation_persist: bool = False

    @property
    def lease(self) -> FormalObservationExecutionLease:
        return self._lease

    @property
    def adapter(self) -> PhysicalFormalObservationAdapter:
        assert self._adapter is not None
        return self._adapter

    @property
    def test_definition(self) -> TestDefinition:
        """The frozen approved specification (deep read-only snapshot)."""
        return self._spec.definition

    @property
    def specification(self) -> FrozenTestSpecification:
        return self._spec

    @property
    def genuine_physical(self) -> bool:
        return requires_issued_approval(self.authorisation)

    @property
    def final_disposition(self) -> dict[str, Any]:
        return dict(self._final_disposition)

    @property
    def launch_revalidations(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self._launch_revalidations]

    @property
    def local_listing_path(self) -> Path:
        return self.evidence_dir / LOCAL_LISTING_FILE

    @property
    def _root(self) -> Path:
        return Path(self.authorisation.authoritative_root).resolve()

    # ---- hooks used by the adapter ------------------------------------------

    def _pre_transmission_guard(self, phase: str) -> None:
        if self._closed:
            raise PermissionError("formal observation session already finalised")
        if self._lifetime.fired or self.deadline.expired():
            self.interrupt_reason = self.interrupt_reason or (
                f"provider_lifetime_expired_before_{phase}"
            )
            raise TimeoutError(
                f"physical session lifetime expired before {phase}; "
                "conservative interrupt, hold, no retry"
            )
        if phase == "list":
            budget = self.deadline.capped(float(self.authorisation.baseline_operation_s))
            applied = apply_operation_timeouts(
                exchange=self._exchange, operation_budget_s=budget
            )
            self._operation_timing = {
                "enforced_budget_s": budget,
                "applied_timeouts": applied,
                "setup_elapsed_before_operation_s": self.deadline.elapsed(),
                "permitted_operation": self.authorisation.permitted_operation,
                "permitted_arguments": dict(self.authorisation.permitted_arguments),
            }

    def _lease_guard(self, phase: str) -> None:
        """Admitted current-run lease + unchanged launch contract, or refuse."""
        try:
            if self._closed:
                raise PermissionError("formal observation session already finalised")
            lease = self.adapter.admitted_execution_lease()
            if lease is not self._lease:
                raise PermissionError(
                    "admitted execution lease is not this session's lease"
                )
            checks = self._revalidate_launch_contract()
        except Exception as e:  # noqa: BLE001 — every refusal fails closed
            self._launch_revalidations.append(
                {"phase": phase, "ok": False, "reason": str(e)[:300]}
            )
            raise LifecycleBridgeError(
                f"formal observation refused before {phase}: {e}"
            ) from None
        self._launch_revalidations.append({"phase": phase, "ok": True, "checks": checks})

    def _revalidate_launch_contract(self) -> list[str]:
        """R90: the prepared contract is unchanged. Never consumes anything."""
        auth = self.authorisation
        snap = self._launch_snapshot
        root = self._root
        lease = self._lease

        # Frozen specification: bytes, digest and durable approved copy.
        self._spec.revalidate(auth.test_specification_digest)
        if lease.test_specification_digest != self._spec.digest:
            raise PermissionError("lease test specification digest differs from snapshot")
        spec_record = json.loads(
            (self.evidence_dir / "approved_test_specification.json").read_text(
                encoding="utf-8"
            )
        )
        if spec_record != {
            "test_specification_digest": self._spec.digest,
            "canonical_test_specification": self._spec.canonical(),
        }:
            raise PermissionError("approved_test_specification.json drifted")

        # Sealed ownership, claim, exclusion and run marker.
        ownership = verify_admitted_execution_ownership(
            authorisation=auth,
            admission_ownership=self._ownership,
            identity=self.runtime_identity,
            expected_xdg_config_home=self._xdg,
        )
        if not (ownership.run_id == lease.run_id == self.run_id):
            raise PermissionError("lease / ownership / session run_id mismatch")
        if Path(ownership.claim_path).resolve() != Path(lease.claim_path).resolve():
            raise PermissionError("lease claim_path differs from sealed ownership")

        # Claim + consume marker unchanged since prepare (no second consume).
        claim_path = Path(lease.claim_path)
        if claim_path.read_bytes() != snap["claim_bytes"]:
            raise PermissionError("durable execution claim changed since prepare")
        claim = json.loads(snap["claim_bytes"])
        if claim.get("provider_launch_consumed") is not True:
            raise PermissionError("claim does not record the consumed provider launch")
        consume = provider_launch_consume_path(claim_path)
        if not consume.is_file() or consume.read_bytes() != snap["consume_bytes"]:
            raise PermissionError("provider launch consume marker changed since prepare")
        consumed = json.loads(snap["consume_bytes"])
        for key, expected in (
            ("run_id", self.run_id),
            ("authorisation_id", auth.authorisation_id),
            ("session_id", auth.session_id),
            ("contract_digest", auth.contract_digest()),
            ("framework_target_id", auth.framework_target_id),
            ("claim_path", str(claim_path.resolve())),
            ("provider_launch_consumed", True),
        ):
            if consumed.get(key) != expected:
                raise PermissionError(f"consume marker {key} association mismatch")

        # Approval: unchanged durable record, still valid associations.
        ap = approval_path(root, auth.authorisation_id)
        if snap["approval_bytes"] is None:
            if ap.exists() or requires_issued_approval(auth):
                raise PermissionError("approval association changed since prepare")
        else:
            if not ap.is_file() or ap.read_bytes() != snap["approval_bytes"]:
                raise PermissionError("issued approval changed since prepare")
            payload = json.loads(snap["approval_bytes"])
            record = revalidate_issued_approval_associations(
                authoritative_root=root,
                authorisation=auth,
                runtime_interpreter=snap["runtime_interpreter"],
                dedicated_xdg_config_home=self._xdg,
                require_attestation=requires_issued_approval(auth)
                or isinstance(payload.get("operator_approval_attestation"), dict),
            )
            if record.status != "claimed":
                raise PermissionError(
                    f"issued approval status {record.status!r} is not claimed"
                )
            if requires_issued_approval(auth) and (
                record.simulated_issuance or record.unit_test_nominal_only
            ):
                raise PermissionError("issued approval is not a real issuance record")

        # Retained baseline reference and evidence.
        retained = load_readonly_discovery_pre_evidence(
            authoritative_root=root, session_id=auth.session_id
        )
        if retained.to_dict() != self.retained_baseline.to_dict():
            raise PermissionError("retained ReadonlyDiscoveryPreEvidence changed")
        validate_readonly_discovery_pre_evidence_for_authorisation(
            retained,
            authorisation_volatile_digest=auth.volatile_session_refresh_digest,
            authoritative_root=root,
            authorisation=auth,
        )
        if self._retained_baseline_file_digest() != snap["retained_baseline_sha256"]:
            raise PermissionError("retained baseline evidence changed since prepare")

        # Runtime identity, registration, roster, pin and dedicated config.
        if _load_identity(self._identity_path) != self.runtime_identity:
            raise PermissionError("runtime identity changed since prepare")
        registered = self._registration.load(self.binding.framework_target_id)
        if registered.binding.to_dict() != self.binding.to_dict():
            raise PermissionError("registered binding changed since prepare")
        auth.assert_matches_binding(registered.binding)
        roster_entry = self.network.assert_roster_resolves(
            xdg_config_home=self._xdg,
            machine_selector=auth.machine_selector,
            roster_id=auth.amigent_roster_id,
        )
        pin = self.network.assert_selected_pin(
            xdg_config_home=self._xdg,
            machine_selector=auth.machine_selector,
            roster_id=auth.amigent_roster_id,
            roster_entry=roster_entry,
        )
        if pin != self.pin_selection:
            raise PermissionError("selected TLS pin changed since prepare")
        if dedicated_config_digest(self._xdg) != snap["dedicated_config_sha256"]:
            raise PermissionError("dedicated AmiGent config drifted since prepare")
        return [
            "frozen_specification",
            "admitted_ownership",
            "claim_and_consume_unchanged",
            "approval_associations",
            "retained_baseline",
            "runtime_identity",
            "registration",
            "roster_and_selected_pin",
            "dedicated_config",
        ]

    def _retained_baseline_file_digest(self) -> str | None:
        path = _resolve_retained_baseline_path(
            authoritative_root=self._root,
            evidence_ref=self.retained_baseline.retained_baseline_evidence_ref,
            require_file=False,
        )
        return _sha256_file(path)

    def _retain_local_listing(self, listing: Any) -> None:
        """Write the mapped listing to local session evidence only."""
        if self._closed:
            raise PermissionError("formal observation session already finalised")
        atomic_write_json(
            self.local_listing_path,
            {
                "run_id": self.run_id,
                "session_id": self.authorisation.session_id,
                "framework_target_id": self.authorisation.framework_target_id,
                "test_specification_digest": self._spec.digest,
                **LISTING_RETENTION_POLICY,
                "listing": listing.to_dict(),
            },
        )

    def _terminate_once(self) -> dict[str, Any]:
        """Terminate + verify the provider once (lifetime stays armed)."""
        if self._termination is None:
            self._termination = terminate_provider_verified(
                self._exchange, self._lifetime
            )
        return dict(self._termination)

    # ---- execution -----------------------------------------------------------

    def run(self) -> tuple[RunResult | None, dict[str, Any]]:
        """Run the approved spec under the lease, then always finalise."""
        if self._runner_invoked:
            raise PermissionError(
                "formal observation session already ran; one runner invocation "
                "per prepared session"
            )
        self._runner_invoked = True
        result: RunResult | None = None
        try:
            self._spec.revalidate(self.authorisation.test_specification_digest)
            runner = LifecycleRunner(
                self.store,
                self.adapter,
                target_id=self.authorisation.framework_target_id,
            )
            result = runner.run(self._spec.definition, execution_lease=self._lease)
        finally:
            final = self.finalise(result)
        return result, final

    # ---- finalisation ----------------------------------------------------------

    def _expected_observation_provenance(self) -> tuple[str, str]:
        if self.genuine_physical:
            return OBSERVED_PROVENANCE_TIER, PHYSICAL_OBSERVATION_PROVENANCE_SOURCE
        return PATH_VERIFICATION_PROVENANCE_TIER, PATH_VERIFICATION_PROVENANCE_SOURCE

    def _read_json(self, path: Path, label: str) -> Any:
        if not path.is_file():
            raise FinalisationFailure("evidence_missing", f"{label} missing")
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
            raise FinalisationFailure(
                "evidence_unreadable", f"{label} unreadable: {type(e).__name__}"
            ) from None

    def _evidence_payload(self, ev_dir: Path, file_name: str) -> Any:
        stage = int(file_name[:2])
        name = file_name[3:-len(".json")]
        envelope = self._read_json(ev_dir / file_name, file_name)
        if not isinstance(envelope, dict) or set(envelope) != {
            "name",
            "stage",
            "payload",
            "note",
        }:
            raise FinalisationFailure(
                "evidence_malformed", f"{file_name} envelope malformed"
            )
        if envelope.get("name") != name or envelope.get("stage") != stage:
            raise FinalisationFailure(
                "evidence_malformed", f"{file_name} name/stage association mismatch"
            )
        return envelope["payload"]

    def _verify_associations(self, result: RunResult | None) -> dict[str, Any]:
        """Result, outcome dimensions, lease, spec, claim and consume associations."""
        auth = self.authorisation
        run_dir = self.store.runs / self.run_id
        if result is None:
            raise FinalisationFailure("result_missing", "no lifecycle RunResult")
        if not (run_dir / "result.json").is_file():
            raise FinalisationFailure("result_missing", "mandatory result.json missing")
        data = self._read_json(run_dir / "result.json", "result.json")
        if not isinstance(data, dict):
            raise FinalisationFailure("evidence_malformed", "result.json not an object")
        for key, expected in (
            ("run_id", self.run_id),
            ("target_id", auth.framework_target_id),
            ("test_id", self._spec.definition.id),
        ):
            if data.get(key) != expected:
                raise FinalisationFailure(
                    "association_mismatch", f"result.json {key} association mismatch"
                )
        expected_result = _json_roundtrip(result.to_dict())
        if data != expected_result:
            differing = sorted(
                k
                for k in set(data) | set(expected_result)
                if data.get(k) != expected_result.get(k)
            )
            raise FinalisationFailure(
                "result_mismatch",
                f"persisted result.json differs from the run in {differing}",
            )

        try:
            self._spec.revalidate(auth.test_specification_digest)
        except PermissionError as e:
            raise FinalisationFailure("spec_mismatch", str(e)) from None
        if self._lease.test_specification_digest != self._spec.digest:
            raise FinalisationFailure("spec_mismatch", "lease digest differs from spec")
        spec_record = self._read_json(
            self.evidence_dir / "approved_test_specification.json",
            "approved_test_specification.json",
        )
        if spec_record != {
            "test_specification_digest": self._spec.digest,
            "canonical_test_specification": self._spec.canonical(),
        }:
            raise FinalisationFailure(
                "spec_mismatch", "approved_test_specification.json differs from snapshot"
            )

        public_lease = self._lease.to_public_dict()
        if self._read_json(run_dir / "execution_lease.json", "lease record") != (
            public_lease
        ):
            raise FinalisationFailure(
                "association_mismatch", "execution_lease.json association mismatch"
            )
        if self._read_json(
            self.evidence_dir / "formal_observation_lease.json", "session lease record"
        ) != {**public_lease, "claim_path": self._lease.claim_path}:
            raise FinalisationFailure(
                "association_mismatch", "formal_observation_lease.json mismatch"
            )
        if not (self._lease.consumed and self._lease.admitted):
            raise FinalisationFailure(
                "association_mismatch", "execution lease was not consumed and admitted"
            )

        claim_path = Path(self._lease.claim_path)
        claim = self._read_json(claim_path, "execution claim")
        consume = self._read_json(
            provider_launch_consume_path(claim_path), "provider launch consume marker"
        )
        if not isinstance(claim, dict) or not isinstance(consume, dict):
            raise FinalisationFailure("evidence_malformed", "claim/consume not objects")
        common = (
            ("authorisation_id", auth.authorisation_id),
            ("session_id", auth.session_id),
            ("contract_digest", auth.contract_digest()),
            ("framework_target_id", auth.framework_target_id),
            ("run_id", self.run_id),
        )
        for key, expected in (
            *common,
            ("status", "claimed"),
            ("test_specification_digest", self._spec.digest),
            ("provider_launch_consumed", True),
        ):
            if claim.get(key) != expected:
                raise FinalisationFailure(
                    "association_mismatch", f"claim {key} association mismatch"
                )
        for key, expected in (
            *common,
            ("claim_path", str(claim_path.resolve())),
            ("provider_launch_consumed", True),
        ):
            if consume.get(key) != expected:
                raise FinalisationFailure(
                    "association_mismatch", f"consume marker {key} association mismatch"
                )
        if self._launch_snapshot.get("approval_bytes") is not None:
            approval = self._read_json(
                approval_path(self._root, auth.authorisation_id), "issued approval"
            )
            if not isinstance(approval, dict) or approval.get("status") != "claimed":
                raise FinalisationFailure(
                    "association_mismatch", "issued approval is not claimed"
                )
            if approval.get("contract_digest") != auth.contract_digest():
                raise FinalisationFailure(
                    "association_mismatch", "issued approval contract_digest mismatch"
                )
        return {
            "result_run_id": data.get("run_id"),
            "result_target_id": data.get("target_id"),
            "result_test_id": data.get("test_id"),
            "outcome_dimensions_match": True,
            "lease_associated": True,
            "spec_associated": True,
            "claim_associated": True,
            "consume_associated": True,
        }

    def _verify_success_evidence(self, result: RunResult) -> dict[str, Any]:
        """Strict validation of every success payload against spec and observation."""
        run_dir = self.store.runs / self.run_id
        ev_dir = run_dir / "evidence"
        defn = self._spec.definition
        genuine = self.genuine_physical

        if result.evidence_completeness.value != "COMPLETE":
            raise FinalisationFailure(
                "evidence_incomplete",
                f"evidence completeness {result.evidence_completeness.value}",
            )
        index = self._read_json(run_dir / "evidence_index.json", "evidence_index.json")
        if not isinstance(index, list):
            raise FinalisationFailure("evidence_malformed", "evidence index not a list")
        indexed: set[str] = set()
        for entry in index:
            if not isinstance(entry, dict) or entry.get("status") != "durably_persisted":
                raise FinalisationFailure(
                    "evidence_incomplete", "evidence index entry not durably persisted"
                )
            name = entry.get("payload_file")
            if not isinstance(name, str):
                raise FinalisationFailure("evidence_malformed", "index payload_file")
            indexed.add(name)
        present = {p.name for p in ev_dir.iterdir()} if ev_dir.is_dir() else set()
        if present != indexed:
            raise FinalisationFailure(
                "evidence_incomplete",
                "evidence files differ from the index "
                f"(unindexed {sorted(present - indexed)}, "
                f"missing {sorted(indexed - present)})",
            )
        missing = [n for n in REQUIRED_SUCCESS_EVIDENCE if n not in indexed]
        if missing:
            raise FinalisationFailure("evidence_missing", f"required evidence {missing}")
        for name in sorted(indexed):
            self._evidence_payload(ev_dir, name)

        execute = defn.execute[0]
        tier, source = self._expected_observation_provenance()
        try:
            exe = self._evidence_payload(ev_dir, "05_execute.json")
            if not isinstance(exe, dict) or set(exe) != {
                "phase",
                "operation",
                "observation",
            } or (exe["phase"], exe["operation"]) != (
                "execute",
                "observe_directory_listing",
            ):
                raise FinalisationFailure(
                    "evidence_malformed", "05_execute payload malformed"
                )
            requested = {
                "requested_path": execute.args.get("path"),
                "requested_recursive": execute.args.get("recursive"),
            }
            obs_exec = bind_observation_to_request(exe["observation"], **requested)
            obs_file = bind_observation_to_request(
                self._evidence_payload(
                    ev_dir, "05_directory_listing_observation.json"
                ),
                **requested,
            )
            in_memory = self.adapter.last_observation
            if in_memory is None:
                raise FinalisationFailure(
                    "observation_mismatch", "no in-memory run observation"
                )
            in_memory = validate_public_directory_listing_observation(in_memory)
        except ObservationError as e:
            raise FinalisationFailure("evidence_malformed", str(e)) from None
        if (obs_file["provenance_tier"], obs_file["provenance_source"]) != (
            tier,
            source,
        ):
            raise FinalisationFailure(
                "observation_mismatch",
                "observation provenance does not match the exchange context",
            )

        kinds = {e.kind for e in defn.evidence}
        base = self._evidence_payload(ev_dir, "03_baseline.json")
        try:
            markers = retained_baseline_markers_from_payload(base)
            validated_base = build_public_baseline_payload(
                free_bytes=base.get("free_bytes") if isinstance(base, dict) else None,
                paths=base.get("paths") if isinstance(base, dict) else None,
                owned_paths=base.get("owned_paths") if isinstance(base, dict) else None,
                environment=base.get("environment") if isinstance(base, dict) else None,
                fictional=base.get("fictional") if isinstance(base, dict) else None,
                retained=markers,
                allow_observed_retained=genuine,
            )
            retrieved = self._evidence_payload(ev_dir, "07_retrieved.json")
            if not isinstance(retrieved, dict):
                raise ObservationError("07_retrieved payload must be an object")
            expected_retrieved = build_observation_retrieved_evidence(
                observation=obs_file,
                baseline=validated_base,
                include_observation="directory_listing_observation" in kinds,
                include_baseline="baseline" in kinds,
                allow_observed_retained=genuine,
            )
        except ObservationError as e:
            raise FinalisationFailure("evidence_malformed", str(e)) from None
        if validated_base != base:
            raise FinalisationFailure(
                "baseline_mismatch", "03_baseline has non-canonical content"
            )

        rb = self.retained_baseline
        expected_markers = {
            "retained_observed_baseline": genuine,
            "historical_evidence": True,
            "current_run_observation": False,
            "retained_baseline_provenance_tier": tier,
            "retained_baseline_provenance_source": source,
            "retained_baseline_run_id": rb.retained_observed_baseline_run_id,
            "retained_baseline_observed_at_utc": rb.retained_baseline_observed_at_utc,
        }
        if markers != expected_markers:
            raise FinalisationFailure(
                "baseline_mismatch",
                "retained baseline markers differ from the retained reference",
            )
        if rb.retained_observed_baseline_run_id == self.run_id:
            raise FinalisationFailure(
                "baseline_mismatch", "retained baseline cannot be the current run"
            )
        if base.get("environment") != defn.environment or base.get("fictional") is (
            genuine
        ):
            raise FinalisationFailure(
                "baseline_mismatch", "baseline environment/fictional mismatch"
            )
        try:
            current = load_readonly_discovery_pre_evidence(
                authoritative_root=self._root,
                session_id=self.authorisation.session_id,
            )
            if current.to_dict() != rb.to_dict():
                raise PermissionError("retained pre-evidence changed")
            if (
                self._retained_baseline_file_digest()
                != self._launch_snapshot["retained_baseline_sha256"]
            ):
                raise PermissionError("retained baseline evidence changed")
        except (PermissionError, OSError, ValueError) as e:
            raise FinalisationFailure("baseline_mismatch", str(e)) from None
        if retrieved != expected_retrieved:
            raise FinalisationFailure(
                "observation_mismatch",
                "07_retrieved differs from the authoritative observation/baseline",
            )
        if not (obs_exec == obs_file == in_memory):
            raise FinalisationFailure(
                "observation_mismatch",
                "observation differs across stage-5 execute, dedicated file and run",
            )

        assertion = self._evidence_payload(ev_dir, "06_assertions.json")
        if not isinstance(assertion, dict) or set(assertion) != {"passed", "detail"}:
            raise FinalisationFailure("assertion_mismatch", "06_assertions malformed")
        if any(
            a.kind
            in {"observation_entry_count_equals", "observation_empty_directory_equals"}
            for a in defn.assertions
        ) and not observation_supports_exact_count_assertions(obs_file):
            raise FinalisationFailure(
                "assertion_mismatch", "exact assertions on an incomplete listing"
            )
        view = AdapterStateView(
            free_bytes=0, paths=(), owned_paths=(), last_output="", scratch_used_bytes=0
        )
        passed, detail = evaluate_assertions(defn, "", view, observation=obs_file)
        if assertion != {"passed": passed, "detail": detail}:
            raise FinalisationFailure(
                "assertion_mismatch",
                "06_assertions differs from re-evaluation against spec and observation",
            )
        if result.functional.value != ("PASS" if passed else "FAIL"):
            raise FinalisationFailure(
                "assertion_mismatch", "functional verdict differs from assertions"
            )
        stage6 = [s for s in result.stages if s.stage == 6]
        if len(stage6) != 1 or stage6[0].detail != detail or stage6[0].status != (
            "completed" if passed else "failed"
        ):
            raise FinalisationFailure(
                "assertion_mismatch", "stage-6 record differs from assertions"
            )

        listing = self._read_json(self.local_listing_path, "local listing")
        if self.adapter.local_listing_error is not None:
            raise FinalisationFailure(
                "local_listing_missing",
                f"local listing retention failed: {self.adapter.local_listing_error}",
            )
        inner = listing.get("listing") if isinstance(listing, dict) else None
        if (
            not isinstance(inner, dict)
            or listing.get("run_id") != self.run_id
            or listing.get("session_id") != self.authorisation.session_id
            or inner.get("path") != execute.args.get("path")
            or inner.get("recursive") is not False
            or not isinstance(inner.get("entries"), list)
            or len(inner["entries"]) != obs_file["entry_count"]
        ):
            raise FinalisationFailure(
                "local_listing_missing",
                "local listing not associated with this run's observation",
            )
        return {
            "required_evidence": list(REQUIRED_SUCCESS_EVIDENCE),
            "indexed_evidence": sorted(indexed),
            "observation_equal_across_stages": True,
            "assertions_reverified": True,
            "functional_verdict_verified": True,
            "retained_baseline_verified": True,
            "local_listing_retained": True,
        }

    def _persist_final_record(self, record: dict[str, Any]) -> None:
        """Write both durable copies and re-read them exactly; else OSError."""
        if self.fail_finalisation_persist:
            raise OSError("injected finalisation evidence persistence failure")
        targets = (
            self.evidence_dir / "final_disposition.json",
            self._root / "sessions" / self.authorisation.session_id
            / "final_disposition.json",
        )
        expected = _json_roundtrip(record)
        for path in targets:
            atomic_write_json(path, record)
        for path in targets:
            try:
                stored = json.loads(path.read_text(encoding="utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as e:
                raise OSError(f"final_disposition.json unreadable after write: {e}")
            if stored != expected:
                raise OSError("final_disposition.json differs after write")

    def finalise(self, result: RunResult | None = None) -> dict[str, Any]:
        """Sole completion owner. Idempotent; never retries or recovers."""
        if self._closed:
            return dict(self._final_disposition)
        self._closed = True
        shutdown_started = time.monotonic()
        termination = self._terminate_once()
        shutdown_elapsed = time.monotonic() - shutdown_started
        self._lifetime.stop()
        if self._lifetime.fired and not self.interrupt_reason:
            self.interrupt_reason = "provider_lifetime_expired"

        target = self.authorisation.framework_target_id
        try:
            marker = self.store._read_marker(target) or {}
        except Exception:  # noqa: BLE001
            marker = {}
        holder_run = marker.get("run_id")
        ops = self.adapter.ops
        tool_calls = list(ops.tool_calls)
        recovery = self.adapter.automatic_recovery_action_counts()

        classification: dict[str, Any] | None = None
        infra_completed = False
        if result is not None:
            classification = {
                "functional": result.functional.value,
                "infrastructure": result.infrastructure.value,
                "cleanup": result.cleanup.value,
                "tainted": bool(result.tainted),
                "disposition_persist_failed": bool(result.disposition_persist_failed),
                "evidence_completeness": result.evidence_completeness.value,
            }
            infra_completed = (
                result.infrastructure == InfrastructureOutcome.COMPLETED
                and not result.tainted
                and not result.disposition_persist_failed
            )

        failure: FinalisationFailure | None = None
        association: dict[str, Any] | None = None
        evidence_check: dict[str, Any] | None = None
        try:
            association = self._verify_associations(result)
            if infra_completed:
                assert result is not None
                evidence_check = self._verify_success_evidence(result)
        except FinalisationFailure as e:
            failure = e
        except Exception as e:  # noqa: BLE001 — unexpected → conservative
            failure = FinalisationFailure(
                "finalisation_validation_error", type(e).__name__
            )

        canary_files: list[str] = []
        try:
            canary_files = observation_canary_files(self.store.runs / self.run_id)
        except Exception as e:  # noqa: BLE001
            failure = failure or FinalisationFailure(
                "privacy_scan_failed", type(e).__name__
            )
        if canary_files:
            failure = failure or FinalisationFailure(
                "privacy_canary_present",
                "privacy canary present in persisted public run tree",
            )

        launch_ok = {
            r["phase"] for r in self._launch_revalidations if r.get("ok") is True
        } >= set(LAUNCH_GUARD_PHASES) and all(
            r.get("ok") is True for r in self._launch_revalidations
        )
        eligible = bool(
            infra_completed
            and failure is None
            and association is not None
            and evidence_check is not None
            and launch_ok
            and not self.interrupt_reason
            and termination.get("verified_exited") is True
            and holder_run == self.run_id
            and tool_calls == ["amiga_list"]
            and recovery.get("ordinary_requests_after_hold", 0) == 0
        )

        functional = result.functional.value if result is not None else None
        self._final_disposition = {
            "run_id": self.run_id,
            "session_id": self.authorisation.session_id,
            "framework_target_id": target,
            "authorisation_id": self.authorisation.authorisation_id,
            "test_id": self._spec.definition.id,
            "test_specification_digest": self._lease.test_specification_digest,
            "contract_digest": self._lease.contract_digest,
            "operation_class": self.authorisation.operation_class,
            "genuine_physical": self.genuine_physical,
            "path_verification": bool(self.authorisation.path_verification),
            "declared_test_context": declared_test_context(
                self._spec.definition.environment
            ),
            # Completion eligibility is not completion: the store has not
            # completed or released anything when this record is first written.
            "completion_eligible": eligible,
            "completion_authorized": eligible,
            "completion_state": (
                "eligible_pending_completion" if eligible else "not_eligible"
            ),
            "authoritative_completion": False,
            "fully_complete": False,
            "exclusion_retained": True,
            "physical_session_success": False,
            "functional_verdict": functional,
            "functional_verdict_verified": evidence_check is not None,
            "interrupt_reason": self.interrupt_reason,
            "classification": classification,
            "functional_fail_is_infrastructure_uncertainty": False,
            "result_associated": association is not None,
            "association_validation": association,
            "evidence_validation": evidence_check,
            "finalisation_failure": failure.to_dict() if failure else None,
            "finalisation_error": str(failure)[:300] if failure else None,
            "launch_revalidation": self.launch_revalidations,
            "public_tree_canary_files": canary_files,
            "listing_retention": dict(LISTING_RETENTION_POLICY),
            "local_listing_present": self.local_listing_path.is_file(),
            "tool_calls": tool_calls,
            "fresh_baseline_tool_calls": tool_calls.count("amiga_baseline"),
            "recovery_actions": recovery,
            "holder_run_id": holder_run,
            "exclusion_holder_before": self.store.marker_holder_state(target),
            "provider_termination": dict(termination),
            "startup_termination": ops.startup_termination,
            "shutdown_elapsed_s": shutdown_elapsed,
            "operation_timing": dict(self._operation_timing),
            "retained_baseline_run_id": (
                self.retained_baseline.retained_observed_baseline_run_id
            ),
            "is_target_recovery": False,
            "is_verified_operational_baseline": False,
            "note": (
                "Provider termination is not target recovery. A functional "
                "assertion FAIL with completed infrastructure is not "
                "infrastructure uncertainty. The listing verifies integration and "
                "request association only, not RAM: inventory correctness. "
                "Environment is the declared test context, not verified "
                "Workbench state; zero resource values mean no current telemetry."
            ),
        }
        record = self._final_disposition

        def _fail(code: str, detail: str) -> None:
            nonlocal failure
            failure = failure or FinalisationFailure(code, detail)
            record["finalisation_failure"] = failure.to_dict()
            record["finalisation_error"] = str(failure)[:300]

        try:
            self._persist_final_record(record)
        except OSError as e:
            _fail("final_record_persist_failed", str(e))
            eligible = False
            record["completion_eligible"] = False
            record["completion_authorized"] = False
            record["completion_state"] = "not_eligible"

        if eligible:
            try:
                self.store.complete_execution(target, self.run_id)
                fully = self.store.is_execution_fully_complete(target, self.run_id)
            except Exception as e:  # noqa: BLE001 — completion failure holds
                fully = False
                _fail("completion_record_failed", f"{type(e).__name__}: {e}")
                record["completion_state"] = "completion_failed"
            else:
                if not fully:
                    _fail(
                        "completion_unverified",
                        "store did not report full completion and release",
                    )
                    record["completion_state"] = "completion_unverified"
            holder_after = self.store.marker_holder_state(target)
            record["exclusion_holder_after"] = holder_after
            record["exclusion_retained"] = holder_after is not None
            if fully:
                record["authoritative_completion"] = True
                record["fully_complete"] = True
                record["completion_state"] = "completed"
                record["physical_session_success"] = failure is None
            try:
                self._persist_final_record(record)
            except OSError as e:
                # The durable copy still says eligible_pending_completion (it
                # never claims completion it cannot confirm).
                _fail("final_record_amend_failed", str(e))
                record["physical_session_success"] = False
                record["durable_record_state"] = "eligible_pending_completion"
        else:
            record["exclusion_holder_after"] = self.store.marker_holder_state(target)
        return dict(record)

    def to_dict(self) -> dict[str, Any]:
        return {
            "authorisation": self.authorisation.to_dict(),
            "binding": self.binding.to_dict(),
            "evidence_dir": str(self.evidence_dir),
            "network": self.network.to_dict(),
            "deadline": self.deadline.to_dict(),
            "lifetime": self._lifetime.to_dict(),
            "run_id": self.run_id,
            "lease": self._lease.to_public_dict(),
            "test_specification_digest": self._spec.digest,
            "pin_selection": dict(self.pin_selection),
            "genuine_physical": self.genuine_physical,
            "declared_test_context": declared_test_context(
                self._spec.definition.environment
            ),
            "listing_retention": dict(LISTING_RETENTION_POLICY),
            "launch_guard_phases": list(LAUNCH_GUARD_PHASES),
            "runner_invoked": self._runner_invoked,
            "closed": self._closed,
            "provider_launch_consumed": True,
            "provider_started": bool(getattr(self._exchange, "_started", False)),
        }


def prepare_physical_formal_observation(
    *,
    registration: PhysicalRegistrationStore,
    binding: PhysicalTargetBinding,
    authorisation: SessionAuthorisation,
    preflight: OperatorPreflightRecord,
    test_definition: TestDefinition,
    identity_path: Path,
    xdg_config_home: Path,
    key: str,
    ctl_port: int,
    environment: str = FORMAL_OBSERVATION_DEFAULT_ENVIRONMENT,
    proposed_fresh_root: Path | None = None,
    screen_port: int | None = None,
    raw: dict | None = None,
) -> PhysicalFormalObservationSession:
    """Prepare one formal observation run without launching the provider.

    Every validation runs before the durable claim; the provider launch is
    consumed (``start=False``) only after ``begin_execution``. On any failure
    after ``begin_execution`` the exclusion is retained (fail closed).
    """
    exchange_holder: dict[str, Any] = {"exchange": None}
    lifetime: ProviderLifetimeGuard | None = None
    try:
        validate_test_definition(test_definition, raw=raw)
        # Private deep snapshot: later caller mutation cannot reach the run.
        spec = freeze_test_specification(test_definition)
        if not authorisation.is_formal_observation():
            raise PermissionError(
                "formal observation requires a formal_observation contract "
                "(discovery-only contracts do not authorise formal execution)"
            )
        if authorisation.contact_mode != "physical":
            raise PermissionError("formal observation requires contact_mode='physical'")
        if spec.digest != authorisation.test_specification_digest or (
            test_specification_digest(spec.definition) != spec.digest
        ):
            raise PermissionError(
                "test specification digest mismatch vs approved contract "
                "(substituted specification refused before launch)"
            )
        validate_formal_observation_scope(
            spec.definition, authorisation=authorisation, environment=environment
        )
        xdg = Path(xdg_config_home).resolve()
        entry = _validate_session_entry(
            registration=registration,
            binding=binding,
            authorisation=authorisation,
            preflight=preflight,
            identity_path=identity_path,
            isolation_path=None,
            xdg_config_home=xdg_config_home,
            proposed_fresh_root=proposed_fresh_root,
            claim_tier=CapabilityTier.SIMULATED_VERIFICATION,
            screen_port=screen_port,
        )
        if not entry.use_physical_launch:
            raise PermissionError("formal observation requires the physical launcher")
        retained = load_readonly_discovery_pre_evidence(
            authoritative_root=registration.root,
            session_id=authorisation.session_id,
        )
        validate_readonly_discovery_pre_evidence_for_authorisation(
            retained,
            authorisation_volatile_digest=authorisation.volatile_session_refresh_digest,
            authoritative_root=registration.root,
            authorisation=authorisation,
        )
        root = registration.root.resolve()
        launch_snapshot: dict[str, Any] = {
            "dedicated_config_sha256": dedicated_config_digest(xdg),
            "retained_baseline_sha256": _sha256_file(
                _resolve_retained_baseline_path(
                    authoritative_root=root,
                    evidence_ref=retained.retained_baseline_evidence_ref,
                    require_file=False,
                )
            ),
            "runtime_interpreter": entry.runtime_interpreter,
        }

        claim_path, evidence, run_id, ownership = _claim_and_begin_execution(
            registration=registration,
            binding=binding,
            authorisation=authorisation,
            preflight=preflight,
            entry=entry,
            xdg_config_home=xdg_config_home,
            ctl_port=ctl_port,
            test_id=spec.definition.id,
        )
        atomic_write_json(
            evidence / "approved_test_specification.json",
            {
                "test_specification_digest": spec.digest,
                "canonical_test_specification": spec.canonical(),
            },
        )

        deadline = SessionDeadline(wall_seconds=float(authorisation.process_wall_s))
        startup_timeout = deadline.capped(min(45.0, PROVIDER_PROCESS_WALL_S / 4))
        launch_send = deadline.capped(float(authorisation.baseline_operation_s))

        def _force() -> None:
            _force_terminate_exchange(exchange_holder.get("exchange"))

        lifetime = ProviderLifetimeGuard(
            wall_seconds=float(authorisation.process_wall_s),
            force_terminate=_force,
        )
        lifetime.start()

        # Consumes the single provider launch before any subprocess starts.
        exchange = open_restricted_physical_stdio_exchange(
            authorisation=authorisation,
            identity_path=identity_path,
            xdg_config_home=xdg_config_home,
            screen_port=entry.base_port,
            ctl_port=ctl_port,
            key=key,
            host=entry.host,
            admission_ownership=ownership,
            env_extra={"AMIGENT_REQUIRE_TLS": "1"},
            startup_timeout=startup_timeout,
            send_timeout=launch_send,
            start=False,
        )
        exchange_holder["exchange"] = exchange

        resolved_claim = Path(claim_path).resolve()
        launch_snapshot["claim_bytes"] = resolved_claim.read_bytes()
        launch_snapshot["consume_bytes"] = provider_launch_consume_path(
            resolved_claim
        ).read_bytes()
        ap = approval_path(root, authorisation.authorisation_id)
        launch_snapshot["approval_bytes"] = ap.read_bytes() if ap.is_file() else None

        genuine = requires_issued_approval(authorisation)
        lease = seal_formal_observation_execution_lease(
            run_id=run_id,
            target_id=binding.framework_target_id,
            test_id=spec.definition.id,
            test_specification_digest=spec.digest,
            authorisation_id=authorisation.authorisation_id,
            session_id=authorisation.session_id,
            contract_digest=authorisation.contract_digest(),
            claim_path=str(resolved_claim),
            ownership=ownership,
            ownership_record=str(evidence / "admission_ownership.json"),
            fictional=not genuine,
            authoritative_root=str(root),
        )
        atomic_write_json(
            evidence / "formal_observation_lease.json",
            {**lease.to_public_dict(), "claim_path": lease.claim_path},
        )
        atomic_write_json(
            registration.root / "runs" / run_id / "execution_lease.json",
            lease.to_public_dict(),
        )

        session = PhysicalFormalObservationSession(
            authorisation=authorisation,
            binding=binding,
            store=entry.disp,
            evidence_dir=evidence,
            network=entry.network,
            deadline=deadline,
            run_id=run_id,
            pin_selection=entry.pin_selection,
            runtime_identity=entry.identity,
            retained_baseline=retained,
            _spec=spec,
            _lease=lease,
            _exchange=exchange,
            _lifetime=lifetime,
            _ownership=ownership,
            _registration=registration,
            _identity_path=Path(identity_path),
            # As supplied to prepare: pin selection records paths under it.
            _xdg=Path(xdg_config_home),
            _launch_snapshot=launch_snapshot,
            _issued_approval=entry.issued_approval,
        )
        session._adapter = PhysicalFormalObservationAdapter(
            exchange=exchange,
            binding=TargetBinding(
                framework_target_id=binding.framework_target_id,
                machine_selector=binding.machine_selector,
                expected_roster_id=binding.amigent_roster_id,
            ),
            authorisation=authorisation,
            retained_baseline=retained,
            admission_ownership=ownership,
            environment=environment,
            runtime_assertions=RuntimeCompatibilityAssertions(
                testing_comms_behaviour=True,
                restricted_profile=True,
                claim_tier=(
                    CapabilityTier.OBSERVED
                    if genuine
                    else CapabilityTier.SIMULATED_VERIFICATION
                ),
                evidence=(str(identity_path),),
            ),
            pre_transmission_guard=session._pre_transmission_guard,
            lease_guard=session._lease_guard,
            on_startup_failure=session._terminate_once,
            approved_specification=spec,
            retain_local_listing=session._retain_local_listing,
        )
        atomic_write_json(evidence / "formal_observation_opened.json", session.to_dict())
        return session
    except Exception:
        # Lifetime stays armed until after the termination attempt.
        _force_terminate_exchange(exchange_holder.get("exchange"))
        if lifetime is not None:
            lifetime.stop()
        raise


__all__ = [
    "FORMAL_OBSERVATION_DEFAULT_ENVIRONMENT",
    "FinalisationFailure",
    "LISTING_RETENTION_POLICY",
    "LOCAL_LISTING_FILE",
    "PhysicalFormalObservationSession",
    "dedicated_config_digest",
    "prepare_physical_formal_observation",
]
