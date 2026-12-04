"""Restricted AmiGent discovery adapter (host-only Increment 2/3).

Implements ``TargetDiscovery`` with durable DispositionStore exclusion for
discovery runs. Supports simulated, captured-fixture and optional stdio
exchanges. Does not perform automatic retries, reconnects, fallback transports,
or post-loss probes. Physical contact remains prohibited.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from atestframework.adapt.amigent.admission import assess_operation_admission
from atestframework.adapt.amigent.baseline_map import (
    BaselineIdentityError,
    BaselineMappingError,
    map_amiga_baseline,
)
from atestframework.adapt.amigent.binding import TargetBinding
from atestframework.adapt.amigent.compatibility import (
    RuntimeCompatibilityAssertions,
    assess_restricted_compatibility,
)
from atestframework.adapt.amigent.failures import (
    FailureClassification,
    classify_provider_failure,
    host_baseline_processing_failure,
    identity_uncertainty,
)
from atestframework.adapt.amigent.list_admission import (
    ADMITTED_LIST_PATH,
    ADMITTED_LIST_TOOL,
    assess_amiga_list_arguments,
)
from atestframework.adapt.amigent.list_map import (
    ListMappingError,
    ProviderIndependentListing,
    map_amiga_list,
)
from atestframework.adapt.amigent.screen_text_admission import (
    ADMITTED_SCREEN_TEXT_ARGUMENTS,
    ADMITTED_SCREEN_TEXT_TOOL,
    assess_amiga_screen_text_arguments,
)
from atestframework.adapt.amigent.screen_text_map import (
    ProviderIndependentScreenText,
    ScreenTextMappingError,
    map_amiga_screen_text,
)
from atestframework.adapt.amigent.screen_text_privacy import (
    public_failure_category,
    public_failure_message,
)
from atestframework.adapt.mcp.baseline_extract import (
    BaselineExtractionError,
    extract_baseline_or_error,
)
from atestframework.adapt.mcp.list_extract import (
    ListExtractionError,
    extract_list_or_error,
)
from atestframework.adapt.mcp.screen_text_extract import (
    ScreenTextExtractionError,
    extract_screen_text_or_error,
)
from atestframework.adapt.mcp.captured import CapturedFixtureExchange
from atestframework.adapt.mcp.evidence_limits import BoundedPayload, bound_jsonable
from atestframework.adapt.mcp.exchange import McpError, McpErrorKind, McpExchange
from atestframework.adapt.mcp.simulated import SimulatedMcpExchange
from atestframework.adapt.mcp.isolated_amigent import (
    is_authorised_isolated_amigent_exchange,
)
from atestframework.adapt.mcp.stdio import is_authorised_fixture_exchange
from atestframework.capability.baseline import ProviderIndependentBaseline
from atestframework.capability.classification import CapabilityTier
from atestframework.capability.contracts import CompatibilityAssessment
from atestframework.disposition.store import DispositionStore
from atestframework.persist import atomic_write_json
from atestframework.results.types import (
    EvidenceCompleteness,
    FunctionalVerdict,
    InfrastructureOutcome,
    RunResult,
)

DISCOVERY_TEST_ID = "discovery:restricted_baseline_inspect"

_COMMS_OUTCOMES = frozenset({
    InfrastructureOutcome.COMMUNICATIONS_LOST,
    InfrastructureOutcome.INTERRUPTED,
})


class RestrictedAdapterError(Exception):
    """Adapter-level refusal or mapped provider failure."""

    def __init__(
        self,
        message: str,
        *,
        classification: FailureClassification | None = None,
        result: RunResult | None = None,
    ) -> None:
        super().__init__(message)
        self.classification = classification
        self.result = result


@dataclass
class RestrictedAmiGentDiscovery:
    """Optional restricted discovery adapter behind an injectable MCP exchange."""

    exchange: McpExchange
    store: DispositionStore
    binding: TargetBinding
    # Independently established assertions for non-simulated exchanges.
    runtime_assertions: RuntimeCompatibilityAssertions | None = None
    # Optional mirror root; mirrors are nested under <mirror>/<run_id>/ and never
    # overwrite another run's files.
    evidence_dir: Path | None = None
    # Test hooks (host harness only).
    fail_evidence_persist: bool = False
    # Fail evidence writes whose kind is in this set (R46 blocked-path coverage).
    fail_evidence_persist_kinds: tuple[str, ...] = ()
    # Fail the first matching kind once, then allow subsequent persistence.
    fail_evidence_persist_kinds_once: tuple[str, ...] = ()
    fail_result_persist: bool = False
    retry_attempts: int = 0
    reconnect_attempts: int = 0
    fallback_transport_attempts: int = 0
    post_loss_probe_attempts: int = 0
    ordinary_requests_after_hold: int = 0
    _compatibility: CompatibilityAssessment | None = field(default=None, repr=False)
    _held_for_comms: bool = False
    _preserved_evidence: list[dict[str, Any]] = field(default_factory=list, repr=False)
    _last_result: RunResult | None = field(default=None, repr=False)
    _active_run_id: str | None = field(default=None, repr=False)
    # Run-specific durable evidence accounting (reset each discover_baseline).
    _run_durable_evidence_paths: list[str] = field(default_factory=list, repr=False)
    _all_durable_evidence_paths: list[str] = field(default_factory=list, repr=False)
    _run_evidence_truncated: bool = False
    _once_failed_kinds: set[str] = field(default_factory=set, repr=False)
    # Physical admission may pre-acquire exclusion and defer completion until
    # final disposition is established (R58). Ordinary discovery leaves these None/False.
    owned_run_id: str | None = None
    defer_completion: bool = False

    @property
    def target_id(self) -> str:
        return self.binding.framework_target_id

    def physical_contact_allowed(self) -> bool:
        return False

    def _is_fixture_exchange(self) -> bool:
        if isinstance(self.exchange, CapturedFixtureExchange):
            return True
        return is_authorised_fixture_exchange(self.exchange)

    def _is_isolated_amigent_exchange(self) -> bool:
        return is_authorised_isolated_amigent_exchange(self.exchange)

    def _is_restricted_physical_exchange(self) -> bool:
        from atestframework.adapt.mcp.physical_launch import (
            is_authorised_restricted_physical_exchange,
        )

        return is_authorised_restricted_physical_exchange(self.exchange)

    def _provenance_tier(self) -> CapabilityTier:
        # Fixture / simulated paths remain Simulated verification.
        # Isolated AmiGent→FakeAmiga baseline/behavioural evidence is always
        # Simulated verification (R49): caller claim_tier cannot elevate it to
        # Exposed or Observed. MCP interface enumeration may separately record
        # Exposed in compatibility assessment when configuration is verified.
        # Restricted physical path-verification exchanges are Simulated.
        # Real physical exchanges use the caller claim_tier (never auto-elevate
        # to Observed solely from provider exit).
        if isinstance(self.exchange, SimulatedMcpExchange) or self._is_fixture_exchange():
            return CapabilityTier.SIMULATED_VERIFICATION
        if self._is_isolated_amigent_exchange():
            return CapabilityTier.SIMULATED_VERIFICATION
        if self._is_restricted_physical_exchange():
            exch = self.exchange
            if getattr(exch, "path_verification", False):
                return CapabilityTier.SIMULATED_VERIFICATION
            if self.runtime_assertions is not None:
                return self.runtime_assertions.claim_tier
            return CapabilityTier.SIMULATED_VERIFICATION
        if self.runtime_assertions is not None:
            return self.runtime_assertions.claim_tier
        return CapabilityTier.SIMULATED_VERIFICATION

    def _baseline_provenance_source(self) -> str:
        """Attest the evidence path for baseline mapping (not elevatable by tier alone)."""
        if isinstance(self.exchange, SimulatedMcpExchange) or self._is_fixture_exchange():
            return "offline_simulated_mcp"
        if self._is_isolated_amigent_exchange():
            return "isolated_amigent_fakeamiga"
        if self._is_restricted_physical_exchange():
            if getattr(self.exchange, "path_verification", False):
                return "restricted_physical_path_verification"
            return "restricted_physical_observation"
        return "restricted_mcp_exchange"

    def _require_exchange(self) -> McpExchange:
        if isinstance(self.exchange, SimulatedMcpExchange):
            return self.exchange
        if isinstance(self.exchange, CapturedFixtureExchange):
            return self.exchange
        if is_authorised_fixture_exchange(self.exchange):
            return self.exchange
        if is_authorised_isolated_amigent_exchange(self.exchange):
            return self.exchange
        if self._is_restricted_physical_exchange():
            return self.exchange
        raise RestrictedAdapterError(
            "exchange is not admitted by the restricted discovery execution "
            "boundary; forged authorised flags or arbitrary subprocess commands "
            "do not admit AmiGent or physical targets (use "
            "open_fixture_stdio_exchange, open_isolated_amigent_stdio_exchange, "
            "or open_restricted_physical_stdio_exchange)"
        )

    @staticmethod
    def _brief(text: str, *, limit: int = 500) -> str:
        """Bound text used in disposition reasons / result messages (not raw dumps)."""
        text = text or ""
        if len(text) <= limit:
            return text
        return text[:limit] + "…[detail truncated]"

    def _entry_guard(self, *, allow_metadata: bool) -> None:
        del allow_metadata
        if self._held_for_comms:
            self.ordinary_requests_after_hold += 1
            raise RestrictedAdapterError(
                "communications-loss hold active; ordinary target operations "
                "refused until recovery boundary satisfied",
                classification=classify_provider_failure(
                    "AMIGENT_TESTING_ERR=held AMIGENT_TESTING: this Amiga is held "
                    "after a communications loss",
                    error_kind=McpErrorKind.TOOL_ERROR,
                ),
            )
        ok, reason = self.store.is_admissible(self.target_id)
        if not ok:
            # Physical admission may hold discovery exclusion from open through
            # final disposition; owned active runs remain admissible to this adapter.
            if self.owned_run_id and "in-progress" in reason:
                marker = self.store._read_marker(self.target_id) or {}
                if (
                    marker.get("run_id") == self.owned_run_id
                    and self.store.marker_holder_state(self.target_id) == "active"
                ):
                    return
            self.ordinary_requests_after_hold += 1
            raise RestrictedAdapterError(
                f"durable disposition refuses discovery: {reason}",
                classification=classify_provider_failure(
                    "AMIGENT_TESTING_ERR=held AMIGENT_TESTING: this Amiga is held "
                    f"after a communications loss; {reason}",
                    error_kind=McpErrorKind.TOOL_ERROR,
                ),
            )

    def assess_compatibility(self) -> CompatibilityAssessment:
        self._entry_guard(allow_metadata=True)
        exchange = self._require_exchange()
        assessment = assess_restricted_compatibility(
            exchange, runtime_assertions=self.runtime_assertions
        )
        self._compatibility = assessment
        self._preserved_evidence.append(
            {
                "kind": "compatibility_assessment",
                "assessment": assessment.to_dict(),
                "claim_tier": self._provenance_tier().value,
                "durable": False,
            }
        )
        return assessment

    def discover_baseline(self) -> ProviderIndependentBaseline:
        self._entry_guard(allow_metadata=False)
        exchange = self._require_exchange()

        admission = assess_operation_admission("amiga_baseline")
        if not admission.admitted:
            raise RestrictedAdapterError(admission.reason)

        if self.owned_run_id:
            run_id = self.owned_run_id
            holder = self.store.marker_holder_state(self.target_id)
            if holder != "active":
                raise RestrictedAdapterError(
                    f"owned physical-admission run {run_id!r} is not active "
                    f"(holder={holder!r}); exclusive ownership required"
                )
        else:
            run_id = self.store.begin_execution(self.target_id, DISCOVERY_TEST_ID)
        self._active_run_id = run_id
        self._run_durable_evidence_paths = []
        self._run_evidence_truncated = False
        evidence_root = self.store.runs / run_id / "discovery-evidence"
        evidence_root.mkdir(parents=True, exist_ok=True)
        retain_exclusion = False
        provenance = self._provenance_tier()

        try:
            assessment = self._compatibility
            if assessment is None:
                try:
                    assessment = assess_restricted_compatibility(
                        exchange, runtime_assertions=self.runtime_assertions
                    )
                except McpError as e:
                    # Initialise / enumeration failure during discovery setup —
                    # structured infrastructure result; pre-operation (not
                    # uncertain target completion from a baseline call).
                    # Pass the complete error text for classification; bound later.
                    raise self._handle_provider_failure(
                        run_id,
                        evidence_root,
                        str(e),
                        interrupted=e.interrupted,
                        error_kind=e.error_kind,
                        mcp_error=e,
                        pre_operation_setup=True,
                    ) from e
                except TypeError as e:
                    result = self._finish_blocked(
                        run_id,
                        evidence_root,
                        self._brief(str(e)),
                        infrastructure=InfrastructureOutcome.PREREQUISITE_BLOCKED,
                    )
                    raise RestrictedAdapterError(
                        result.messages[0] if result.messages else str(e),
                        result=result,
                    ) from e
                self._compatibility = assessment
            try:
                self._durable_preserve(
                    run_id,
                    evidence_root,
                    {
                        "kind": "compatibility_assessment",
                        "assessment": assessment.to_dict(),
                        "claim_tier": provenance.value,
                        "binding": self.binding.to_dict(),
                    },
                )
            except OSError as e:
                raise self._host_persist_error(run_id, e) from e
            if not assessment.compatible:
                result = self._finish_blocked(
                    run_id,
                    evidence_root,
                    "compatibility contract not satisfied: "
                    + "; ".join(assessment.refusal_reasons or ["unspecified"]),
                    infrastructure=InfrastructureOutcome.PREREQUISITE_BLOCKED,
                )
                raise RestrictedAdapterError(
                    result.messages[0] if result.messages else "incompatible",
                    result=result,
                )

            try:
                raw = exchange.call_tool(
                    "amiga_baseline", self.binding.tool_arguments()
                )
            except McpError as e:
                raise self._handle_provider_failure(
                    run_id,
                    evidence_root,
                    str(e),
                    interrupted=e.interrupted,
                    error_kind=e.error_kind,
                    mcp_error=e,
                ) from e
            except Exception as e:  # noqa: BLE001
                raise self._handle_provider_failure(
                    run_id,
                    evidence_root,
                    str(e) or type(e).__name__,
                    interrupted=False,
                    error_kind=McpErrorKind.PROTOCOL_ERROR,
                ) from e

            try:
                extraction = extract_baseline_or_error(raw)
            except BaselineExtractionError as e:
                # Wholly malformed / contradictory envelopes → identity uncertainty.
                try:
                    self._durable_preserve(
                        run_id,
                        evidence_root,
                        {
                            "kind": "raw_baseline_response",
                            "raw": _safe_raw(raw),
                            "extraction_error": str(e),
                        },
                    )
                except OSError as persist_err:
                    raise self._host_persist_error(run_id, persist_err) from persist_err
                raise self._apply_classification(
                    run_id,
                    evidence_root,
                    identity_uncertainty(
                        f"baseline response malformed/ambiguous; identity "
                        f"uncertain without another target request: {e}"
                    ),
                    retain_exclusion_on_taint_failure=True,
                ) from e

            if extraction.is_error:
                raise self._handle_provider_failure(
                    run_id,
                    evidence_root,
                    extraction.error_text or "tool error",
                    interrupted=False,
                    error_kind=McpErrorKind.TOOL_ERROR,
                )

            try:
                self._durable_preserve(
                    run_id,
                    evidence_root,
                    {
                        "kind": "raw_baseline_response",
                        "raw": extraction.raw_preserved.to_dict(),
                        "sources_used": list(extraction.sources_used),
                    },
                )
            except OSError as e:
                raise self._host_persist_error(
                    run_id, e, prior_infrastructure=None
                ) from e

            try:
                baseline = map_amiga_baseline(
                    extraction.payload,
                    provenance_tier=provenance,
                    provenance_source=self._baseline_provenance_source(),
                )
            except BaselineIdentityError as e:
                # Malformed target identity fields in the provider payload.
                raise self._apply_classification(
                    run_id,
                    evidence_root,
                    identity_uncertainty(
                        f"baseline target identity malformed; identity uncertain "
                        f"without another target probe: {e}"
                    ),
                    retain_exclusion_on_taint_failure=True,
                ) from e
            except BaselineMappingError as e:
                # Host-side schema/provenance mapping failure — not roster identity.
                raise self._apply_classification(
                    run_id,
                    evidence_root,
                    host_baseline_processing_failure(
                        f"baseline mapping failed on host (not target identity "
                        f"validation): {e}"
                    ),
                    retain_exclusion_on_taint_failure=True,
                ) from e

            if (
                provenance is CapabilityTier.SIMULATED_VERIFICATION
                and baseline.provenance_tier
                != CapabilityTier.SIMULATED_VERIFICATION.value
            ):
                raise RestrictedAdapterError(
                    "simulated verification must not be recorded as Exposed or Observed"
                )

            identity_error = self._verify_roster_binding(baseline)
            if identity_error is not None:
                raise self._apply_classification(
                    run_id,
                    evidence_root,
                    identity_uncertainty(identity_error),
                    retain_exclusion_on_taint_failure=True,
                )

            try:
                self._durable_preserve(
                    run_id,
                    evidence_root,
                    {
                        "kind": "normalised_baseline",
                        "baseline": baseline.to_dict(),
                        "claim_tier": provenance.value,
                    },
                )
            except OSError as e:
                raise self._host_persist_error(run_id, e) from e

            completeness = (
                EvidenceCompleteness.PARTIAL
                if self._run_evidence_truncated
                else EvidenceCompleteness.COMPLETE
            )
            messages = ["restricted baseline discovery completed (non-functional)"]
            if self._run_evidence_truncated:
                messages.append(
                    "raw provider evidence was truncated under bounded-retention policy; "
                    "do not claim complete raw capture"
                )
            result = RunResult(
                run_id=run_id,
                test_id=(
                    "physical:restricted_admission"
                    if self.owned_run_id
                    else DISCOVERY_TEST_ID
                ),
                target_id=self.target_id,
                functional=FunctionalVerdict.NOT_EXECUTED,
                infrastructure=InfrastructureOutcome.COMPLETED,
                evidence_completeness=completeness,
                messages=messages,
            )
            return self._finalize_success(run_id, result, baseline)
        except RestrictedAdapterError:
            raise
        finally:
            if retain_exclusion:
                self._active_run_id = run_id

    def discover_ram_list(self) -> ProviderIndependentListing:
        """Single admitted non-recursive ``amiga_list`` on ``RAM:``."""
        self._entry_guard(allow_metadata=False)
        exchange = self._require_exchange()

        list_args = {
            **self.binding.tool_arguments(),
            "path": ADMITTED_LIST_PATH,
            "recursive": False,
        }
        admission = assess_operation_admission(
            ADMITTED_LIST_TOOL,
            list_args,
            require_machine=self.binding.machine_selector,
        )
        if not admission.admitted:
            raise RestrictedAdapterError(admission.reason)

        if self.owned_run_id:
            run_id = self.owned_run_id
            holder = self.store.marker_holder_state(self.target_id)
            if holder != "active":
                raise RestrictedAdapterError(
                    f"owned physical-admission run {run_id!r} is not active "
                    f"(holder={holder!r}); exclusive ownership required"
                )
        else:
            run_id = self.store.begin_execution(self.target_id, DISCOVERY_TEST_ID)
        self._active_run_id = run_id
        self._run_durable_evidence_paths = []
        self._run_evidence_truncated = False
        evidence_root = self.store.runs / run_id / "discovery-evidence"
        evidence_root.mkdir(parents=True, exist_ok=True)
        retain_exclusion = False
        provenance = self._provenance_tier()

        try:
            assessment = self._compatibility
            if assessment is None:
                try:
                    assessment = assess_restricted_compatibility(
                        exchange, runtime_assertions=self.runtime_assertions
                    )
                except McpError as e:
                    raise self._handle_provider_failure(
                        run_id,
                        evidence_root,
                        str(e),
                        interrupted=e.interrupted,
                        error_kind=e.error_kind,
                        mcp_error=e,
                        pre_operation_setup=True,
                    ) from e
                except TypeError as e:
                    result = self._finish_blocked(
                        run_id,
                        evidence_root,
                        self._brief(str(e)),
                        infrastructure=InfrastructureOutcome.PREREQUISITE_BLOCKED,
                    )
                    raise RestrictedAdapterError(
                        result.messages[0] if result.messages else str(e),
                        result=result,
                    ) from e
                self._compatibility = assessment
            try:
                self._durable_preserve(
                    run_id,
                    evidence_root,
                    {
                        "kind": "compatibility_assessment",
                        "assessment": assessment.to_dict(),
                        "claim_tier": provenance.value,
                        "binding": self.binding.to_dict(),
                        "operation": ADMITTED_LIST_TOOL,
                    },
                )
            except OSError as e:
                raise self._host_persist_error(run_id, e) from e
            if not assessment.compatible:
                result = self._finish_blocked(
                    run_id,
                    evidence_root,
                    "compatibility contract not satisfied: "
                    + "; ".join(assessment.refusal_reasons or ["unspecified"]),
                    infrastructure=InfrastructureOutcome.PREREQUISITE_BLOCKED,
                )
                raise RestrictedAdapterError(
                    result.messages[0] if result.messages else "incompatible",
                    result=result,
                )

            # Pre-transmission argument gate (refuse alternatives before wire).
            gate = assess_amiga_list_arguments(
                list_args, require_machine=self.binding.machine_selector
            )
            if not gate.admitted or gate.normalised_arguments is None:
                result = self._finish_blocked(
                    run_id,
                    evidence_root,
                    gate.reason,
                    infrastructure=InfrastructureOutcome.PREREQUISITE_BLOCKED,
                )
                raise RestrictedAdapterError(gate.reason, result=result)
            transmit_args = dict(gate.normalised_arguments)

            try:
                raw = exchange.call_tool(ADMITTED_LIST_TOOL, transmit_args)
            except McpError as e:
                raise self._handle_provider_failure(
                    run_id,
                    evidence_root,
                    str(e),
                    interrupted=e.interrupted,
                    error_kind=e.error_kind,
                    mcp_error=e,
                ) from e
            except Exception as e:  # noqa: BLE001
                raise self._handle_provider_failure(
                    run_id,
                    evidence_root,
                    str(e) or type(e).__name__,
                    interrupted=False,
                    error_kind=McpErrorKind.PROTOCOL_ERROR,
                ) from e

            try:
                extraction = extract_list_or_error(raw)
            except ListExtractionError as e:
                try:
                    self._durable_preserve(
                        run_id,
                        evidence_root,
                        {
                            "kind": "raw_list_response",
                            "raw": _safe_raw(raw),
                            "extraction_error": str(e),
                        },
                    )
                except OSError as persist_err:
                    raise self._host_persist_error(run_id, persist_err) from persist_err
                raise self._apply_classification(
                    run_id,
                    evidence_root,
                    host_baseline_processing_failure(
                        f"list response malformed/ambiguous: {e}"
                    ),
                    retain_exclusion_on_taint_failure=True,
                ) from e

            if extraction.is_error:
                raise self._handle_provider_failure(
                    run_id,
                    evidence_root,
                    extraction.error_text or "tool error",
                    interrupted=False,
                    error_kind=McpErrorKind.TOOL_ERROR,
                )

            try:
                self._durable_preserve(
                    run_id,
                    evidence_root,
                    {
                        "kind": "raw_list_response",
                        "raw": extraction.raw_preserved.to_dict(),
                        "sources_used": list(extraction.sources_used),
                        "empty_directory": extraction.empty_directory,
                        # Formatted listing retained in evidence; treat as operational.
                        "formatted_listing_present": True,
                        "formatted_listing_chars": len(extraction.formatted_listing),
                    },
                )
            except OSError as e:
                raise self._host_persist_error(run_id, e) from e

            try:
                listing = map_amiga_list(
                    extraction.formatted_listing,
                    path=ADMITTED_LIST_PATH,
                    recursive=False,
                    empty_directory=extraction.empty_directory,
                    provenance_tier=provenance,
                    provenance_source=self._baseline_provenance_source(),
                )
            except ListMappingError as e:
                raise self._apply_classification(
                    run_id,
                    evidence_root,
                    host_baseline_processing_failure(
                        f"list mapping failed on host: {e}"
                    ),
                    retain_exclusion_on_taint_failure=True,
                ) from e

            if (
                provenance is CapabilityTier.SIMULATED_VERIFICATION
                and listing.provenance_tier
                != CapabilityTier.SIMULATED_VERIFICATION.value
            ):
                raise RestrictedAdapterError(
                    "simulated verification must not be recorded as Exposed or Observed"
                )

            try:
                # Persist normalised listing without inventing contents; keep
                # formatted text in durable evidence for local operational use.
                self._durable_preserve(
                    run_id,
                    evidence_root,
                    {
                        "kind": "normalised_listing",
                        "listing": listing.to_dict(),
                        "claim_tier": provenance.value,
                    },
                )
            except OSError as e:
                raise self._host_persist_error(run_id, e) from e

            completeness = (
                EvidenceCompleteness.PARTIAL
                if self._run_evidence_truncated
                else EvidenceCompleteness.COMPLETE
            )
            messages = [
                "restricted amiga_list RAM: discovery completed (non-functional)",
                "no_ram_write_usability_inference",
                "no_t_assign_from_ram_t_presence",
                "not_verified_operational_baseline",
            ]
            if extraction.empty_directory:
                messages.append("empty_directory_listing")
            if self._run_evidence_truncated:
                messages.append(
                    "raw provider evidence was truncated under bounded-retention policy; "
                    "do not claim complete raw capture"
                )
            result = RunResult(
                run_id=run_id,
                test_id=(
                    "physical:restricted_admission"
                    if self.owned_run_id
                    else DISCOVERY_TEST_ID
                ),
                target_id=self.target_id,
                functional=FunctionalVerdict.NOT_EXECUTED,
                infrastructure=InfrastructureOutcome.COMPLETED,
                evidence_completeness=completeness,
                messages=messages,
            )
            return self._finalize_list_success(run_id, result, listing)
        except RestrictedAdapterError:
            raise
        finally:
            if retain_exclusion:
                self._active_run_id = run_id

    def discover_screen_text(self) -> ProviderIndependentScreenText:
        """Single admitted defaults-only ``amiga_screen_text`` capture."""
        self._entry_guard(allow_metadata=False)
        exchange = self._require_exchange()

        screen_args = {
            **self.binding.tool_arguments(),
            **ADMITTED_SCREEN_TEXT_ARGUMENTS,
        }
        admission = assess_operation_admission(
            ADMITTED_SCREEN_TEXT_TOOL,
            screen_args,
            require_machine=self.binding.machine_selector,
        )
        if not admission.admitted:
            raise RestrictedAdapterError(admission.reason)

        if self.owned_run_id:
            run_id = self.owned_run_id
            holder = self.store.marker_holder_state(self.target_id)
            if holder != "active":
                raise RestrictedAdapterError(
                    f"owned physical-admission run {run_id!r} is not active "
                    f"(holder={holder!r}); exclusive ownership required"
                )
        else:
            run_id = self.store.begin_execution(self.target_id, DISCOVERY_TEST_ID)
        self._active_run_id = run_id
        self._run_durable_evidence_paths = []
        self._run_evidence_truncated = False
        evidence_root = self.store.runs / run_id / "discovery-evidence"
        evidence_root.mkdir(parents=True, exist_ok=True)
        retain_exclusion = False
        provenance = self._provenance_tier()

        try:
            assessment = self._compatibility
            if assessment is None:
                try:
                    assessment = assess_restricted_compatibility(
                        exchange, runtime_assertions=self.runtime_assertions
                    )
                except McpError as e:
                    # Classify full provider text; expose only the public category.
                    raise self._handle_provider_failure(
                        run_id,
                        evidence_root,
                        str(e),
                        interrupted=e.interrupted,
                        error_kind=e.error_kind,
                        mcp_error=e,
                        pre_operation_setup=True,
                        public_detail=public_failure_message(
                            public_failure_category(
                                framework_kind=(
                                    "interrupted"
                                    if e.interrupted
                                    else "not_attempted"
                                ),
                                is_communications_loss=True,
                                interrupted=e.interrupted,
                            )
                        ),
                        local_diagnostic=str(e),
                    ) from e
                except TypeError as e:
                    pub = public_failure_message("screen_text_setup_failed")
                    result = self._finish_blocked(
                        run_id,
                        evidence_root,
                        pub,
                        infrastructure=InfrastructureOutcome.PREREQUISITE_BLOCKED,
                        extra={
                            "kind": "local_diagnostic",
                            "sensitivity": "operational_local",
                            "text": self._brief(str(e)),
                        },
                    )
                    raise RestrictedAdapterError(pub, result=result) from e
                self._compatibility = assessment
            try:
                self._durable_preserve(
                    run_id,
                    evidence_root,
                    {
                        "kind": "compatibility_assessment",
                        "assessment": assessment.to_dict(),
                        "claim_tier": provenance.value,
                        "binding": self.binding.to_dict(),
                        "operation": ADMITTED_SCREEN_TEXT_TOOL,
                    },
                )
            except OSError as e:
                raise self._host_persist_error(run_id, e) from e
            if not assessment.compatible:
                pub = public_failure_message("screen_text_setup_failed")
                result = self._finish_blocked(
                    run_id,
                    evidence_root,
                    pub,
                    infrastructure=InfrastructureOutcome.PREREQUISITE_BLOCKED,
                    extra={
                        "kind": "local_diagnostic",
                        "sensitivity": "operational_local",
                        "refusal_reasons": list(
                            assessment.refusal_reasons or ["unspecified"]
                        ),
                    },
                )
                raise RestrictedAdapterError(pub, result=result)

            gate = assess_amiga_screen_text_arguments(
                screen_args, require_machine=self.binding.machine_selector
            )
            if not gate.admitted or gate.normalised_arguments is None:
                # Admission reasons are framework-owned (no screen content).
                result = self._finish_blocked(
                    run_id,
                    evidence_root,
                    gate.reason,
                    infrastructure=InfrastructureOutcome.PREREQUISITE_BLOCKED,
                )
                raise RestrictedAdapterError(gate.reason, result=result)
            transmit_args = dict(gate.normalised_arguments)

            try:
                raw = exchange.call_tool(ADMITTED_SCREEN_TEXT_TOOL, transmit_args)
            except McpError as e:
                raise self._handle_provider_failure(
                    run_id,
                    evidence_root,
                    str(e),
                    interrupted=e.interrupted,
                    error_kind=e.error_kind,
                    mcp_error=e,
                    public_detail=public_failure_message(
                        public_failure_category(
                            is_communications_loss=True,
                            interrupted=e.interrupted,
                        )
                    ),
                    local_diagnostic=str(e),
                ) from e
            except Exception as e:  # noqa: BLE001
                raise self._handle_provider_failure(
                    run_id,
                    evidence_root,
                    str(e) or type(e).__name__,
                    interrupted=False,
                    error_kind=McpErrorKind.PROTOCOL_ERROR,
                    public_detail=public_failure_message(
                        "screen_text_communications_loss"
                    ),
                    local_diagnostic=str(e) or type(e).__name__,
                ) from e

            try:
                extraction = extract_screen_text_or_error(raw)
            except ScreenTextExtractionError as e:
                try:
                    self._durable_preserve(
                        run_id,
                        evidence_root,
                        {
                            "kind": "raw_screen_text_response",
                            "raw": _safe_raw(raw),
                            "local_diagnostic": {
                                "sensitivity": "operational_local",
                                "extraction_error": self._brief(str(e), limit=2000),
                            },
                            "public_failure_category": (
                                "screen_text_malformed_or_ambiguous"
                            ),
                        },
                    )
                except OSError as persist_err:
                    raise self._host_persist_error(run_id, persist_err) from persist_err
                raise self._apply_classification(
                    run_id,
                    evidence_root,
                    host_baseline_processing_failure(
                        public_failure_message("screen_text_malformed_or_ambiguous")
                    ),
                    retain_exclusion_on_taint_failure=True,
                    extra_evidence={
                        "local_diagnostic": {
                            "sensitivity": "operational_local",
                            "extraction_error": self._brief(str(e), limit=2000),
                        }
                    },
                ) from e

            if extraction.is_error:
                err_text = extraction.error_text or "tool error"
                raise self._handle_provider_failure(
                    run_id,
                    evidence_root,
                    err_text,
                    interrupted=False,
                    error_kind=McpErrorKind.TOOL_ERROR,
                    public_detail=public_failure_message(
                        public_failure_category(framework_kind="unsupported")
                    ),
                    local_diagnostic=err_text,
                )

            try:
                # Local durable raw retention — bodies stay in evidence store.
                self._durable_preserve(
                    run_id,
                    evidence_root,
                    {
                        "kind": "raw_screen_text_response",
                        "raw": extraction.raw_preserved.to_dict(),
                        "sources_used": list(extraction.sources_used),
                        "empty_text": extraction.empty_text,
                        "formatted_text_chars": len(extraction.formatted_text),
                        "contents_sensitivity": "operational_local_screen_text",
                    },
                )
            except OSError as e:
                raise self._host_persist_error(run_id, e) from e

            try:
                capture = map_amiga_screen_text(
                    extraction.formatted_text,
                    provenance_tier=provenance,
                    provenance_source=self._baseline_provenance_source(),
                )
            except ScreenTextMappingError as e:
                raise self._apply_classification(
                    run_id,
                    evidence_root,
                    host_baseline_processing_failure(
                        public_failure_message("screen_text_malformed_or_ambiguous")
                    ),
                    retain_exclusion_on_taint_failure=True,
                    extra_evidence={
                        "local_diagnostic": {
                            "sensitivity": "operational_local",
                            "mapping_error": self._brief(str(e), limit=2000),
                        }
                    },
                ) from e

            if capture.collection_kind == "unsupported_unavailable":
                try:
                    self._durable_preserve(
                        run_id,
                        evidence_root,
                        {
                            "kind": "normalised_screen_text",
                            "capture_public": capture.public_summary(),
                            # Retain actual text locally only under explicit key.
                            "capture_local": capture.to_dict(),
                            "claim_tier": provenance.value,
                        },
                    )
                except OSError as e:
                    raise self._host_persist_error(run_id, e) from e
                raise self._apply_classification(
                    run_id,
                    evidence_root,
                    host_baseline_processing_failure(
                        public_failure_message(
                            "screen_text_unsupported_or_unavailable"
                        )
                    ),
                    retain_exclusion_on_taint_failure=True,
                    extra_evidence={
                        "local_diagnostic": {
                            "sensitivity": "operational_local",
                            "collection_kind": "unsupported_unavailable",
                        }
                    },
                )

            if (
                provenance is CapabilityTier.SIMULATED_VERIFICATION
                and capture.provenance_tier
                != CapabilityTier.SIMULATED_VERIFICATION.value
            ):
                raise RestrictedAdapterError(
                    "simulated verification must not be recorded as Exposed or Observed"
                )

            try:
                self._durable_preserve(
                    run_id,
                    evidence_root,
                    {
                        "kind": "normalised_screen_text",
                        "capture_public": capture.public_summary(),
                        "capture_local": capture.to_dict(),
                        "claim_tier": provenance.value,
                    },
                )
            except OSError as e:
                raise self._host_persist_error(run_id, e) from e

            completeness = (
                EvidenceCompleteness.PARTIAL
                if self._run_evidence_truncated
                else EvidenceCompleteness.COMPLETE
            )
            messages = [
                "restricted amiga_screen_text discovery completed (non-functional)",
                "no_workbench_state_inference",
                "no_os_identity_inference",
                "not_verified_operational_baseline",
                f"collection_kind={capture.collection_kind}",
            ]
            if capture.empty_text:
                messages.append("successful_empty_screen_text")
            if self._run_evidence_truncated:
                messages.append(
                    "raw provider evidence was truncated under bounded-retention policy; "
                    "do not claim complete raw capture"
                )
            result = RunResult(
                run_id=run_id,
                test_id=(
                    "physical:restricted_admission"
                    if self.owned_run_id
                    else DISCOVERY_TEST_ID
                ),
                target_id=self.target_id,
                functional=FunctionalVerdict.NOT_EXECUTED,
                infrastructure=InfrastructureOutcome.COMPLETED,
                evidence_completeness=completeness,
                messages=messages,
            )
            return self._finalize_screen_text_success(run_id, result, capture)
        except RestrictedAdapterError:
            raise
        finally:
            if retain_exclusion:
                self._active_run_id = run_id

    def _finalize_list_success(
        self,
        run_id: str,
        result: RunResult,
        listing: ProviderIndependentListing,
    ) -> ProviderIndependentListing:
        try:
            if self.fail_result_persist:
                raise OSError("injected result persistence failure")
            self._write_result(run_id, result)
        except OSError as e:
            self._mark_persistence_failure(result, f"result persistence failed: {e}")
            self._active_run_id = run_id
            self._last_result = result
            raise RestrictedAdapterError(
                f"result persistence failed; exclusion retained: {e}",
                result=result,
            ) from e

        if self.defer_completion:
            self._active_run_id = run_id
            self._last_result = result
            return listing

        try:
            self.store.complete_execution(self.target_id, run_id)
        except OSError as e:
            self._mark_persistence_failure(
                result, f"completion-record persist failed: {e}"
            )
            try:
                self._write_result(run_id, result)
            except OSError as e2:
                result.messages.append(
                    f"could not amend result after completion failure: {e2}"
                )
            self._active_run_id = run_id
            self._last_result = result
            raise RestrictedAdapterError(
                f"completion-record persistence failed; exclusion retained: {e}",
                result=result,
            ) from e

        self._active_run_id = None
        self._last_result = result
        return listing

    def _finalize_screen_text_success(
        self,
        run_id: str,
        result: RunResult,
        capture: ProviderIndependentScreenText,
    ) -> ProviderIndependentScreenText:
        try:
            if self.fail_result_persist:
                raise OSError("injected result persistence failure")
            self._write_result(run_id, result)
        except OSError as e:
            self._mark_persistence_failure(result, f"result persistence failed: {e}")
            self._active_run_id = run_id
            self._last_result = result
            raise RestrictedAdapterError(
                f"result persistence failed; exclusion retained: {e}",
                result=result,
            ) from e

        if self.defer_completion:
            self._active_run_id = run_id
            self._last_result = result
            return capture

        try:
            self.store.complete_execution(self.target_id, run_id)
        except OSError as e:
            self._mark_persistence_failure(
                result, f"completion-record persist failed: {e}"
            )
            try:
                self._write_result(run_id, result)
            except OSError as e2:
                result.messages.append(
                    f"could not amend result after completion failure: {e2}"
                )
            self._active_run_id = run_id
            self._last_result = result
            raise RestrictedAdapterError(
                f"completion-record persistence failed; exclusion retained: {e}",
                result=result,
            ) from e

        self._active_run_id = None
        self._last_result = result
        return capture

    def _finalize_success(
        self,
        run_id: str,
        result: RunResult,
        baseline: ProviderIndependentBaseline,
    ) -> ProviderIndependentBaseline:
        try:
            if self.fail_result_persist:
                raise OSError("injected result persistence failure")
            self._write_result(run_id, result)
        except OSError as e:
            self._mark_persistence_failure(result, f"result persistence failed: {e}")
            self._active_run_id = run_id
            self._last_result = result
            raise RestrictedAdapterError(
                f"result persistence failed; exclusion retained: {e}",
                result=result,
            ) from e

        if self.defer_completion:
            # Physical admission retains exclusion until final disposition (R58).
            self._active_run_id = run_id
            self._last_result = result
            return baseline

        try:
            self.store.complete_execution(self.target_id, run_id)
        except OSError as e:
            self._mark_persistence_failure(
                result, f"completion-record persist failed: {e}"
            )
            # Amend persisted result (Increment 1 pattern).
            try:
                self._write_result(run_id, result)
            except OSError as e2:
                result.messages.append(
                    f"could not amend result after completion failure: {e2}"
                )
            self._active_run_id = run_id
            self._last_result = result
            raise RestrictedAdapterError(
                f"completion-record persistence failed; exclusion retained: {e}",
                result=result,
            ) from e

        self._active_run_id = None
        self._last_result = result
        return baseline

    def request_operation(self, operation: str) -> AdmissionDecisionProxy:
        self._entry_guard(allow_metadata=False)
        self._require_exchange()
        decision = assess_operation_admission(operation)
        if not decision.admitted:
            raise RestrictedAdapterError(decision.reason)
        return AdmissionDecisionProxy(decision.admitted, decision.reason)

    def last_result(self) -> RunResult | None:
        return self._last_result

    def preserved_evidence(self) -> tuple[dict[str, Any], ...]:
        return tuple(self._preserved_evidence)

    def durable_evidence_paths(self) -> tuple[str, ...]:
        return tuple(self._all_durable_evidence_paths)

    def automatic_recovery_action_counts(self) -> dict[str, int]:
        return {
            "retries": self.retry_attempts,
            "reconnects": self.reconnect_attempts,
            "fallback_transports": self.fallback_transport_attempts,
            "post_loss_probes": self.post_loss_probe_attempts,
            "ordinary_requests_after_hold": self.ordinary_requests_after_hold,
        }

    def _verify_roster_binding(
        self, baseline: ProviderIndependentBaseline
    ) -> str | None:
        returned = baseline.target.target_id
        expected = self.binding.expected_roster_id
        if returned is None:
            return (
                "baseline returned no roster id; identity uncertain without "
                "another target probe"
            )
        if type(returned) is not str or not returned.strip():
            return (
                "baseline roster id malformed; identity uncertain without "
                "another target probe"
            )
        if returned != expected:
            return (
                f"roster identity mismatch: expected {expected!r}, "
                f"returned {returned!r}; recording uncertainty without another "
                "target probe (host roster identity ≠ physical hardware identity)"
            )
        return None

    def _handle_provider_failure(
        self,
        run_id: str,
        evidence_root: Path,
        message: str,
        *,
        interrupted: bool,
        error_kind: McpErrorKind | str | None,
        mcp_error: McpError | None = None,
        pre_operation_setup: bool = False,
        public_detail: str | None = None,
        local_diagnostic: str | None = None,
    ) -> RestrictedAdapterError:
        # Classify the complete provider response before any diagnostic truncation
        # so later conflicting markers beyond the brief limit are not discarded.
        from dataclasses import replace

        classification = classify_provider_failure(
            message, interrupted=interrupted, error_kind=error_kind
        )
        if public_detail is not None:
            # Keep kind/comms classification from the full message; expose only
            # the safe public detail in ordinary result / exception text.
            classification = replace(classification, detail=public_detail)
        else:
            classification = replace(
                classification,
                detail=self._brief(classification.detail),
            )
        # Pre-operation initialise/enumeration failures are setup failures unless
        # already classified as interruption/comms-loss from the exchange.
        if (
            pre_operation_setup
            and classification.infrastructure
            not in _COMMS_OUTCOMES
            and classification.infrastructure
            != InfrastructureOutcome.HOST_PERSISTENCE_FAILED
        ):
            setup_detail = (
                public_detail
                if public_detail is not None
                else self._brief(
                    f"pre-operation setup failed before baseline call: "
                    f"{classification.detail}"
                )
            )
            classification = replace(
                classification,
                infrastructure=InfrastructureOutcome.SETUP_FAILED,
                detail=setup_detail,
            )
        extra: dict[str, Any] = {}
        if local_diagnostic is not None:
            extra["local_diagnostic"] = {
                "sensitivity": "operational_local",
                "text": self._brief(local_diagnostic, limit=4000),
            }
        if mcp_error is not None:
            if mcp_error.raw_evidence is not None:
                if isinstance(mcp_error.raw_evidence, BoundedPayload):
                    extra["raw"] = mcp_error.raw_evidence.to_dict()
                    if mcp_error.raw_evidence.truncated:
                        self._run_evidence_truncated = True
                else:
                    extra["raw"] = mcp_error.raw_evidence
            if mcp_error.stderr_diagnostics is not None:
                # Keep stderr locally; do not copy into public result messages.
                extra["stderr_diagnostics"] = mcp_error.stderr_diagnostics.to_dict()
                if mcp_error.stderr_diagnostics.truncated:
                    self._run_evidence_truncated = True
            if mcp_error.unavailable_material:
                extra["unavailable_material"] = list(mcp_error.unavailable_material)
                self._run_evidence_truncated = True
            extra["mcp_error"] = {
                "error_kind": mcp_error.error_kind.value,
                "code": mcp_error.code,
                "interrupted": mcp_error.interrupted,
            }
        return self._apply_classification(
            run_id,
            evidence_root,
            classification,
            retain_exclusion_on_taint_failure=True,
            extra_evidence=extra or None,
        )

    def _apply_classification(
        self,
        run_id: str,
        evidence_root: Path,
        classification: FailureClassification,
        *,
        retain_exclusion_on_taint_failure: bool,
        extra_evidence: dict[str, Any] | None = None,
    ) -> RestrictedAdapterError:
        result = RunResult(
            run_id=run_id,
            test_id=DISCOVERY_TEST_ID,
            target_id=self.target_id,
            functional=classification.functional,
            infrastructure=classification.infrastructure,
            cleanup=classification.cleanup,
            evidence_completeness=(
                EvidenceCompleteness.PARTIAL
                if self._run_durable_evidence_paths or self._run_evidence_truncated
                else EvidenceCompleteness.UNVERIFIED
            ),
            messages=[classification.detail],
            tainted=classification.refuse_further_ordinary_ops,
            taint_reason=(
                classification.kind.value
                if classification.refuse_further_ordinary_ops
                else ""
            ),
        )
        if self._run_evidence_truncated:
            result.messages.append(
                "raw provider evidence truncated or incomplete; "
                "do not claim complete evidence"
            )
            result.evidence_completeness = EvidenceCompleteness.PARTIAL

        retain_exclusion = False
        if classification.refuse_further_ordinary_ops:
            self._held_for_comms = True
            mark = getattr(self.exchange, "mark_held", None)
            if callable(mark):
                mark()
            if classification.durable_disposition is not None:
                try:
                    self.store.mark_tainted(
                        self.target_id,
                        reason=self._brief(
                            f"restricted adapter: {classification.kind.value}: "
                            f"{classification.detail}"
                        ),
                        disposition=classification.durable_disposition,
                    )
                    result.tainted = True
                except OSError as e:
                    result.disposition_persist_failed = True
                    result.messages.append(f"durable taint persistence failed: {e}")
                    self._note_host_persistence(result)
                    if retain_exclusion_on_taint_failure:
                        retain_exclusion = True

        failure_record: dict[str, Any] = {
            "kind": "provider_failure",
            "classification": classification.to_dict(),
            "result": result.to_dict(),
        }
        if extra_evidence:
            failure_record.update(extra_evidence)
        try:
            self._durable_preserve(run_id, evidence_root, failure_record)
        except OSError as e:
            result.messages.append(f"evidence persistence failed: {e}")
            self._note_host_persistence(result)
            retain_exclusion = True

        try:
            if self.fail_result_persist:
                raise OSError("injected result persistence failure")
            self._write_result(run_id, result)
        except OSError as e:
            result.messages.append(f"result persistence failed: {e}")
            self._note_host_persistence(result)
            retain_exclusion = True

        if self.defer_completion:
            # Physical admission owns completion across all outcome paths.
            retain_exclusion = True
        elif not retain_exclusion and not result.disposition_persist_failed:
            try:
                if (self.store.runs / run_id / "result.json").exists():
                    self.store.complete_execution(self.target_id, run_id)
                    self._active_run_id = None
                else:
                    retain_exclusion = True
            except OSError as e:
                result.messages.append(f"completion-record persist failed: {e}")
                self._note_host_persistence(result)
                try:
                    self._write_result(run_id, result)
                except OSError as e2:
                    result.messages.append(
                        f"could not amend result after completion failure: {e2}"
                    )
                retain_exclusion = True
        else:
            retain_exclusion = True

        if retain_exclusion:
            self._active_run_id = run_id

        if not self._run_durable_evidence_paths:
            result.evidence_completeness = EvidenceCompleteness.UNVERIFIED
        elif result.disposition_persist_failed or any(
            "persistence failed" in m for m in result.messages
        ):
            result.evidence_completeness = EvidenceCompleteness.PARTIAL

        self._last_result = result
        return RestrictedAdapterError(
            classification.detail,
            classification=classification,
            result=result,
        )

    def _finish_blocked(
        self,
        run_id: str,
        evidence_root: Path,
        message: str,
        *,
        infrastructure: InfrastructureOutcome,
        extra: dict[str, Any] | None = None,
    ) -> RunResult:
        if extra:
            try:
                self._durable_preserve(run_id, evidence_root, extra)
            except OSError as e:
                # Evidence failure during blocked path — still try to record result.
                message = f"{message}; evidence persistence failed: {e}"
                infrastructure = (
                    infrastructure
                    if infrastructure in _COMMS_OUTCOMES
                    else InfrastructureOutcome.HOST_PERSISTENCE_FAILED
                )
        result = RunResult(
            run_id=run_id,
            test_id=DISCOVERY_TEST_ID,
            target_id=self.target_id,
            functional=FunctionalVerdict.NOT_EXECUTED,
            infrastructure=infrastructure,
            evidence_completeness=(
                EvidenceCompleteness.PARTIAL
                if self._run_durable_evidence_paths
                else EvidenceCompleteness.UNVERIFIED
            ),
            messages=[message],
        )
        try:
            self._durable_preserve(
                run_id,
                evidence_root,
                {"kind": "blocked_result", "result": result.to_dict()},
            )
        except OSError as e:
            result.messages.append(f"evidence persistence failed: {e}")
            self._note_host_persistence(result)
            # Continue to result persistence; exclusion remains retained.

        try:
            if self.fail_result_persist:
                raise OSError("injected result persistence failure")
            self._write_result(run_id, result)
            if self.defer_completion or result.disposition_persist_failed:
                # Physical admission owns completion; evidence failure retains exclusion.
                self._active_run_id = run_id
            else:
                self.store.complete_execution(self.target_id, run_id)
                self._active_run_id = None
        except OSError as e:
            result.messages.append(f"result/completion persistence failed: {e}")
            self._note_host_persistence(result)
            try:
                self._write_result(run_id, result)
            except OSError as e2:
                result.messages.append(
                    f"could not amend result after completion failure: {e2}"
                )
            self._active_run_id = run_id
        self._last_result = result
        return result

    def _mark_persistence_failure(self, result: RunResult, message: str) -> None:
        result.disposition_persist_failed = True
        result.messages.append(message)
        result.evidence_completeness = EvidenceCompleteness.PARTIAL
        self._note_host_persistence(result)

    def _host_persist_error(
        self,
        run_id: str,
        error: OSError,
        *,
        prior_infrastructure: InfrastructureOutcome | None = None,
    ) -> RestrictedAdapterError:
        result = RunResult(
            run_id=run_id,
            test_id=DISCOVERY_TEST_ID,
            target_id=self.target_id,
            functional=FunctionalVerdict.NOT_EXECUTED,
            infrastructure=(
                prior_infrastructure
                if prior_infrastructure in _COMMS_OUTCOMES
                else InfrastructureOutcome.HOST_PERSISTENCE_FAILED
            ),
            evidence_completeness=(
                EvidenceCompleteness.PARTIAL
                if self._run_durable_evidence_paths
                else EvidenceCompleteness.UNVERIFIED
            ),
            messages=[f"evidence persistence failed: {error}"],
            disposition_persist_failed=True,
        )
        self._active_run_id = run_id
        self._last_result = result
        return RestrictedAdapterError(
            f"evidence persistence failed; exclusion retained: {error}",
            result=result,
        )

    def _note_host_persistence(self, result: RunResult) -> None:
        result.disposition_persist_failed = True
        if result.infrastructure not in _COMMS_OUTCOMES:
            result.infrastructure = InfrastructureOutcome.HOST_PERSISTENCE_FAILED

    def _write_result(self, run_id: str, result: RunResult) -> None:
        atomic_write_json(self.store.runs / run_id / "result.json", result.to_dict())

    def _durable_preserve(
        self, run_id: str, evidence_root: Path, payload: dict[str, Any]
    ) -> None:
        """Persist evidence; mark durable only after successful write."""
        record = dict(payload)
        # Apply bounded retention to nested raw blobs when present.
        if "raw" in record:
            bounded = bound_jsonable(record["raw"])
            record["raw"] = bounded.value
            record["raw_retention"] = {
                "truncated": bounded.truncated,
                "original_size": bounded.original_size,
                "retained_size": bounded.retained_size,
                "note": bounded.note,
            }
            if bounded.truncated:
                self._run_evidence_truncated = True
                record["evidence_completeness_note"] = (
                    "mandatory raw material truncated; do not claim complete evidence"
                )
        record["durable"] = False
        record["run_id"] = run_id
        self._preserved_evidence.append(record)
        kind = str(record.get("kind") or "")
        if self.fail_evidence_persist:
            raise OSError("injected evidence persistence failure")
        if kind in self.fail_evidence_persist_kinds:
            raise OSError(f"injected evidence persistence failure for kind={kind}")
        if (
            kind in self.fail_evidence_persist_kinds_once
            and kind not in self._once_failed_kinds
        ):
            self._once_failed_kinds.add(kind)
            raise OSError(
                f"injected transient evidence persistence failure for kind={kind}"
            )
        evidence_root.mkdir(parents=True, exist_ok=True)
        seq = len(self._run_durable_evidence_paths) + 1
        path = evidence_root / f"evidence-{seq:04d}.json"
        to_write = dict(record)
        to_write["durable"] = True
        atomic_write_json(path, to_write)
        # Only after successful persistence.
        record["durable"] = True
        self._run_durable_evidence_paths.append(str(path))
        self._all_durable_evidence_paths.append(str(path))
        if self.evidence_dir is not None:
            # Run-specific mirror directory — never overwrite prior runs.
            mirror_root = self.evidence_dir / run_id
            mirror_root.mkdir(parents=True, exist_ok=True)
            mirror = mirror_root / f"evidence-{seq:04d}.json"
            atomic_write_json(mirror, to_write)
            self._all_durable_evidence_paths.append(str(mirror))


@dataclass(frozen=True)
class AdmissionDecisionProxy:
    admitted: bool
    reason: str


def _safe_raw(raw: Any) -> Any:
    bounded = bound_jsonable(raw)
    if bounded.truncated:
        return {
            "value": bounded.value,
            "truncated": True,
            "original_size": bounded.original_size,
            "retained_size": bounded.retained_size,
            "note": bounded.note,
        }
    return bounded.value
