"""List-only admitted operations for Phase 3 physical formal observation.

Reuses the lifecycle bridge admission, compatibility, extraction, mapping,
classification and privacy path, with three differences:

- no ``amiga_baseline`` call and no baseline-first requirement (stage 3 projects
  the retained Observed baseline instead);
- admits only an ``AuthorisedRestrictedPhysicalExchange`` (deferred start) or,
  for offline unit tests, a ``SimulatedMcpExchange``;
- provenance is ``observed`` / ``restricted_physical_observation`` only for a
  genuine non-fictional formal-observation physical exchange. Path verification
  stays ``simulated_verification`` / ``restricted_physical_path_verification``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from atestframework.adapt.amigent.failures import classify_provider_failure
from atestframework.adapt.amigent.lifecycle_bridge import (
    AdmittedLifecycleObservationOps,
    LifecycleBridgeError,
)
from atestframework.adapt.amigent.physical_authorisation import (
    FORMAL_OBSERVATION_CLASS,
)
from atestframework.adapt.mcp.exchange import McpExchange
from atestframework.adapt.mcp.physical_launch import (
    AuthorisedRestrictedPhysicalExchange,
    is_authorised_restricted_physical_exchange,
)
from atestframework.adapt.mcp.simulated import SimulatedMcpExchange
from atestframework.adapt.observation import (
    OFFLINE_MCP_PROVENANCE_SOURCE,
    PATH_VERIFICATION_PROVENANCE_SOURCE,
    PHYSICAL_OBSERVATION_PROVENANCE_SOURCE,
)
from atestframework.capability.baseline import ProviderIndependentBaseline
from atestframework.capability.classification import CapabilityTier

CONTEXT_OBSERVED = "observed_physical"
CONTEXT_PATH_VERIFICATION = "path_verification"
CONTEXT_OFFLINE = "offline_simulated"


def physical_exchange_context(exchange: Any) -> str:
    """Derive provenance context from the trusted exchange (never a caller flag)."""
    if isinstance(exchange, AuthorisedRestrictedPhysicalExchange):
        if not is_authorised_restricted_physical_exchange(exchange):
            raise LifecycleBridgeError(
                "formal observation refuses a restricted physical exchange whose "
                "launch ownership no longer verifies"
            )
        auth = exchange.bound_authorisation
        if getattr(auth, "operation_class", None) != FORMAL_OBSERVATION_CLASS:
            raise LifecycleBridgeError(
                "formal observation requires a formal_observation authorisation "
                "(discovery-only contracts do not authorise formal execution)"
            )
        if exchange.path_verification or auth.path_verification or auth.fictional:
            return CONTEXT_PATH_VERIFICATION
        if auth.contact_mode == "physical" and auth.fictional is False:
            return CONTEXT_OBSERVED
        raise LifecycleBridgeError("unable to derive physical provenance context")
    if isinstance(exchange, SimulatedMcpExchange):
        return CONTEXT_OFFLINE
    raise LifecycleBridgeError(
        "exchange is not admitted for physical formal observation; use the "
        "restricted physical launcher (start=False) or SimulatedMcpExchange"
    )


@dataclass
class AdmittedFormalObservationListOps(AdmittedLifecycleObservationOps):
    """Exactly one admitted ``amiga_list(RAM:, recursive=False)`` per formal run."""

    # Called with "provider_start" before deferred launch and "list" before the
    # tool transmission (session deadline / operation timeouts). Raising refuses.
    pre_transmission_guard: Callable[[str], None] | None = field(
        default=None, repr=False
    )
    # Execution lease / deferred launch revalidation, called with the same
    # phases before ``pre_transmission_guard``. Mandatory for physical contexts;
    # raising ``LifecycleBridgeError`` refuses before provider contact and holds.
    lease_guard: Callable[[str], None] | None = field(default=None, repr=False)

    def _require_lease(self, phase: str) -> None:
        if self._context == CONTEXT_OFFLINE:
            return
        if self.lease_guard is None:
            self._mark_terminal_hold()
            raise LifecycleBridgeError(
                f"formal observation refused before {phase}: no execution lease "
                "guard bound to this physical exchange"
            )
        try:
            self.lease_guard(phase)
        except LifecycleBridgeError:
            self._mark_terminal_hold()
            raise
        except Exception as e:  # noqa: BLE001 — any revalidation failure refuses
            self._mark_terminal_hold()
            raise LifecycleBridgeError(
                f"formal observation refused before {phase}: {e}"
            ) from None

    def _admit_fresh_session(self) -> None:
        exchange = self.exchange
        if getattr(exchange, "_lifecycle_observation_bound", False):
            raise LifecycleBridgeError(
                "formal observation refuses an exchange already bound to another "
                "formal lifecycle run"
            )
        context = physical_exchange_context(exchange)
        if context in (CONTEXT_OBSERVED, CONTEXT_PATH_VERIFICATION):
            if bool(getattr(exchange, "_started", False)):
                raise LifecycleBridgeError(
                    "formal observation refuses an already-started provider "
                    "session; open with start=False for deferred launch"
                )
            transport = getattr(exchange, "transport", None)
            pid_attr = getattr(transport, "pid", None) if transport is not None else None
            pid = pid_attr() if callable(pid_attr) else pid_attr
            if pid is not None:
                raise LifecycleBridgeError(
                    "formal observation refuses a provider session that already "
                    "has a subprocess"
                )
        else:
            req = getattr(exchange, "request_count", None)
            if callable(req) and int(req()) > 0:
                raise LifecycleBridgeError(
                    "formal observation refuses a previously consumed simulated "
                    "exchange session"
                )
            if bool(getattr(exchange, "is_held", lambda: False)()):
                raise LifecycleBridgeError(
                    "formal observation refuses a held simulated exchange session"
                )
        self._context = context
        object.__setattr__(exchange, "_lifecycle_observation_bound", True)

    @property
    def context(self) -> str:
        return self._context

    @property
    def genuine_physical(self) -> bool:
        return self._context == CONTEXT_OBSERVED

    def _require_exchange(self) -> McpExchange:
        if physical_exchange_context(self.exchange) != self._context:
            raise LifecycleBridgeError("formal observation exchange context changed")
        return self.exchange

    def _provenance_tier(self) -> CapabilityTier:
        if self._context == CONTEXT_OBSERVED:
            return CapabilityTier.OBSERVED
        return CapabilityTier.SIMULATED_VERIFICATION

    def _provenance_source(self) -> str:
        if self._context == CONTEXT_OBSERVED:
            return PHYSICAL_OBSERVATION_PROVENANCE_SOURCE
        if self._context == CONTEXT_PATH_VERIFICATION:
            return PATH_VERIFICATION_PROVENANCE_SOURCE
        return OFFLINE_MCP_PROVENANCE_SOURCE

    def _ensure_provider_started(self, exchange: McpExchange) -> None:
        if self._provider_started:
            return
        if isinstance(exchange, SimulatedMcpExchange):
            self._provider_started = True
            return
        if bool(getattr(exchange, "_started", False)):
            raise LifecycleBridgeError(
                "formal observation refuses a provider session started outside "
                "deferred admission for this formal run"
            )
        self._require_lease("provider_start")
        if self.pre_transmission_guard is not None:
            self.pre_transmission_guard("provider_start")
        # One launch attempt only: mark before start so no path re-enters it.
        self._provider_started = True
        exchange.start()

    def _consume_list_allowance(self) -> None:
        super()._consume_list_allowance()
        self._require_lease("list")
        if self.pre_transmission_guard is None:
            return
        try:
            self.pre_transmission_guard("list")
        except Exception:  # noqa: BLE001 — session limit before transmission
            self._raise_classified(
                classify_provider_failure(
                    "session limit reached before list transmission",
                    interrupted=True,
                )
            )

    def _check_list_precondition(self) -> None:
        """Formal observation lists without a fresh baseline (retained projection)."""

    def capture_baseline(self) -> ProviderIndependentBaseline:
        raise LifecycleBridgeError(
            "formal observation never calls amiga_baseline; stage 3 projects the "
            "retained Observed baseline"
        )


__all__ = [
    "AdmittedFormalObservationListOps",
    "CONTEXT_OBSERVED",
    "CONTEXT_OFFLINE",
    "CONTEXT_PATH_VERIFICATION",
    "physical_exchange_context",
]
