"""Restricted physical admission seal (default: physical contact prohibited).

Admits a single authorised operation (``amiga_baseline``, argument-gated
``amiga_list`` on ``RAM:``, or defaults-only ``amiga_screen_text``) under a
durable session authorisation claim.
Host-simulated TLS verification uses FakeAmiga under Increment 4 isolation.
Physical contact remains prohibited by default (ADR-0011 enablement path is
capable of accepting a future valid authorisation but does not execute one
while ``DEFAULT_PHYSICAL_CONTACT_ALLOWED`` is False).

Application-level admission — not a comprehensive security sandbox.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from atestframework.adapt.amigent.adapter import RestrictedAmiGentDiscovery
from atestframework.adapt.amigent.binding import TargetBinding
from atestframework.adapt.amigent.compatibility import RuntimeCompatibilityAssertions
from atestframework.adapt.amigent.list_admission import ADMITTED_LIST_TOOL
from atestframework.adapt.amigent.screen_text_admission import (
    ADMITTED_SCREEN_TEXT_ARGUMENTS,
    ADMITTED_SCREEN_TEXT_TOOL,
)
from atestframework.adapt.amigent.physical_authorisation import (
    CONFINED_APPLICATION_OPERATION,
    PERMITTED_OPERATIONS,
    AdmittedExecutionOwnership,
    IssuedSessionApproval,
    SessionAuthorisation,
    associate_claim_with_run,
    claim_authorisation_durably,
    require_issued_approval_for_nonfictional,
    requires_issued_approval,
    seal_admitted_execution_ownership,
    validate_authorisation_id,
)
from atestframework.adapt.amigent.physical_binding import PhysicalTargetBinding
from atestframework.adapt.amigent.physical_limits import (
    PROVIDER_PROCESS_WALL_S,
    ProviderLifetimeGuard,
    SessionDeadline,
    apply_operation_timeouts,
)
from atestframework.adapt.amigent.physical_network import (
    NetworkAdmissionContract,
    amigent_tls_port,
    parse_endpoint,
)
from atestframework.adapt.amigent.physical_preflight import OperatorPreflightRecord
from atestframework.adapt.amigent.physical_registration import (
    PhysicalRegistrationStore,
    require_registration_admissible,
    validate_session_id,
)
from atestframework.adapt.amigent.physical_session import (
    PhysicalSessionLayout,
    session_evidence_paths,
)
from atestframework.adapt.mcp.isolated_amigent import (
    open_isolated_amigent_stdio_exchange,
)
from atestframework.adapt.mcp.physical_launch import (
    open_restricted_physical_stdio_exchange,
)
from atestframework.capability.classification import CapabilityTier
from atestframework.disposition.store import DispositionStore
from atestframework.persist import atomic_write_json
from atestframework.results.types import InfrastructureOutcome

DEFAULT_PHYSICAL_CONTACT_ALLOWED = False
PHYSICAL_ADMISSION_TEST_ID = "physical:restricted_admission"


@dataclass
class PhysicalAdmissionSession:
    """Sealed single-operation physical (or host-simulated) admission session.

    Sole owner of execution completion across success and failure paths.
    Adapter and exchange are not exposed for single-op bypass.
    """

    authorisation: SessionAuthorisation
    binding: PhysicalTargetBinding
    store: DispositionStore
    evidence_dir: Path
    network: NetworkAdmissionContract
    deadline: SessionDeadline
    run_id: str
    pin_selection: dict[str, Any]
    runtime_identity: dict[str, Any]
    _exchange: Any = field(repr=False)
    _adapter: RestrictedAmiGentDiscovery = field(repr=False)
    _lifetime: ProviderLifetimeGuard = field(repr=False)
    _operation_used: bool = False
    _closed: bool = False
    _final_disposition: dict[str, Any] = field(default_factory=dict)
    provider_termination: dict[str, Any] = field(default_factory=dict)
    interrupt_reason: str | None = None
    # Test hook: inject finalisation evidence persistence failure (admission entry).
    fail_finalisation_persist: bool = False
    _operation_timing: dict[str, Any] = field(default_factory=dict)
    _shutdown_timing: dict[str, Any] = field(default_factory=dict)
    _admission_ownership: AdmittedExecutionOwnership | None = field(
        default=None, repr=False
    )
    _issued_approval: IssuedSessionApproval | None = field(default=None, repr=False)

    @property
    def _baseline_used(self) -> bool:
        # Backward-compatible alias used by existing tests/fixtures.
        return self._operation_used

    @_baseline_used.setter
    def _baseline_used(self, value: bool) -> None:
        self._operation_used = bool(value)

    def physical_contact_allowed(self) -> bool:
        """True only for a non-fictional physical authorisation (not path verification)."""
        return (
            self.authorisation.contact_mode == "physical"
            and not self.authorisation.fictional
            and not self.authorisation.path_verification
        )

    @property
    def adapter(self) -> None:
        raise PermissionError(
            "session adapter is not exposed; use discover_*_once / close"
        )

    @property
    def exchange(self) -> None:
        raise PermissionError(
            "session exchange is not exposed; use discover_*_once / close"
        )

    def _require_single_op(self, expected_operation: str) -> None:
        if self._closed:
            raise PermissionError("session closed")
        permitted = self.authorisation.permitted_operation
        if permitted != expected_operation:
            raise PermissionError(
                f"session contract permits {permitted!r} only; "
                f"refused {expected_operation!r}"
            )
        if self._operation_used:
            raise PermissionError(
                f"single {permitted} already used; additional target requests "
                "require a separate authorisation"
            )

    def _run_timed_operation(self, fn):  # type: ignore[no-untyped-def]
        if self._lifetime.fired or self.deadline.expired():
            self.interrupt_reason = "provider_lifetime_expired_pre_operation"
            raise TimeoutError(
                "physical session lifetime expired before authorised operation; "
                "conservative interrupt, hold, no retry"
            )
        self.deadline.raise_if_expired(phase="before_operation")
        op_budget = self.deadline.capped(float(self.authorisation.baseline_operation_s))
        applied = apply_operation_timeouts(
            exchange=self._exchange, operation_budget_s=op_budget
        )
        self._operation_used = True
        op_started = time.monotonic()
        try:
            outcome = fn()
        except TimeoutError:
            self.interrupt_reason = self.interrupt_reason or "operation_deadline_in_flight"
            raise
        except Exception:
            if self._lifetime.fired:
                self.interrupt_reason = (
                    self.interrupt_reason or "provider_lifetime_expired_in_flight"
                )
            raise
        finally:
            op_elapsed = time.monotonic() - op_started
            self._operation_timing = {
                "elapsed_operation_s": op_elapsed,
                "enforced_budget_s": op_budget,
                "authorised_baseline_operation_s": float(
                    self.authorisation.baseline_operation_s
                ),
                "applied_timeouts": applied,
                "setup_elapsed_before_operation_s": max(
                    0.0, self.deadline.elapsed() - op_elapsed
                ),
                "permitted_operation": self.authorisation.permitted_operation,
                "permitted_arguments": dict(
                    self.authorisation.permitted_arguments or {}
                ),
            }
        return outcome, op_budget, applied, op_started

    def discover_baseline_once(self) -> Any:
        self._require_single_op("amiga_baseline")
        baseline, _budget, _applied, _started = self._run_timed_operation(
            self._adapter.discover_baseline
        )
        from datetime import datetime, timezone

        baseline_dict = (
            baseline.to_dict() if hasattr(baseline, "to_dict") else str(baseline)
        )
        atomic_write_json(
            self.evidence_dir / "baseline_result.json",
            {
                "run_id": self.run_id,
                "session_id": self.authorisation.session_id,
                "framework_target_id": self.authorisation.framework_target_id,
                "observed_at_utc": datetime.now(timezone.utc)
                .replace(microsecond=0)
                .isoformat()
                .replace("+00:00", "Z"),
                "baseline": baseline_dict,
                "lifetime": self._lifetime.to_dict(),
                "operation_timing": dict(self._operation_timing),
            },
        )
        return baseline

    def discover_ram_list_once(self) -> Any:
        """One admitted non-recursive ``amiga_list`` on ``RAM:``."""
        self._require_single_op(ADMITTED_LIST_TOOL)
        # Exact contract arguments + registered machine selector (no substitution).
        expected_args = dict(self.authorisation.permitted_arguments or {})
        if expected_args != {"path": "RAM:", "recursive": False}:
            raise PermissionError(
                "list session contract arguments mismatch: "
                f"expected path=RAM: recursive=False, got {expected_args!r}"
            )
        if self.binding.machine_selector != self.authorisation.machine_selector:
            raise PermissionError(
                "list session machine selector mismatch vs authorisation: "
                f"{self.binding.machine_selector!r} != "
                f"{self.authorisation.machine_selector!r}"
            )
        if self._adapter.binding.machine_selector != self.authorisation.machine_selector:
            raise PermissionError(
                "adapter machine selector mismatch vs authorisation"
            )
        listing, _budget, _applied, _started = self._run_timed_operation(
            self._adapter.discover_ram_list
        )
        # Persist outcome metadata; directory contents remain local/operational.
        listing_dict = listing.to_dict() if hasattr(listing, "to_dict") else {}
        public = {
            "path": listing_dict.get("path"),
            "recursive": listing_dict.get("recursive"),
            "empty_directory": listing_dict.get("empty_directory"),
            "entry_count": len(listing_dict.get("entries") or []),
            "unparsed_line_count": len(listing_dict.get("unparsed_lines") or []),
            "provenance_tier": listing_dict.get("provenance_tier"),
            "provenance_source": listing_dict.get("provenance_source"),
            "interpretation_limits": listing_dict.get("interpretation_limits"),
            # formatted_listing intentionally omitted from summary evidence file name
            # used for association checks; full listing stays in run durable evidence.
            "contents_sensitivity": "operational_local",
        }
        atomic_write_json(
            self.evidence_dir / "list_result.json",
            {
                "run_id": self.run_id,
                "session_id": self.authorisation.session_id,
                "framework_target_id": self.authorisation.framework_target_id,
                "permitted_operation": ADMITTED_LIST_TOOL,
                "permitted_arguments": dict(
                    self.authorisation.permitted_arguments or {}
                ),
                "listing_summary": public,
                "lifetime": self._lifetime.to_dict(),
                "operation_timing": dict(self._operation_timing),
                "connection_time_effects": [
                    "channel_open",
                    "possible_SYSINFO_packing_learn",
                    "possible_COMPRESS_negotiation",
                    "DIR_RAM_non_recursive",
                ],
                "resource_notes": [
                    "directory_enumeration_only",
                    "no_exec",
                    "bounded_response_and_evidence_policies_retained",
                ],
            },
        )
        return listing

    def discover_screen_text_once(self) -> Any:
        """One admitted defaults-only ``amiga_screen_text`` capture."""
        self._require_single_op(ADMITTED_SCREEN_TEXT_TOOL)
        expected_args = dict(self.authorisation.permitted_arguments or {})
        if expected_args != dict(ADMITTED_SCREEN_TEXT_ARGUMENTS):
            raise PermissionError(
                "screen_text session contract arguments mismatch: "
                f"expected defaults-only {ADMITTED_SCREEN_TEXT_ARGUMENTS!r}, "
                f"got {expected_args!r}"
            )
        if self.binding.machine_selector != self.authorisation.machine_selector:
            raise PermissionError(
                "screen_text session machine selector mismatch vs authorisation: "
                f"{self.binding.machine_selector!r} != "
                f"{self.authorisation.machine_selector!r}"
            )
        if self._adapter.binding.machine_selector != self.authorisation.machine_selector:
            raise PermissionError(
                "adapter machine selector mismatch vs authorisation"
            )
        capture, _budget, _applied, _started = self._run_timed_operation(
            self._adapter.discover_screen_text
        )
        capture_dict = capture.to_dict() if hasattr(capture, "to_dict") else {}
        public = (
            capture.public_summary()
            if hasattr(capture, "public_summary")
            else {
                "collection_kind": capture_dict.get("collection_kind"),
                "empty_text": capture_dict.get("empty_text"),
                "window_header_count": capture_dict.get("window_header_count"),
                "row_line_count": capture_dict.get("row_line_count"),
                "char_count": capture_dict.get("char_count"),
                "note_line_count": capture_dict.get("note_line_count"),
                "provenance_tier": capture_dict.get("provenance_tier"),
                "provenance_source": capture_dict.get("provenance_source"),
                "interpretation_limits": capture_dict.get("interpretation_limits"),
                "contents_sensitivity": "operational_local_screen_text",
                "raw_text_redacted": True,
            }
        )
        atomic_write_json(
            self.evidence_dir / "screen_text_result.json",
            {
                "run_id": self.run_id,
                "session_id": self.authorisation.session_id,
                "framework_target_id": self.authorisation.framework_target_id,
                "permitted_operation": ADMITTED_SCREEN_TEXT_TOOL,
                "permitted_arguments": dict(
                    self.authorisation.permitted_arguments or {}
                ),
                "screen_text_summary": public,
                # Local-only full payload (not for public fixtures / CI logs).
                "screen_text_local": capture_dict,
                "lifetime": self._lifetime.to_dict(),
                "operation_timing": dict(self._operation_timing),
                "connection_time_effects": [
                    "channel_open",
                    "possible_SYSINFO_packing_learn",
                    "possible_COMPRESS_negotiation",
                    "TEXT_opcode_32",
                ],
                "resource_notes": [
                    "hooked_front_screen_text_only",
                    "no_screen_socket_takeover",
                    "no_exec",
                    "bounded_response_and_evidence_policies_retained",
                    "screen_content_local_only",
                ],
            },
        )
        return capture

    def refuse_further_target_ops(self, operation: str = "amiga_baseline") -> None:
        raise PermissionError(
            f"refused further target operation {operation!r} after single-op session"
        )

    def _terminate_provider(self) -> dict[str, Any]:
        return terminate_provider_verified(self._exchange, self._lifetime)

    def _validate_outcome_file(
        self, path: Path, *, payload_key: str, label: str
    ) -> dict[str, Any]:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            raise PermissionError(f"{label} unreadable: {e}") from e
        if payload.get("session_id") != self.authorisation.session_id:
            raise PermissionError(f"{label} session_id mismatch")
        if payload.get("framework_target_id") != self.authorisation.framework_target_id:
            raise PermissionError(f"{label} framework_target_id mismatch")
        if payload.get("run_id") != self.run_id:
            raise PermissionError(f"{label} run_id mismatch")
        if payload_key not in payload:
            raise PermissionError(f"{label} missing {payload_key} outcome payload")
        return {
            "path": str(path),
            "session_id": payload.get("session_id"),
            "framework_target_id": payload.get("framework_target_id"),
            "run_id": payload.get("run_id"),
        }

    def _validate_persisted_associations(
        self,
        *,
        require_baseline: bool,
        require_list: bool = False,
        require_screen_text: bool = False,
    ) -> dict[str, Any]:
        """Validate durable result/evidence payloads — not mere file presence."""
        result_path = self.store.runs / self.run_id / "result.json"
        if not result_path.is_file():
            raise PermissionError("mandatory result.json missing")
        try:
            data = json.loads(result_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            raise PermissionError(f"result.json unreadable: {e}") from e
        if not isinstance(data, dict):
            raise PermissionError("result.json must be an object")
        if data.get("run_id") != self.run_id:
            raise PermissionError(
                f"result.json run_id {data.get('run_id')!r} != session run {self.run_id!r}"
            )
        if data.get("target_id") != self.authorisation.framework_target_id:
            raise PermissionError(
                f"result.json target_id {data.get('target_id')!r} != "
                f"{self.authorisation.framework_target_id!r}"
            )
        evidence_paths = list(self._adapter.durable_evidence_paths())
        if not evidence_paths:
            raise PermissionError("mandatory durable evidence paths missing")
        for ep in evidence_paths:
            p = Path(ep)
            if not p.is_file():
                raise PermissionError(f"durable evidence missing: {ep}")
            try:
                ev = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as e:
                raise PermissionError(f"evidence unreadable {ep}: {e}") from e
            if isinstance(ev, dict) and "run_id" in ev and ev.get("run_id") != self.run_id:
                raise PermissionError(
                    f"evidence run_id mismatch in {ep}: {ev.get('run_id')!r}"
                )
        baseline_path = self.evidence_dir / "baseline_result.json"
        list_path = self.evidence_dir / "list_result.json"
        screen_path = self.evidence_dir / "screen_text_result.json"
        baseline_assoc: dict[str, Any] | None = None
        list_assoc: dict[str, Any] | None = None
        screen_assoc: dict[str, Any] | None = None
        if require_baseline:
            if not baseline_path.is_file():
                raise PermissionError(
                    "mandatory baseline_result.json missing for successful collection"
                )
            baseline_assoc = self._validate_outcome_file(
                baseline_path, payload_key="baseline", label="baseline_result"
            )
        elif baseline_path.is_file():
            baseline_assoc = self._validate_outcome_file(
                baseline_path, payload_key="baseline", label="baseline_result"
            )
        if require_list:
            if not list_path.is_file():
                raise PermissionError(
                    "mandatory list_result.json missing for successful collection"
                )
            list_assoc = self._validate_outcome_file(
                list_path, payload_key="listing_summary", label="list_result"
            )
        elif list_path.is_file():
            list_assoc = self._validate_outcome_file(
                list_path, payload_key="listing_summary", label="list_result"
            )
        if require_screen_text:
            if not screen_path.is_file():
                raise PermissionError(
                    "mandatory screen_text_result.json missing for successful collection"
                )
            screen_assoc = self._validate_outcome_file(
                screen_path,
                payload_key="screen_text_summary",
                label="screen_text_result",
            )
        elif screen_path.is_file():
            screen_assoc = self._validate_outcome_file(
                screen_path,
                payload_key="screen_text_summary",
                label="screen_text_result",
            )
        return {
            "result_path": str(result_path),
            "result_run_id": data.get("run_id"),
            "result_target_id": data.get("target_id"),
            "durable_evidence_paths": evidence_paths,
            "baseline_association": baseline_assoc,
            "list_association": list_assoc,
            "screen_text_association": screen_assoc,
            "validated": True,
        }

    def close(self) -> dict[str, Any]:
        """Terminate provider and finalise as sole completion owner.

        Lifetime watchdog stays armed until after termination. Does not complete
        merely because result.json exists. Not target recovery.
        """
        if self._closed:
            return dict(self.provider_termination)
        self._closed = True
        shutdown_started = time.monotonic()
        # Keep lifetime armed through provider termination.
        self.provider_termination = self._terminate_provider()
        shutdown_elapsed = time.monotonic() - shutdown_started
        self._lifetime.stop()
        lifetime_elapsed = self._lifetime.elapsed()
        enforced_deadline = float(self.authorisation.process_wall_s)
        # Overrun past the enforced lifetime deadline (distinct from shutdown wait).
        termination_overrun = max(0.0, lifetime_elapsed - enforced_deadline)
        self._shutdown_timing = {
            "shutdown_elapsed_s": shutdown_elapsed,
            "enforced_deadline_s": enforced_deadline,
            "termination_overrun_s": termination_overrun,
            "lifetime_elapsed_s": lifetime_elapsed,
            "lifetime_fired": bool(self._lifetime.fired),
            "is_target_recovery": False,
            "note": (
                "shutdown_elapsed_s is host provider termination time; "
                "enforced_deadline_s is the authorised lifetime; "
                "termination_overrun_s is elapsed past that deadline. "
                "None of these prove target activity ceased or that the "
                "target recovered."
            ),
        }
        if self._lifetime.fired and not self.interrupt_reason:
            self.interrupt_reason = "provider_lifetime_expired"

        last = self._adapter.last_result()
        result_path = self.store.runs / self.run_id / "result.json"
        marker = self.store._read_marker(self.authorisation.framework_target_id) or {}
        holder_run = marker.get("run_id")
        retain = True
        fully_complete = False
        finalisation_error: str | None = None
        association: dict[str, Any] | None = None
        classification: dict[str, Any] | None = None
        if last is not None:
            classification = {
                "functional": getattr(last.functional, "value", str(last.functional)),
                "infrastructure": getattr(
                    last.infrastructure, "value", str(last.infrastructure)
                ),
                "tainted": bool(last.tainted),
                "messages": list(last.messages),
                "disposition_persist_failed": bool(last.disposition_persist_failed),
            }

        # Successful collection requires the contracted outcome associations.
        op_ok = bool(
            self._operation_used
            and last is not None
            and not self.interrupt_reason
            and not (last.tainted if last is not None else True)
            and last.infrastructure == InfrastructureOutcome.COMPLETED
        )
        permitted = self.authorisation.permitted_operation
        require_baseline = bool(op_ok and permitted == "amiga_baseline")
        require_list = bool(op_ok and permitted == ADMITTED_LIST_TOOL)
        require_screen_text = bool(op_ok and permitted == ADMITTED_SCREEN_TEXT_TOOL)
        try:
            association = self._validate_persisted_associations(
                require_baseline=require_baseline,
                require_list=require_list,
                require_screen_text=require_screen_text,
            )
            associations_ok = True
        except PermissionError as e:
            associations_ok = False
            finalisation_error = str(e)

        successful_operation_collection = (
            last is not None
            and not self.interrupt_reason
            and self.provider_termination.get("verified_exited") is True
            and associations_ok
            and (require_baseline or require_list or require_screen_text)
            and not last.tainted
            and not last.disposition_persist_failed
            and last.infrastructure == InfrastructureOutcome.COMPLETED
            and holder_run == self.run_id
            and not self._adapter.automatic_recovery_action_counts().get(
                "ordinary_requests_after_hold", 0
            )
        )
        # Alias retained for existing disposition consumers.
        successful_baseline_collection = successful_operation_collection
        # Operator post-session operational baseline is never established here.
        operator_operational_baseline_confirmed = False
        # Autonomous discovery (bootstrap / readonly) may complete disposition
        # without continuous supervision. Verified operational baseline is never
        # implied by collection alone.
        autonomous = bool(
            getattr(self.authorisation, "is_autonomous_discovery", lambda: False)()
        )
        requires_pending_physical_confirmation = (
            self.physical_contact_allowed()
            and successful_operation_collection
            and not autonomous
        )

        success_eligible = successful_operation_collection

        # Persist ALL mandatory finalisation evidence BEFORE exclusion release.
        # Authoritative completion record carries the completion indicator —
        # no mandatory post-release amendment.
        self._final_disposition = {
            "run_id": self.run_id,
            "session_id": self.authorisation.session_id,
            "framework_target_id": self.authorisation.framework_target_id,
            "authorisation_id": self.authorisation.authorisation_id,
            "fully_complete": False,
            "completion_authorized": False,
            "interrupt_reason": self.interrupt_reason,
            "result_present": result_path.is_file(),
            "result_associated": bool(association),
            "evidence_associated": bool(association),
            "association_validation": association,
            "durable_evidence_paths": list(self._adapter.durable_evidence_paths()),
            "classification": classification,
            "exclusion_holder_before": self.store.marker_holder_state(
                self.authorisation.framework_target_id
            ),
            "holder_run_id": holder_run,
            "provider_termination": dict(self.provider_termination),
            "pin_selection": dict(self.pin_selection),
            "runtime_identity_digest": self.runtime_identity.get("src_content_digest"),
            "recovery_actions": self._adapter.automatic_recovery_action_counts(),
            "operation_timing": dict(self._operation_timing),
            "shutdown_timing": dict(self._shutdown_timing),
            "is_target_recovery": False,
            "successful_baseline_collection": successful_baseline_collection,
            "pending_operator_physical_confirmation": (
                requires_pending_physical_confirmation
            ),
            "operator_operational_baseline_confirmed": (
                operator_operational_baseline_confirmed
            ),
            "is_verified_operational_baseline": False,
            "physical_clean_disposition_from_collection_alone": False,
            "operation_class": getattr(
                self.authorisation, "operation_class", "supervised_session"
            ),
            "bootstrap_discovery": bool(
                getattr(self.authorisation, "is_bootstrap_discovery", lambda: False)()
            ),
            "autonomous_discovery": autonomous,
            "permitted_operation": permitted,
            "note": (
                "Successful collection and provider exit do not establish "
                "independently verified operational baseline. Autonomous discovery "
                "(bootstrap / readonly) may complete disposition without continuous "
                "supervision; supervised sessions still require separate post-session "
                "confirmation before CLEAN. RAM: listing does not imply write "
                "usability, T: assignment, cleanup safety, or EXEC readiness. "
                "Screen text does not establish Workbench state, OS identity, "
                "or operational readiness."
            ),
        }
        if success_eligible and finalisation_error is None:
            if requires_pending_physical_confirmation:
                # Collection succeeded; ordinary completion / CLEAN withheld.
                self._final_disposition["completion_authorized"] = False
                self._final_disposition["fully_complete"] = False
                self._final_disposition["exclusion_retained"] = False
                self._final_disposition["awaiting_physical_confirmation"] = True
            else:
                self._final_disposition["completion_authorized"] = True
                self._final_disposition["fully_complete"] = True
                self._final_disposition["exclusion_retained"] = False
                self._final_disposition["awaiting_physical_confirmation"] = False
        else:
            self._final_disposition["completion_authorized"] = False
            self._final_disposition["fully_complete"] = False
            self._final_disposition["exclusion_retained"] = True
            self._final_disposition["awaiting_physical_confirmation"] = False
            retain = True

        try:
            if self.fail_finalisation_persist:
                raise OSError("injected finalisation evidence persistence failure")
            atomic_write_json(
                self.evidence_dir / "final_disposition.json", self._final_disposition
            )
            atomic_write_json(
                Path(self.authorisation.authoritative_root)
                / "sessions"
                / self.authorisation.session_id
                / "final_disposition.json",
                self._final_disposition,
            )
            # Re-read to prove durability before release.
            stored = json.loads(
                (self.evidence_dir / "final_disposition.json").read_text(encoding="utf-8")
            )
            if stored.get("run_id") != self.run_id:
                raise OSError("final_disposition.json association mismatch after write")
            if stored.get("completion_authorized") != self._final_disposition[
                "completion_authorized"
            ]:
                raise OSError("final_disposition completion_authorized mismatch")
        except OSError as e:
            finalisation_error = str(e)
            retain = True
            success_eligible = False
            requires_pending_physical_confirmation = False
            self._final_disposition["completion_authorized"] = False
            self._final_disposition["fully_complete"] = False
            self._final_disposition["exclusion_retained"] = True
            self._final_disposition["awaiting_physical_confirmation"] = False
            self._final_disposition["finalisation_error"] = finalisation_error

        if success_eligible and finalisation_error is None:
            try:
                if requires_pending_physical_confirmation:
                    self.store.complete_execution_pending_operator_confirmation(
                        self.authorisation.framework_target_id,
                        self.run_id,
                        session_id=self.authorisation.session_id,
                        authorisation_id=self.authorisation.authorisation_id,
                    )
                    fully_complete = False
                    retain = False
                    self._final_disposition["fully_complete"] = False
                    self._final_disposition["exclusion_retained"] = False
                    self._final_disposition["disposition_after"] = (
                        "PENDING_OPERATOR_CONFIRMATION"
                    )
                else:
                    self.store.complete_execution(
                        self.authorisation.framework_target_id, self.run_id
                    )
                    fully_complete = self.store.is_execution_fully_complete(
                        self.authorisation.framework_target_id, self.run_id
                    )
                    retain = not fully_complete
                    # Authoritative completion is the run marker + prior final_disposition;
                    # holder_after is observational only (not a mandatory amend).
                    self._final_disposition["fully_complete"] = fully_complete
                    self._final_disposition["exclusion_retained"] = retain
            except (OSError, RuntimeError, PermissionError) as e:
                finalisation_error = str(e)
                retain = True
                fully_complete = False
                self._final_disposition["fully_complete"] = False
                self._final_disposition["exclusion_retained"] = True
                self._final_disposition["awaiting_physical_confirmation"] = False
                self._final_disposition["finalisation_error"] = finalisation_error
        else:
            retain = True
            fully_complete = False

        self._final_disposition["finalisation_error"] = finalisation_error
        self._final_disposition["exclusion_holder_after"] = self.store.marker_holder_state(
            self.authorisation.framework_target_id
        )

        self.provider_termination["final_disposition"] = dict(self._final_disposition)
        self.provider_termination["shutdown_timing"] = dict(self._shutdown_timing)
        self.provider_termination["operation_timing"] = dict(self._operation_timing)
        return dict(self.provider_termination)

    def to_dict(self) -> dict[str, Any]:
        return {
            "authorisation": self.authorisation.to_dict(),
            "binding": self.binding.to_dict(),
            "evidence_dir": str(self.evidence_dir),
            "network": self.network.to_dict(),
            "deadline": self.deadline.to_dict(),
            "lifetime": self._lifetime.to_dict(),
            "run_id": self.run_id,
            "pin_selection": dict(self.pin_selection),
            "baseline_used": self._baseline_used,
            "operation_used": self._operation_used,
            "closed": self._closed,
            "provider_termination": self.provider_termination,
            "final_disposition": dict(self._final_disposition),
            "physical_contact_allowed": self.physical_contact_allowed(),
            "default_physical_contact": DEFAULT_PHYSICAL_CONTACT_ALLOWED,
            "permitted_operation": self.authorisation.permitted_operation,
            "permitted_arguments": dict(self.authorisation.permitted_arguments or {}),
            "permitted_operations": sorted(PERMITTED_OPERATIONS),
        }


def refuse_default_physical_admission() -> None:
    raise PermissionError(
        "physical admission refused by default: no session authorisation; "
        f"DEFAULT_PHYSICAL_CONTACT_ALLOWED={DEFAULT_PHYSICAL_CONTACT_ALLOWED}"
    )


def _load_identity(path: Path) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise PermissionError("runtime identity must be a JSON object")
    required = (
        "src_content_digest",
        "package_file",
        "package_version",
        "mcp_version",
    )
    missing = [k for k in required if k not in data]
    if missing:
        raise PermissionError(f"runtime identity missing fields: {missing}")
    return data


def terminate_provider_verified(
    exchange: Any, lifetime: ProviderLifetimeGuard
) -> dict[str, Any]:
    """Terminate the provider and verify process exit. Not target recovery.

    The lifetime watchdog must still be armed when this is called.
    """
    transport = getattr(exchange, "transport", None)
    term: dict[str, Any] = {"verified_exited": False}
    lifetime_fired = bool(lifetime.fired)
    try:
        # On lifetime expiry, force-terminate promptly — do not wait for
        # normal close first.
        if lifetime_fired and transport is not None and hasattr(
            transport, "force_terminate"
        ):
            try:
                transport.force_terminate()
            except Exception:  # noqa: BLE001
                pass
            if hasattr(transport, "verify_terminated"):
                term = transport.verify_terminated(wait_s=5.0)
        else:
            try:
                exchange.close()
            finally:
                if transport is not None and hasattr(transport, "verify_terminated"):
                    term = transport.verify_terminated()
                elif transport is not None:
                    code = transport.poll()
                    term = {
                        "verified_exited": code is not None,
                        "returncode": code,
                        "note": "poll after close; verify_terminated preferred",
                    }
                else:
                    term = {"verified_exited": False, "note": "no transport"}
                if not term.get("verified_exited"):
                    if transport is not None and hasattr(transport, "force_terminate"):
                        transport.force_terminate()
                        if hasattr(transport, "verify_terminated"):
                            term = transport.verify_terminated(wait_s=5.0)
    except Exception as e:  # noqa: BLE001
        term = {"verified_exited": False, "error": f"{type(e).__name__}: {e}"}
        if transport is not None and hasattr(transport, "force_terminate"):
            try:
                transport.force_terminate()
                if hasattr(transport, "verify_terminated"):
                    term = transport.verify_terminated(wait_s=5.0)
            except Exception:  # noqa: BLE001
                pass
    term["is_target_recovery"] = False
    term["is_verified_operational_baseline"] = False
    term["lifetime"] = lifetime.to_dict()
    term["forced_due_to_lifetime"] = lifetime_fired
    return term


def _force_terminate_exchange(exchange: Any) -> None:
    """Prompt process termination on lifetime expiry — do not wait on close()."""
    if exchange is None:
        return
    transport = getattr(exchange, "transport", None)
    if transport is not None and hasattr(transport, "force_terminate"):
        try:
            transport.force_terminate()
            if hasattr(transport, "verify_terminated"):
                transport.verify_terminated(wait_s=5.0)
        except Exception:  # noqa: BLE001
            pass
        return
    # Fallback only when force_terminate is unavailable.
    try:
        exchange.close()
    except Exception:  # noqa: BLE001
        pass


@dataclass(frozen=True)
class _SessionEntry:
    identity: dict[str, Any]
    runtime_interpreter: str
    issued_approval: IssuedSessionApproval | None
    disp: DispositionStore
    host: str
    base_port: int
    network: NetworkAdmissionContract
    pin_selection: dict[str, Any]
    use_physical_launch: bool
    claim_tier: CapabilityTier


def _validate_session_entry(
    *,
    registration: PhysicalRegistrationStore,
    binding: PhysicalTargetBinding,
    authorisation: SessionAuthorisation,
    preflight: OperatorPreflightRecord,
    identity_path: Path,
    isolation_path: Path | None,
    xdg_config_home: Path,
    proposed_fresh_root: Path | None,
    claim_tier: CapabilityTier,
    screen_port: int | None,
) -> _SessionEntry:
    """Validate contract, identity, approval, registration and network pin.

    Shared by single-op admission and formal observation prepare. Creates no
    claim, session directory or execution exclusion.
    """
    use_physical_launch = False
    # Validate identifiers before any claim/evidence directory creation.
    validate_authorisation_id(authorisation.authorisation_id)
    validate_session_id(authorisation.session_id)
    authorisation.assert_matches_binding(binding)
    authorisation.assert_matches_preflight(preflight)
    if requires_issued_approval(authorisation) and preflight.fictional is not False:
        raise PermissionError(
            "non-fictional physical admission refuses fictional preflight"
        )

    if authorisation.contact_mode == "physical":
        if authorisation.path_verification:
            if not authorisation.fictional:
                raise PermissionError(
                    "path_verification authorisation must be fictional"
                )
            use_physical_launch = True
            claim_tier = CapabilityTier.SIMULATED_VERIFICATION
        elif authorisation.fictional:
            raise PermissionError(
                "fictional authorisation cannot enable real physical contact "
                "(use path_verification for simulated physical-launch exercise)"
            )
        else:
            # Real physical path: gated by durable real issuance below.
            use_physical_launch = True
            claim_tier = CapabilityTier.OBSERVED
    elif authorisation.contact_mode == "host_simulated_tls":
        if claim_tier != CapabilityTier.SIMULATED_VERIFICATION:
            claim_tier = CapabilityTier.SIMULATED_VERIFICATION
        if isolation_path is None:
            raise PermissionError(
                "host_simulated_tls requires isolation_path for Increment 4 "
                "isolated launcher"
            )
    else:
        raise PermissionError(
            f"unsupported contact_mode {authorisation.contact_mode!r}"
        )

    if Path(authorisation.authoritative_root).resolve() != registration.root.resolve():
        raise PermissionError(
            "supported session entry requires the configured authoritative "
            "registration root; authorisation authoritative_root mismatch"
        )

    identity = _load_identity(Path(identity_path))
    if authorisation.runtime_identity_digest != str(identity["src_content_digest"]):
        raise PermissionError("authorisation runtime_identity_digest mismatch")
    if authorisation.runtime_package_file != str(identity["package_file"]):
        raise PermissionError("authorisation runtime_package_file mismatch")
    if authorisation.runtime_package_version != str(identity["package_version"]):
        raise PermissionError("authorisation runtime_package_version mismatch")
    if authorisation.runtime_mcp_version != str(identity["mcp_version"]):
        raise PermissionError("authorisation runtime_mcp_version mismatch")

    runtime_interpreter = str(
        Path(
            identity.get("executable")
            or identity.get("candidate_python")
            or ""
        )
        .expanduser()
        .absolute()
    )
    if not runtime_interpreter:
        raise PermissionError(
            "runtime identity must include executable / candidate_python "
            "for session-bound interpreter"
        )
    # Non-fictional physical: durable issued approval required (not object alone).
    # Revalidates proposal / volatile refresh / attestation associations.
    from atestframework.adapt.amigent.physical_authorisation import (
        load_issued_approval_payload,
        revalidate_issued_approval_associations,
    )

    issued_approval = require_issued_approval_for_nonfictional(
        authoritative_root=registration.root,
        authorisation=authorisation,
        runtime_interpreter=runtime_interpreter,
        dedicated_xdg_config_home=xdg_config_home,
    )
    if issued_approval is None:
        # Path-verification FakeAmiga acceptance may carry a durable simulated
        # approval with operator attestation; revalidate when present.
        try:
            payload = load_issued_approval_payload(
                authoritative_root=registration.root,
                authorisation=authorisation,
            )
        except PermissionError:
            payload = None
        if payload is not None:
            issued_approval = revalidate_issued_approval_associations(
                authoritative_root=registration.root,
                authorisation=authorisation,
                runtime_interpreter=runtime_interpreter,
                dedicated_xdg_config_home=xdg_config_home,
                require_attestation=isinstance(
                    payload.get("operator_approval_attestation"), dict
                ),
            )
    if issued_approval is not None:
        if Path(issued_approval.runtime_interpreter).expanduser().absolute() != Path(
            runtime_interpreter
        ):
            raise PermissionError(
                "issued approval runtime_interpreter mismatch vs identity"
            )
        if Path(issued_approval.dedicated_xdg_config_home).resolve() != Path(
            xdg_config_home
        ).resolve():
            raise PermissionError(
                "issued approval dedicated_xdg_config_home mismatch"
            )

    registered = registration.load(binding.framework_target_id)
    authorisation.assert_matches_binding(registered.binding)
    disp = require_registration_admissible(
        store=registration,
        framework_target_id=binding.framework_target_id,
        proposed_fresh_root=proposed_fresh_root,
    )

    host, base_port = parse_endpoint(authorisation.network_endpoint)
    if screen_port is not None and int(screen_port) != base_port:
        raise PermissionError(
            f"screen_port {screen_port} != authorised base port {base_port}"
        )
    effective_screen = base_port

    network = NetworkAdmissionContract(
        contact_mode=authorisation.contact_mode,
        authorised_endpoint=authorisation.network_endpoint,
        tls_certificate_fingerprint=authorisation.tls_certificate_fingerprint,
        path_verification=bool(authorisation.path_verification),
    )
    network.assert_endpoint_match(
        host=host,
        base_port=base_port,
        tls_listen_port=amigent_tls_port(base_port),
    )
    roster_entry = network.assert_roster_resolves(
        xdg_config_home=Path(xdg_config_home),
        machine_selector=authorisation.machine_selector,
        roster_id=authorisation.amigent_roster_id,
    )
    # Actual selected pin from dedicated config (AmiGent selection rules).
    pin_selection = network.assert_selected_pin(
        xdg_config_home=Path(xdg_config_home),
        machine_selector=authorisation.machine_selector,
        roster_id=authorisation.amigent_roster_id,
        roster_entry=roster_entry,
    )
    return _SessionEntry(
        identity=identity,
        runtime_interpreter=runtime_interpreter,
        issued_approval=issued_approval,
        disp=disp,
        host=host,
        base_port=base_port,
        network=network,
        pin_selection=pin_selection,
        use_physical_launch=use_physical_launch,
        claim_tier=claim_tier,
    )


def _claim_and_begin_execution(
    *,
    registration: PhysicalRegistrationStore,
    binding: PhysicalTargetBinding,
    authorisation: SessionAuthorisation,
    preflight: OperatorPreflightRecord,
    entry: _SessionEntry,
    xdg_config_home: Path,
    ctl_port: int,
    test_id: str,
) -> tuple[Path, Path, str, AdmittedExecutionOwnership]:
    """Claim durably, record session evidence, begin exclusive execution once.

    Returns (claim_path, evidence_dir, run_id, sealed admission ownership).
    """
    identity = entry.identity
    runtime_interpreter = entry.runtime_interpreter
    issued_approval = entry.issued_approval
    disp = entry.disp
    host = entry.host
    effective_screen = entry.base_port
    network = entry.network
    pin_selection = entry.pin_selection
    use_physical_launch = entry.use_physical_launch
    claim_path = claim_authorisation_durably(
        authoritative_root=registration.root,
        authorisation=authorisation,
        issued_approval=issued_approval,
    )
    layout = PhysicalSessionLayout(
        authoritative_root=registration.root,
        framework_target_id=binding.framework_target_id,
        session_id=authorisation.session_id,
    )
    evidence = Path(
        session_evidence_paths(layout, require_existing_session_dir=True)[
            "evidence_dir"
        ]
    )
    atomic_write_json(evidence / "preflight.json", preflight.to_dict())
    atomic_write_json(evidence / "binding.json", binding.to_dict())
    atomic_write_json(evidence / "network.json", network.to_dict())
    atomic_write_json(evidence / "runtime_identity.json", identity)
    atomic_write_json(evidence / "pin_selection.json", pin_selection)
    if issued_approval is not None:
        atomic_write_json(evidence / "issued_approval.json", issued_approval.to_dict())
    atomic_write_json(
        evidence / "launch_configuration.json",
        {
            "xdg_config_home": str(Path(xdg_config_home).resolve()),
            "host": host,
            "screen_port": effective_screen,
            "ctl_port": ctl_port,
            "tls_port": amigent_tls_port(effective_screen),
            "require_tls": True,
            "runtime_identity_digest": identity["src_content_digest"],
            "runtime_interpreter": runtime_interpreter,
            "pin_selection": pin_selection,
            "launcher": (
                "open_restricted_physical_stdio_exchange"
                if use_physical_launch
                else "open_isolated_amigent_stdio_exchange"
            ),
            "path_verification": bool(authorisation.path_verification),
            "issued_approval_required": requires_issued_approval(authorisation),
        },
    )

    run_id = disp.begin_execution(binding.framework_target_id, test_id)
    claim_bound = associate_claim_with_run(
        claim_path=claim_path,
        authorisation=authorisation,
        run_id=run_id,
    )
    atomic_write_json(
        evidence / "execution_claim.json",
        {
            "run_id": run_id,
            "test_id": test_id,
            "claim": claim_bound,
        },
    )
    admission_ownership = seal_admitted_execution_ownership(
        authorisation=authorisation,
        run_id=run_id,
        claim_path=claim_path,
        approval=issued_approval,
        runtime_interpreter=runtime_interpreter,
        dedicated_xdg_config_home=xdg_config_home,
    )
    atomic_write_json(
        evidence / "admission_ownership.json",
        {
            "authorisation_id": admission_ownership.authorisation_id,
            "session_id": admission_ownership.session_id,
            "run_id": admission_ownership.run_id,
            "framework_target_id": admission_ownership.framework_target_id,
            "contract_digest": admission_ownership.contract_digest,
            "claim_path": admission_ownership.claim_path,
            "runtime_interpreter": admission_ownership.runtime_interpreter,
            "dedicated_xdg_config_home": (
                admission_ownership.dedicated_xdg_config_home
            ),
            **(
                {
                    "test_specification_digest": (
                        admission_ownership.test_specification_digest
                    )
                }
                if admission_ownership.test_specification_digest
                else {}
            ),
        },
    )
    return claim_path, evidence, run_id, admission_ownership


def open_restricted_physical_admission_session(
    *,
    registration: PhysicalRegistrationStore,
    binding: PhysicalTargetBinding,
    authorisation: SessionAuthorisation,
    preflight: OperatorPreflightRecord,
    identity_path: Path,
    isolation_path: Path | None = None,
    xdg_config_home: Path,
    key: str,
    ctl_port: int,
    proposed_fresh_root: Path | None = None,
    claim_tier: CapabilityTier = CapabilityTier.SIMULATED_VERIFICATION,
    screen_port: int | None = None,
) -> PhysicalAdmissionSession:
    """Seal and open a single-op session under durable authorisation.

    Launch selection:
    - ``host_simulated_tls`` → Increment 4 isolated launcher (unchanged boundary).
    - ``physical`` + ``path_verification`` → restricted physical launcher (loopback
      FakeAmiga exercise; Simulated provenance).
    - ``physical`` + non-fictional → restricted physical launcher only when a
      durable **real** IssuedSessionApproval exists (issuance gate; not a Boolean
      freeze toggle). This increment does not mint that approval.

    Enablement for simulated paths is the issued/path-verification authorisation,
    not a Boolean flag flip. Unsigned / default admission remains refused.
    """
    exchange_holder: dict[str, Any] = {"exchange": None}
    lifetime: ProviderLifetimeGuard | None = None
    use_physical_launch = False

    try:
        if authorisation.is_formal_observation():
            raise PermissionError(
                "formal_observation contracts execute only through "
                "prepare_physical_formal_observation (not single-op discovery)"
            )
        if authorisation.permitted_operation == CONFINED_APPLICATION_OPERATION:
            raise PermissionError(
                "confined_application executes through run_physical_application; "
                "a baseline discovery session is not that authority"
            )
        entry = _validate_session_entry(
            registration=registration,
            binding=binding,
            authorisation=authorisation,
            preflight=preflight,
            identity_path=identity_path,
            isolation_path=isolation_path,
            xdg_config_home=xdg_config_home,
            proposed_fresh_root=proposed_fresh_root,
            claim_tier=claim_tier,
            screen_port=screen_port,
        )
        identity = entry.identity
        disp = entry.disp
        host = entry.host
        effective_screen = entry.base_port
        network = entry.network
        pin_selection = entry.pin_selection
        use_physical_launch = entry.use_physical_launch
        claim_tier = entry.claim_tier
        issued_approval = entry.issued_approval

        _claim_path, evidence, run_id, admission_ownership = (
            _claim_and_begin_execution(
                registration=registration,
                binding=binding,
                authorisation=authorisation,
                preflight=preflight,
                entry=entry,
                xdg_config_home=xdg_config_home,
                ctl_port=ctl_port,
                test_id=PHYSICAL_ADMISSION_TEST_ID,
            )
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

        if use_physical_launch:
            exchange = open_restricted_physical_stdio_exchange(
                authorisation=authorisation,
                identity_path=identity_path,
                xdg_config_home=xdg_config_home,
                screen_port=effective_screen,
                ctl_port=ctl_port,
                key=key,
                host=host,
                admission_ownership=admission_ownership,
                env_extra={"AMIGENT_REQUIRE_TLS": "1"},
                startup_timeout=startup_timeout,
                send_timeout=launch_send,
                start=True,
            )
            evidence_tuple = (str(identity_path),)
        else:
            assert isolation_path is not None
            exchange = open_isolated_amigent_stdio_exchange(
                identity_path=identity_path,
                isolation_path=isolation_path,
                xdg_config_home=xdg_config_home,
                screen_port=effective_screen,
                ctl_port=ctl_port,
                key=key,
                host=host,
                env_extra={"AMIGENT_REQUIRE_TLS": "1"},
                startup_timeout=startup_timeout,
                send_timeout=launch_send,
                start=True,
            )
            evidence_tuple = (str(identity_path), str(isolation_path))
        exchange_holder["exchange"] = exchange
        # If lifetime expired before the reference was available, do not leave
        # the subsequently launched provider running.
        if lifetime.fired or deadline.expired():
            _force_terminate_exchange(exchange)
            raise TimeoutError(
                "provider lifetime expired during setup; launched provider terminated"
            )

        adapter = RestrictedAmiGentDiscovery(
            exchange=exchange,
            store=disp,
            binding=TargetBinding(
                framework_target_id=binding.framework_target_id,
                machine_selector=binding.machine_selector,
                expected_roster_id=binding.amigent_roster_id,
            ),
            runtime_assertions=RuntimeCompatibilityAssertions(
                testing_comms_behaviour=True,
                restricted_profile=True,
                claim_tier=claim_tier,
                evidence=evidence_tuple,
            ),
            evidence_dir=evidence,
            owned_run_id=run_id,
            defer_completion=True,
        )
        if lifetime.fired or deadline.expired():
            raise TimeoutError("provider lifetime expired during setup")
        adapter.assess_compatibility()

        session = PhysicalAdmissionSession(
            authorisation=authorisation,
            binding=binding,
            store=disp,
            evidence_dir=evidence,
            network=network,
            deadline=deadline,
            run_id=run_id,
            pin_selection=pin_selection,
            runtime_identity=identity,
            _exchange=exchange,
            _adapter=adapter,
            _lifetime=lifetime,
            _admission_ownership=admission_ownership,
            _issued_approval=issued_approval,
        )
        atomic_write_json(evidence / "admission_opened.json", session.to_dict())
        return session
    except Exception:
        # Keep lifetime armed until after termination attempt on setup failure.
        _force_terminate_exchange(exchange_holder.get("exchange"))
        if lifetime is not None:
            lifetime.stop()
        raise


# Post-session observation names for the smallest physical confirmation procedure.
POST_SESSION_OBSERVATION_NAMES: tuple[str, ...] = (
    "display_environment",
    "os_identity",
    "memory_and_reserve",
    "responsiveness_and_ram",
    "physical_recovery",
    "hardware_binding",
    "no_concurrent_clients",
)


def finalize_physical_session_confirmation(
    *,
    store: DispositionStore,
    framework_target_id: str,
    session_id: str,
    run_id: str,
    observations: dict[str, dict[str, Any]],
    evidence_dir: Path | None = None,
) -> dict[str, Any]:
    """Record operator post-session observations and complete or retain hold.

    Negative, uncertain or unavailable required observations retain hold.
    Favourable observations never clear pre-existing taint — only
    ``PENDING_OPERATOR_CONFIRMATION`` may become CLEAN through this path.
    """
    from atestframework.disposition.store import TargetDisposition

    missing = [n for n in POST_SESSION_OBSERVATION_NAMES if n not in observations]
    if missing:
        raise PermissionError(
            f"post-session confirmation missing required observations: {missing}"
        )
    assessments: list[dict[str, Any]] = []
    observations_ok = True
    reasons: list[str] = []
    # Empty / token-only affirmative labels are not meaningful recorded observations.
    _empty_affirmative = frozenset(
        {"", "ok", "yes", "adequate", "affirmative", "pass", "good", "fine"}
    )
    for name in POST_SESSION_OBSERVATION_NAMES:
        raw = observations[name]
        if not isinstance(raw, dict):
            raise PermissionError(f"observation {name!r} must be an object")
        availability = str(raw.get("availability") or "").lower()
        assessment = str(raw.get("assessment") or "").lower()
        value = str(raw.get("value") or "")
        entry = {
            "name": name,
            "availability": availability,
            "assessment": assessment,
            "value": value,
        }
        assessments.append(entry)
        if availability in {"unavailable", "uncertain", "negative"}:
            observations_ok = False
            reasons.append(f"{name}={availability}")
        elif availability != "confirmed":
            observations_ok = False
            reasons.append(f"{name}=invalid_availability:{availability}")
        elif assessment in {"inadequate", "uncertain", "negative", "no"}:
            observations_ok = False
            reasons.append(f"{name}=assessment:{assessment}")
        elif assessment not in {"adequate", "yes", "ok", "affirmative"}:
            observations_ok = False
            reasons.append(f"{name}=unrecognised_assessment:{assessment}")
        elif value.strip().lower() in _empty_affirmative or len(value.strip()) < 8:
            observations_ok = False
            reasons.append(f"{name}=empty_or_token_affirmative_label")

    reason = (
        "all required post-session observations affirmative"
        if observations_ok
        else "hold retained: " + "; ".join(reasons)
    )

    # R65: verify target / run / session / authorisation associations before CLEAN.
    marker_path = store.runs / run_id / "marker.json"
    if not marker_path.is_file():
        raise PermissionError(f"post-session confirmation refused: run {run_id!r} missing")
    try:
        run_marker = json.loads(marker_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise PermissionError(f"post-session confirmation run marker unreadable: {e}") from e
    if run_marker.get("target_id") != framework_target_id:
        raise PermissionError(
            "post-session confirmation refused: run target_id mismatch "
            f"(got {run_marker.get('target_id')!r})"
        )
    if run_marker.get("session_id") != session_id:
        raise PermissionError(
            "post-session confirmation refused: run session_id mismatch "
            f"(got {run_marker.get('session_id')!r})"
        )
    authorisation_id = run_marker.get("authorisation_id")
    session_auth_path = (
        Path(store.root) / "sessions" / session_id / "authorisation.json"
    )
    if not session_auth_path.is_file():
        raise PermissionError(
            "post-session confirmation refused: session authorisation evidence missing"
        )
    try:
        session_auth = json.loads(session_auth_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise PermissionError(
            f"post-session confirmation session authorisation unreadable: {e}"
        ) from e
    if not isinstance(session_auth, dict):
        raise PermissionError("session authorisation evidence must be an object")
    if session_auth.get("session_id") != session_id:
        raise PermissionError(
            "post-session confirmation refused: authorisation session_id mismatch"
        )
    if session_auth.get("framework_target_id") != framework_target_id:
        raise PermissionError(
            "post-session confirmation refused: authorisation framework_target_id mismatch"
        )
    if authorisation_id and session_auth.get("authorisation_id") != authorisation_id:
        raise PermissionError(
            "post-session confirmation refused: authorisation_id mismatch vs run marker"
        )

    payload = {
        "framework_target_id": framework_target_id,
        "session_id": session_id,
        "run_id": run_id,
        "authorisation_id": session_auth.get("authorisation_id"),
        "observations": assessments,
        "observations_ok": observations_ok,
        "reason": reason,
    }
    if evidence_dir is not None:
        out = Path(evidence_dir) / "post_session_confirmation.json"
        Path(evidence_dir).mkdir(parents=True, exist_ok=True)
        # Refuse overwrite of another session's confirmation evidence.
        if out.is_file():
            try:
                existing = json.loads(out.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as e:
                raise PermissionError(
                    f"existing post-session confirmation unreadable: {e}"
                ) from e
            if (
                existing.get("session_id") != session_id
                or existing.get("run_id") != run_id
                or existing.get("framework_target_id") != framework_target_id
            ):
                raise PermissionError(
                    "refuse overwrite of another session's post-session confirmation evidence"
                )
        atomic_write_json(out, payload)
        evidence_path = str(out)
    else:
        evidence_path = str(
            store.recovery / f"post-session-{framework_target_id}-{run_id}.json"
        )
        out = Path(evidence_path)
        if out.is_file():
            try:
                existing = json.loads(out.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as e:
                raise PermissionError(
                    f"existing post-session confirmation unreadable: {e}"
                ) from e
            if (
                existing.get("session_id") != session_id
                or existing.get("run_id") != run_id
                or existing.get("framework_target_id") != framework_target_id
            ):
                raise PermissionError(
                    "refuse overwrite of another session's post-session confirmation evidence"
                )
        atomic_write_json(out, payload)

    disposition = store.resolve_pending_operator_confirmation(
        framework_target_id,
        run_id=run_id,
        session_id=session_id,
        observations_ok=observations_ok,
        reason=reason,
        evidence_path=evidence_path,
    )
    return {
        "disposition": disposition.value
        if isinstance(disposition, TargetDisposition)
        else str(disposition),
        "observations_ok": observations_ok,
        "reason": reason,
        "evidence_path": evidence_path,
        "is_verified_operational_baseline": bool(
            observations_ok and disposition == TargetDisposition.CLEAN
        ),
    }


__all__ = [
    "DEFAULT_PHYSICAL_CONTACT_ALLOWED",
    "PHYSICAL_ADMISSION_TEST_ID",
    "POST_SESSION_OBSERVATION_NAMES",
    "PhysicalAdmissionSession",
    "finalize_physical_session_confirmation",
    "open_restricted_physical_admission_session",
    "refuse_default_physical_admission",
]
