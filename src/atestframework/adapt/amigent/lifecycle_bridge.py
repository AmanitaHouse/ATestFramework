"""Admitted baseline-then-list operations for LifecycleRunner.

Uses the same admission gates, extractors and mappers as restricted discovery,
but does **not** nest a discovery ``RunResult`` or parallel execution claim.
Provider contact occurs only after LifecycleRunner has validated the
specification and acquired durable disposition.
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
    """Exact permitted sequence: one baseline, then one non-recursive ``RAM:`` list."""

    exchange: McpExchange
    binding: TargetBinding
    runtime_assertions: RuntimeCompatibilityAssertions | None = None
    _compatibility: CompatibilityAssessment | None = field(default=None, repr=False)
    _held: bool = False
    _baseline_done: bool = False
    _list_done: bool = False
    _provider_baseline: ProviderIndependentBaseline | None = field(
        default=None, repr=False
    )
    tool_calls: list[str] = field(default_factory=list)
    ordinary_requests_after_hold: int = 0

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
                "communications-loss hold active; ordinary target operations refused"
            )

    def _map_provider_failure(self, exc: BaseException) -> None:
        if isinstance(exc, McpError):
            if exc.interrupted or exc.error_kind is McpErrorKind.INTERRUPTED:
                self._held = True
                mark = getattr(self.exchange, "mark_held", None)
                if callable(mark):
                    mark()
                raise CommunicationsError(str(exc) or "provider interrupted") from exc
            # Terminal hold-style tool errors.
            text = str(exc)
            if "held" in text.lower() or "AMIGENT_TESTING_ERR=held" in text:
                self._held = True
                mark = getattr(self.exchange, "mark_held", None)
                if callable(mark):
                    mark()
                raise CommunicationsError(text) from exc
            raise AdapterError(text) from exc
        raise AdapterError(str(exc) or type(exc).__name__) from exc

    def _ensure_compatibility(self, exchange: McpExchange) -> None:
        if self._compatibility is not None:
            return
        try:
            assessment = assess_restricted_compatibility(
                exchange, runtime_assertions=self.runtime_assertions
            )
        except McpError as e:
            self._map_provider_failure(e)
            raise  # pragma: no cover
        except TypeError as e:
            raise LifecycleBridgeError(str(e)) from e
        self._compatibility = assessment
        if not assessment.compatible:
            raise LifecycleBridgeError(
                "compatibility contract not satisfied: "
                + "; ".join(assessment.refusal_reasons or ["unspecified"])
            )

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
        self._ensure_compatibility(exchange)
        try:
            raw = exchange.call_tool("amiga_baseline", self.binding.tool_arguments())
            self.tool_calls.append("amiga_baseline")
        except McpError as e:
            self._map_provider_failure(e)
            raise  # pragma: no cover
        except Exception as e:  # noqa: BLE001
            raise AdapterError(str(e) or type(e).__name__) from e
        try:
            extraction = extract_baseline_or_error(raw)
        except BaselineExtractionError as e:
            raise BaselineError(f"baseline response malformed: {e}") from e
        if extraction.is_error:
            raise BaselineError(extraction.error_text or "baseline tool error")
        provenance = self._provenance_tier()
        source = self._provenance_source()
        try:
            baseline = map_amiga_baseline(
                extraction.payload,
                provenance_tier=provenance,
                provenance_source=source,
            )
        except (BaselineIdentityError, BaselineMappingError) as e:
            raise BaselineError(f"baseline mapping failed: {e}") from e
        if baseline.provenance_tier != CapabilityTier.SIMULATED_VERIFICATION.value:
            raise BaselineError(
                "simulated verification must not be recorded as Exposed or Observed"
            )
        if baseline.provenance_source != source:
            raise BaselineError("baseline provenance_source mismatch vs exchange context")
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
        try:
            raw = exchange.call_tool(ADMITTED_LIST_TOOL, dict(gate.normalised_arguments))
            self.tool_calls.append(ADMITTED_LIST_TOOL)
        except McpError as e:
            self._map_provider_failure(e)
            raise  # pragma: no cover
        except Exception as e:  # noqa: BLE001
            raise AdapterError(str(e) or type(e).__name__) from e
        try:
            extraction = extract_list_or_error(raw)
        except ListExtractionError as e:
            raise ObservationError(f"list response malformed: {e}") from e
        if extraction.is_error:
            raise ObservationError(extraction.error_text or "list tool error")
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
        except ListMappingError as e:
            raise ObservationError(f"list mapping failed: {e}") from e
        if listing.provenance_tier != CapabilityTier.SIMULATED_VERIFICATION.value:
            raise ObservationError(
                "simulated verification must not be recorded as Exposed or Observed"
            )
        if listing.provenance_source != source:
            raise ObservationError(
                "listing provenance_source mismatch vs exchange context"
            )
        public = public_directory_listing_observation_from_listing(listing)
        self._list_done = True
        return listing, public

    def refuse_further_provider_ops(self) -> None:
        """After hold or completed sequence, refuse unexpected tool use."""
        self._guard_not_held()
