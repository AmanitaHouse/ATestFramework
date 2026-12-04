"""Physical Stage 2 session time limits (readiness §8).

SessionDeadline alone is not termination. ProviderLifetimeGuard independently
terminates the provider when the overall lifetime expires. MCP send_timeout
only bounds writing a request — response wait uses session default_timeout;
both are capped from the overall operation budget.

The agreed 120s / 60s figures are catalogued as intended bounds. Do not treat
them as verified-hard until short-duration subprocess tests confirm termination.
The independently configurable 10s TCP and 15s TLS limits are unavailable through
the current MCP interface; the smallest defensible alternative is coverage by
the overall baseline operation budget (proposed, not silently ratified).
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Literal

# Catalogued intended limits (seconds). Verified-hard only after subprocess proof.
PROVIDER_PROCESS_WALL_S = 120.0
TCP_CONNECT_S = 10.0
TLS_HANDSHAKE_S = 15.0
BASELINE_OPERATION_S = 60.0

Enforcement = Literal[
    "intended_pending_verification",
    "verified_hard",
    "covered_by_operation_budget",
    "not_independently_available",
]


@dataclass(frozen=True)
class LimitSpec:
    name: str
    seconds: float
    enforcement: Enforcement
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "seconds": self.seconds,
            "enforcement": self.enforcement,
            "note": self.note,
        }


LIMIT_CATALOG: tuple[LimitSpec, ...] = (
    LimitSpec(
        "provider_process_wall",
        PROVIDER_PROCESS_WALL_S,
        "intended_pending_verification",
        (
            "Framework wall clock; ProviderLifetimeGuard terminates the provider "
            "on expiry. Catalogued as intended until short subprocess tests verify."
        ),
    ),
    LimitSpec(
        "tcp_connect",
        TCP_CONNECT_S,
        "not_independently_available",
        (
            "AmiGent MCP does not expose an independent TCP connect deadline. "
            "Proposed smallest alternative: cover under baseline_operation budget "
            "(not silently ratified as replacing the 10s requirement)."
        ),
    ),
    LimitSpec(
        "tls_handshake",
        TLS_HANDSHAKE_S,
        "not_independently_available",
        (
            "AmiGent MCP does not expose an independent TLS handshake deadline. "
            "Proposed smallest alternative: cover under baseline_operation budget "
            "(not silently ratified as replacing the 15s requirement)."
        ),
    ),
    LimitSpec(
        "baseline_operation",
        BASELINE_OPERATION_S,
        "intended_pending_verification",
        (
            "Overall baseline operation budget covering setup remainder, send, "
            "response wait and termination accounting. Distinct from MCP "
            "send_timeout (write-only). Intended until verified by subprocess tests."
        ),
    ),
)


@dataclass
class SessionDeadline:
    """Remaining-time calculator. Does not terminate processes by itself."""

    wall_seconds: float = PROVIDER_PROCESS_WALL_S
    started_monotonic: float = field(default_factory=time.monotonic)

    def remaining(self) -> float:
        return max(0.0, self.wall_seconds - (time.monotonic() - self.started_monotonic))

    def expired(self) -> bool:
        return self.remaining() <= 0.0

    def raise_if_expired(self, *, phase: str) -> None:
        if self.expired():
            raise TimeoutError(
                f"physical session provider wall clock expired during {phase!r} "
                f"(limit={self.wall_seconds}s); stop, hold, no retry"
            )

    def capped(self, requested: float) -> float:
        rem = self.remaining()
        if rem <= 0:
            self.raise_if_expired(phase="cap")
        return min(requested, rem)

    def to_dict(self) -> dict[str, Any]:
        return {
            "wall_seconds": self.wall_seconds,
            "remaining": self.remaining(),
            "expired": self.expired(),
            "terminates_process": False,
            "catalog": [s.to_dict() for s in LIMIT_CATALOG],
        }


@dataclass
class ProviderLifetimeGuard:
    """Independently terminate the provider when the overall lifetime expires.

    Accounts for setup, send, response wait and termination by enforcing a
    single wall from admission start. Expiry triggers force_terminate and a
    caller-supplied interrupt hook for conservative disposition.
    """

    wall_seconds: float
    force_terminate: Callable[[], None]
    on_expire: Callable[[], None] | None = None
    _started_monotonic: float = field(default_factory=time.monotonic, init=False)
    _timer: threading.Timer | None = field(default=None, init=False, repr=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)
    _fired: bool = field(default=False, init=False)
    _stopped: bool = field(default=False, init=False)
    expire_detail: dict[str, Any] = field(default_factory=dict, init=False)

    def start(self) -> None:
        with self._lock:
            if self._timer is not None or self._stopped:
                return
            delay = max(0.001, float(self.wall_seconds))
            self._timer = threading.Timer(delay, self._fire)
            self._timer.daemon = True
            self._timer.start()

    def _fire(self) -> None:
        with self._lock:
            if self._stopped or self._fired:
                return
            self._fired = True
            self.expire_detail = {
                "expired": True,
                "wall_seconds": self.wall_seconds,
                "elapsed": time.monotonic() - self._started_monotonic,
                "action": "force_terminate",
            }
        try:
            self.force_terminate()
        finally:
            if self.on_expire is not None:
                try:
                    self.on_expire()
                except Exception:  # noqa: BLE001
                    pass

    def stop(self) -> None:
        with self._lock:
            self._stopped = True
            t = self._timer
            self._timer = None
        if t is not None:
            t.cancel()

    @property
    def fired(self) -> bool:
        return self._fired

    def remaining(self) -> float:
        return max(0.0, self.wall_seconds - (time.monotonic() - self._started_monotonic))

    def mark_verified_hard(self, catalog_name: str) -> LimitSpec:
        """Return a LimitSpec stamped verified_hard after subprocess proof."""
        for spec in LIMIT_CATALOG:
            if spec.name == catalog_name:
                return LimitSpec(
                    name=spec.name,
                    seconds=spec.seconds,
                    enforcement="verified_hard",
                    note=spec.note + " Verified by controlled short-duration subprocess test.",
                )
        raise KeyError(catalog_name)

    def to_dict(self) -> dict[str, Any]:
        return {
            "wall_seconds": self.wall_seconds,
            "remaining": self.remaining(),
            "fired": self._fired,
            "stopped": self._stopped,
            "expire_detail": dict(self.expire_detail),
            "terminates_process": True,
        }


def apply_operation_timeouts(
    *,
    exchange: Any,
    operation_budget_s: float,
) -> dict[str, float]:
    """Cap send_timeout and response default_timeout from the operation budget.

    send_timeout alone does not bound the complete baseline operation.
    """
    budget = max(0.05, float(operation_budget_s))
    # Split remaining budget: send gets a minority share; response wait the rest.
    send_s = min(budget, max(0.05, budget * 0.25))
    response_s = max(0.05, budget - send_s)
    transport = getattr(exchange, "transport", None)
    if transport is not None and hasattr(transport, "send_timeout"):
        transport.send_timeout = send_s
    session = getattr(exchange, "session", None)
    if session is not None and hasattr(session, "default_timeout"):
        session.default_timeout = response_s
    return {"send_timeout_s": send_s, "response_timeout_s": response_s, "budget_s": budget}


__all__ = [
    "BASELINE_OPERATION_S",
    "LIMIT_CATALOG",
    "LimitSpec",
    "PROVIDER_PROCESS_WALL_S",
    "ProviderLifetimeGuard",
    "SessionDeadline",
    "TCP_CONNECT_S",
    "TLS_HANDSHAKE_S",
    "apply_operation_timeouts",
]
