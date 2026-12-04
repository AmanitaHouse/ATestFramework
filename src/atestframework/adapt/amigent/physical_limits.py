"""Physical Stage 2 session time limits (readiness §8).

Hard-enforced where the existing provider contract allows. TCP connect and TLS
handshake are not independently exposed by AmiGent MCP; they are recorded as
requirements and covered by the operation budget — not silently substituted.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Literal

# Agreed readiness limits (seconds).
PROVIDER_PROCESS_WALL_S = 120.0
TCP_CONNECT_S = 10.0
TLS_HANDSHAKE_S = 15.0
BASELINE_OPERATION_S = 60.0

Enforcement = Literal["hard", "covered_by_operation_budget", "not_independently_available"]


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
        "hard",
        "Framework wall clock; process terminated on expiry",
    ),
    LimitSpec(
        "tcp_connect",
        TCP_CONNECT_S,
        "not_independently_available",
        (
            "AmiGent MCP does not expose an independent TCP connect deadline; "
            "connect occurs inside tools/call and is covered by baseline_operation"
        ),
    ),
    LimitSpec(
        "tls_handshake",
        TLS_HANDSHAKE_S,
        "not_independently_available",
        (
            "AmiGent MCP does not expose an independent TLS handshake deadline; "
            "handshake occurs inside tools/call and is covered by baseline_operation"
        ),
    ),
    LimitSpec(
        "baseline_operation",
        BASELINE_OPERATION_S,
        "hard",
        "MCP tools/call send_timeout for the single amiga_baseline request",
    ),
)


@dataclass
class SessionDeadline:
    """Overall process wall that successive phase budgets cannot bypass."""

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
        """Cap a phase timeout so it cannot exceed remaining wall budget."""
        rem = self.remaining()
        if rem <= 0:
            self.raise_if_expired(phase="cap")
        return min(requested, rem)

    def to_dict(self) -> dict[str, Any]:
        return {
            "wall_seconds": self.wall_seconds,
            "remaining": self.remaining(),
            "expired": self.expired(),
            "catalog": [s.to_dict() for s in LIMIT_CATALOG],
        }


__all__ = [
    "BASELINE_OPERATION_S",
    "LIMIT_CATALOG",
    "LimitSpec",
    "PROVIDER_PROCESS_WALL_S",
    "SessionDeadline",
    "TCP_CONNECT_S",
    "TLS_HANDSHAKE_S",
]
