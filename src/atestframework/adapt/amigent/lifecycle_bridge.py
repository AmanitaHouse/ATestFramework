"""Admitted baseline-then-list operations for LifecycleRunner.

Uses the same admission gates, extractors and mappers as restricted discovery,
but does **not** nest a discovery ``RunResult`` or parallel execution claim.
Provider contact occurs only after LifecycleRunner has validated the
specification and acquired durable disposition.

One formal run binds one bridge/exchange session. Operation allowances are
consumed before transmission so failed attempts cannot be repeated. There is
no silent reset of consumed or held session state (R85–R86).
"""

from __future__ import annotations

from dataclasses import dataclass, field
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
from atestframework.adapt.amigent.failures import classify_provider_failure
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
from atestframework.adapt.amigent.observation_privacy import (
    public_observation_failure_category_from_classification,
    public_observation_failure_message,
)
from atestframework.adapt.errors import AdapterError, BaselineError, CommunicationsError
from atestframework.adapt.mcp.baseline_extract import (
    BaselineExtractionError,
    extract_baseline_or_error,
)
from atestframework.adapt.mcp.captured import CapturedFixtureExchange
from atestframework.adapt.mcp.exchange import McpError, McpErrorKind, McpExchange
from atestframework.adapt.mcp.isolated_amigent import (
    is_authorised_isolated_amigent_exchange,
)
from atestframework.adapt.mcp.list_extract import ListExtractionError, extract_list_or_error
from atestframework.adapt.mcp.simulated import SimulatedMcpExchange
from atestframework.adapt.mcp.stdio import is_authorised_fixture_exchange
from atestframework.adapt.observation import (
    ISOLATED_FAKEAMIGA_PROVENANCE_SOURCE,
    OFFLINE_MCP_PROVENANCE_SOURCE,
    ObservationError,
    public_directory_listing_observation_from_listing,
)
from atestframework.capability.baseline import ProviderIndependentBaseline
from atestframework.capability.classification import CapabilityTier
from atestframework.capability.contracts import CompatibilityAssessment


class LifecycleBridgeError(AdapterError):
    """Lifecycle observation bridge refusal (sequence, admission, mapping)."""


@dataclass
class AdmittedLifecycleObservationOps:
    """Exact permitted sequence: one baseline, then one non-recursive ``RAM:`` list.

    Exactly one exchange is bound for the lifetime of this object. Do not reuse
    across formal runs; construct a new bridge instead of resetting allowances.
    """

    exchange: McpExchange
    binding: TargetBinding
    runtime_assertions: RuntimeCompatibilityAssertions | None = None
    _compatibility: CompatibilityAssessment | None = field(default=None, repr=False)
    _held: bool = False
    _baseline_done: bool = False
    _list_done: bool = False
    _baseline_allowance: int = 1
    _list_allowance: int = 1
    _provider_started: bool = False
    _provider_baseline: ProviderIndependentBaseline | None = field(
        default=None, repr=False
    )
    tool_calls: list[str] = field(default_factory=list)
    tool_call_args: list[dict[str, Any]] = field(default_factory=list)
    ordinary_requests_after_hold: int = 0
    wire_requests_at_hold: int | None = None

    def reset_session(self) -> None:
        """Explicitly refused — one bridge/exchange per formal run (R85)."""
        raise LifecycleBridgeError(
            "one bridge/exchange per formal run; silent reset of consumed or "
            "held session state is refused"
        )

    def _require_exchange(self) -> McpExchange:
        if isinstance(self.exchange, SimulatedMcpExchange):
            return self.exchange
        if isinstance(self.exchange, CapturedFixtureExchange):
            return self.exchange
        if is_authorised_fixture_exchange(self.exchange):
            return self.exchange
        if is_authorised_isolated_amigent_exchange(self.exchange):
            return self.exchange
        raise LifecycleBridgeError(
            "exchange is not admitted for the lifecycle observation bridge; "
            "use SimulatedMcpExchange, open_fixture_stdio_exchange, or "
            "open_isolated_amigent_stdio_exchange"
        )

    def _provenance_tier(self) -> CapabilityTier:
        return CapabilityTier.SIMULATED_VERIFICATION

    def _provenance_source(self) -> str:
        if isinstance(self.exchange, SimulatedMcpExchange) or is_authorised_fixture_exchange(
            self.exchange
        ) or isinstance(self.exchange, CapturedFixtureExchange):
            return OFFLINE_MCP_PROVENANCE_SOURCE
        if is_authorised_isolated_amigent_exchange(self.exchange):
            return ISOLATED_FAKEAMIGA_PROVENANCE_SOURCE
        raise LifecycleBridgeError("unable to derive provenance from exchange context")

    def _guard_not_held(self) -> None:
        if self._held:
            self.ordinary_requests_after_hold += 1
            raise CommunicationsError(
                public_observation_failure_message("observation_held")
            )

    def _mark_terminal_hold(self) -> None:
        self._held = True
        mark = getattr(self.exchange, "mark_held", None)
        if callable(mark):
            mark()
        req_count = getattr(self.exchange, "request_count", None)
        if callable(req_count):
            self.wire_requests_at_hold = int(req_count())

    def _ensure_provider_started(self, exchange: McpExchange) -> None:
        """Launch deferred isolated providers only after admission gates."""
        if self._provider_started:
            return
        if isinstance(exchange, SimulatedMcpExchange):
            self._provider_started = True
            return
        if isinstance(exchange, CapturedFixtureExchange):
            self._provider_started = True
            return
        started = bool(getattr(exchange, "_started", True))
        start = getattr(exchange, "start", None)
        if not started and callable(start):
            start()
        self._provider_started = True

    def _public_raise_from_mcp(self, exc: McpError, *, stage: str) -> None:
        classification = classify_provider_failure(
            str(exc),
            interrupted=bool(getattr(exc, "interrupted", False)),
            error_kind=getattr(exc, "error_kind", None),
        )
        if classification.refuse_further_ordinary_ops:
            self._mark_terminal_hold()
        category = public_observation_failure_category_from_classification(
            classification
        )
        message = public_observation_failure_message(category)
        if (
            classification.refuse_further_ordinary_ops
            or classification.is_communications_loss
            or classification.kind.value
            in {
                "interrupted",
                "uncertain_completion",
                "held",
                "not_attempted",
                "conflicting_markers",
                "malformed_marker",
                "unknown_ambiguous",
            }
        ):
            raise CommunicationsError(message) from None
        if stage == "baseline":
            raise BaselineError(message) from None
        raise ObservationError(message) from None

    def _ensure_compatibility(self, exchange: McpExchange) -> None:
        # Cached incompatible assessments must refuse without re-contact (R85).
        if self._compatibility is not None:
            if not self._compatibility.compatible:
                raise LifecycleBridgeError(
                    "lifecycle observation refused: prior incompatible tool "
                    "assessment (cached; provider not re-contacted)"
                )
            return
        self._ensure_provider_started(exchange)
        try:
            assessment = assess_restricted_compatibility(
                exchange, runtime_assertions=self.runtime_assertions
            )
        except McpError as e:
            # Cache a synthetic incompatible assessment so retries cannot bypass.
            self._compatibility = CompatibilityAssessment(
                compatible=False,
                refusal_reasons=["compatibility assessment failed"],
            )
            self._public_raise_from_mcp(e, stage="baseline")
            raise  # pragma: no cover
        except TypeError:
            self._compatibility = CompatibilityAssessment(
                compatible=False,
                refusal_reasons=["compatibility type error"],
            )
            raise LifecycleBridgeError(
                public_observation_failure_message("observation_setup_failed")
            ) from None
        # Always cache, including incompatible, before raising.
        self._compatibility = assessment
        if not assessment.compatible:
            raise LifecycleBridgeError(
                "lifecycle observation refused: compatibility contract not "
                "satisfied (assessment cached)"
            )

    def _verify_roster_binding(
        self, baseline: ProviderIndependentBaseline
    ) -> str | None:
        returned = baseline.target.target_id
        expected = self.binding.expected_roster_id
        if returned is None:
            return "baseline returned no roster id"
        if type(returned) is not str or not returned.strip():
            return "baseline roster id malformed"
        if returned != expected:
            return (
                f"roster identity mismatch: expected {expected!r}, "
                f"returned {returned!r}"
            )
        return None

    def _consume_baseline_allowance(self) -> None:
        if self._baseline_allowance < 1:
            raise LifecycleBridgeError(
                "baseline operation allowance already consumed for this formal run"
            )
        self._baseline_allowance -= 1

    def _consume_list_allowance(self) -> None:
        if self._list_allowance < 1:
            raise LifecycleBridgeError(
                "list operation allowance already consumed for this formal run"
            )
        self._list_allowance -= 1

    def _record_tool_call(self, name: str, arguments: dict[str, Any]) -> None:
        self.tool_calls.append(name)
        self.tool_call_args.append(dict(arguments))

    def capture_baseline(self) -> ProviderIndependentBaseline:
        self._guard_not_held()
        if self._baseline_done:
            raise LifecycleBridgeError("baseline already captured for this run")
        if self._list_done:
            raise LifecycleBridgeError("invalid sequence: list already performed")
        exchange = self._require_exchange()
        admission = assess_operation_admission(
            "amiga_baseline",
            self.binding.tool_arguments(),
            require_machine=self.binding.machine_selector,
        )
        if not admission.admitted:
            raise LifecycleBridgeError(admission.reason)
        # Compatibility (and deferred start) before allowance; consume immediately
        # before the tool transmission so a failed call cannot be repeated.
        self._ensure_compatibility(exchange)
        self._consume_baseline_allowance()
        tool_args = self.binding.tool_arguments()
        self._record_tool_call("amiga_baseline", tool_args)
        try:
            raw = exchange.call_tool("amiga_baseline", tool_args)
        except McpError as e:
            self._public_raise_from_mcp(e, stage="baseline")
            raise  # pragma: no cover
        except Exception:
            raise BaselineError(
                public_observation_failure_message("observation_host_processing_failed")
            ) from None
        try:
            extraction = extract_baseline_or_error(raw)
        except BaselineExtractionError:
            self._mark_terminal_hold()
            raise BaselineError(
                public_observation_failure_message("observation_identity_uncertain")
            ) from None
        if extraction.is_error:
            # Treat tool-error text through the classifier (no raw leak).
            fake = McpError(
                extraction.error_text or "baseline tool error",
                error_kind=McpErrorKind.TOOL_ERROR,
            )
            self._public_raise_from_mcp(fake, stage="baseline")
            raise  # pragma: no cover
        provenance = self._provenance_tier()
        source = self._provenance_source()
        try:
            baseline = map_amiga_baseline(
                extraction.payload,
                provenance_tier=provenance,
                provenance_source=source,
            )
        except BaselineIdentityError:
            self._mark_terminal_hold()
            raise BaselineError(
                public_observation_failure_message("observation_identity_uncertain")
            ) from None
        except BaselineMappingError:
            self._mark_terminal_hold()
            raise BaselineError(
                public_observation_failure_message("observation_host_processing_failed")
            ) from None
        if baseline.provenance_tier != CapabilityTier.SIMULATED_VERIFICATION.value:
            raise BaselineError(
                public_observation_failure_message("observation_host_processing_failed")
            )
        if baseline.provenance_source != source:
            raise BaselineError(
                public_observation_failure_message("observation_host_processing_failed")
            )
        # Roster identity must match before the sequence may proceed to listing.
        identity_error = self._verify_roster_binding(baseline)
        if identity_error is not None:
            self._mark_terminal_hold()
            raise BaselineError(
                public_observation_failure_message("observation_identity_uncertain")
            ) from None
        self._provider_baseline = baseline
        self._baseline_done = True
        return baseline

    def observe_ram_list(self) -> tuple[ProviderIndependentListing, dict[str, Any]]:
        """Return mapped listing plus public observation dict."""
        self._guard_not_held()
        if not self._baseline_done:
            raise LifecycleBridgeError(
                "refusing list before admitted baseline in this run"
            )
        if self._list_done:
            raise LifecycleBridgeError("directory listing already performed for this run")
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
            raise LifecycleBridgeError(admission.reason)
        gate = assess_amiga_list_arguments(
            list_args, require_machine=self.binding.machine_selector
        )
        if not gate.admitted or gate.normalised_arguments is None:
            raise LifecycleBridgeError(gate.reason)
        self._ensure_compatibility(exchange)
        # Consume immediately before tool transmission.
        self._consume_list_allowance()
        normalised = dict(gate.normalised_arguments)
        self._record_tool_call(ADMITTED_LIST_TOOL, normalised)
        try:
            raw = exchange.call_tool(ADMITTED_LIST_TOOL, normalised)
        except McpError as e:
            self._public_raise_from_mcp(e, stage="list")
            raise  # pragma: no cover
        except Exception:
            raise ObservationError(
                public_observation_failure_message("observation_host_processing_failed")
            ) from None
        try:
            extraction = extract_list_or_error(raw)
        except ListExtractionError:
            raise ObservationError(
                public_observation_failure_message("observation_malformed_or_ambiguous")
            ) from None
        if extraction.is_error:
            fake = McpError(
                extraction.error_text or "list tool error",
                error_kind=McpErrorKind.TOOL_ERROR,
            )
            self._public_raise_from_mcp(fake, stage="list")
            raise  # pragma: no cover
        provenance = self._provenance_tier()
        source = self._provenance_source()
        try:
            listing = map_amiga_list(
                extraction.formatted_listing,
                path=ADMITTED_LIST_PATH,
                recursive=False,
                empty_directory=extraction.empty_directory,
                provenance_tier=provenance,
                provenance_source=source,
            )
        except ListMappingError:
            raise ObservationError(
                public_observation_failure_message("observation_host_processing_failed")
            ) from None
        if listing.provenance_tier != CapabilityTier.SIMULATED_VERIFICATION.value:
            raise ObservationError(
                public_observation_failure_message("observation_host_processing_failed")
            )
        if listing.provenance_source != source:
            raise ObservationError(
                public_observation_failure_message("observation_host_processing_failed")
            )
        public = public_directory_listing_observation_from_listing(listing)
        self._list_done = True
        return listing, public

    def refuse_further_provider_ops(self) -> None:
        """After hold or completed sequence, refuse unexpected tool use."""
        self._guard_not_held()
