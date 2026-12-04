"""Physical Stage 2 session time limits (ratified initial supervised model).

ProviderLifetimeGuard independently terminates the provider when the overall
lifetime expires. MCP send_timeout only bounds writing a request — response
wait uses session default_timeout; both are capped from the overall operation
budget that includes connection and TLS handshake time.

ADR-0011 (accepted): 120 s provider lifetime; 60 s combined baseline operation
budget for the initial supervised session. Independent 10 s / 15 s TCP/TLS
limits are withdrawn for that initial session (still unavailable via MCP).
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Literal

# Ratified maxima for the initial supervised physical session (ADR-0011).
PROVIDER_PROCESS_WALL_S = 120.0
BASELINE_OPERATION_S = 60.0
# Historical figures — withdrawn as mandatory for the initial supervised session.
TCP_CONNECT_S = 10.0
TLS_HANDSHAKE_S = 15.0

Enforcement = Literal[
    "ratified_maximum",
    "verified_hard",
    "covered_by_combined_operation_budget",
    "withdrawn_for_initial_supervised_session",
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
        "ratified_maximum",
        (
            "ADR-0011 ratified maximum 120s. ProviderLifetimeGuard terminates the "
            "provider on expiry. Mechanism verified with short-duration tests."
        ),
    ),
    LimitSpec(
        "baseline_operation",
        BASELINE_OPERATION_S,
        "ratified_maximum",
        (
            "ADR-0011 ratified maximum 60s combined budget including TCP "
            "connection, TLS handshake, send, response wait and collection."
        ),
    ),
    LimitSpec(
        "tcp_connect",
        TCP_CONNECT_S,
        "withdrawn_for_initial_supervised_session",
        (
            "Previous independent 10s requirement withdrawn for the initial "
            "supervised session (ADR-0011); covered by combined operation budget. "
            "Still not independently available via AmiGent MCP."
        ),
    ),
    LimitSpec(
        "tls_handshake",
        TLS_HANDSHAKE_S,
        "withdrawn_for_initial_supervised_session",
        (
            "Previous independent 15s requirement withdrawn for the initial "
            "supervised session (ADR-0011); covered by combined operation budget. "
            "Still not independently available via AmiGent MCP."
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

    def elapsed(self) -> float:
        return max(0.0, time.monotonic() - self.started_monotonic)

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
            "elapsed": self.elapsed(),
            "expired": self.expired(),
            "terminates_process": False,
            "catalog": [s.to_dict() for s in LIMIT_CATALOG],
        }


@dataclass
class ProviderLifetimeGuard:
    """Independently terminate the provider when the overall lifetime expires.

    Remains armed through setup, operation and provider termination. Callers
    must not stop the watchdog until after verified process exit (or forced
    termination attempt).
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
        """Disarm after provider termination — not before."""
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

    def elapsed(self) -> float:
        return max(0.0, time.monotonic() - self._started_monotonic)

    def to_dict(self) -> dict[str, Any]:
        return {
            "wall_seconds": self.wall_seconds,
            "remaining": self.remaining(),
            "elapsed": self.elapsed(),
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
    """Cap send_timeout and response default_timeout from the remaining budget.

    The budget already accounts for elapsed setup (connection/handshake may
    occur inside the baseline tools/call under AmiGent).
    """
    budget = max(0.05, float(operation_budget_s))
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
