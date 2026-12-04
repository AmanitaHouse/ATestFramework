"""Sealed execution lease for Phase 3 formal observation (single completion owner).

A prepare-without-launch path (outside the core runner) validates the session
contract, claims authorisation, calls ``DispositionStore.begin_execution``
exactly once and seals this lease. ``LifecycleRunner.run(execution_lease=...)``
then uses ``lease.run_id`` instead of beginning its own execution and defers
``complete_execution`` to the physical finaliser.

Ordinary construction is refused; only ``seal_formal_observation_execution_lease``
creates instances. A lease is single-use: the runner consumes it after
verification and marks it admitted only after stage-1 capability admission.
Provider startup and list transmission require a consumed **and** admitted
lease, so direct adapter invocation on a prepared session is refused.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

_LEASE_SEAL = object()
_HEX64 = re.compile(r"^[0-9a-f]{64}$")

FORMAL_OBSERVATION_OPERATION_CLASS = "formal_observation"


@dataclass(frozen=True)
class FormalObservationExecutionLease:
    run_id: str
    target_id: str
    test_id: str
    test_specification_digest: str
    authorisation_id: str
    session_id: str
    contract_digest: str
    claim_path: str
    # Opaque reference to the sealed admission ownership (verified by the adapter).
    ownership: Any = field(repr=False, compare=False)
    ownership_record: str = ""
    fictional: bool = True
    operation_class: str = FORMAL_OBSERVATION_OPERATION_CLASS
    # Disposition store root that holds the lease run's exclusion.
    authoritative_root: str = ""
    _seal: object = field(default=None, repr=False, compare=False)
    _state: dict = field(default_factory=dict, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self._seal is not _LEASE_SEAL:
            raise PermissionError(
                "FormalObservationExecutionLease requires "
                "seal_formal_observation_execution_lease; forged construction refused"
            )
        for name in ("run_id", "target_id", "test_id", "authorisation_id",
                     "session_id", "contract_digest", "claim_path",
                     "authoritative_root"):
            value = getattr(self, name)
            if type(value) is not str or not value.strip():  # noqa: E721
                raise PermissionError(f"execution lease {name} must be non-empty")
        if not _HEX64.match(self.test_specification_digest):
            raise PermissionError(
                "execution lease test_specification_digest must be 64 hex chars"
            )
        if self.operation_class != FORMAL_OBSERVATION_OPERATION_CLASS:
            raise PermissionError(
                f"execution lease operation_class {self.operation_class!r} refused"
            )
        if type(self.fictional) is not bool:  # noqa: E721
            raise PermissionError("execution lease fictional must be a Boolean")

    def is_genuine(self) -> bool:
        return self._seal is _LEASE_SEAL

    @property
    def consumed(self) -> bool:
        return bool(self._state.get("consumed"))

    def consume(self) -> None:
        """Mark the lease used by one runner invocation (no reuse)."""
        if self._state.get("consumed"):
            raise PermissionError(
                "execution lease already consumed; one runner invocation per lease"
            )
        self._state["consumed"] = True

    @property
    def admitted(self) -> bool:
        return bool(self._state.get("admitted"))

    def mark_admitted(self) -> None:
        """Record stage-1 lifecycle admission of the consumed lease (once)."""
        if not self._state.get("consumed"):
            raise PermissionError(
                "execution lease must be consumed by the runner before admission"
            )
        if self._state.get("admitted"):
            raise PermissionError("execution lease already admitted")
        self._state["admitted"] = True

    def to_public_dict(self) -> dict[str, Any]:
        """Identifiers and digests only (no local paths)."""
        return {
            "run_id": self.run_id,
            "target_id": self.target_id,
            "test_id": self.test_id,
            "test_specification_digest": self.test_specification_digest,
            "authorisation_id": self.authorisation_id,
            "session_id": self.session_id,
            "contract_digest": self.contract_digest,
            "operation_class": self.operation_class,
            "fictional": self.fictional,
        }


def seal_formal_observation_execution_lease(
    *,
    run_id: str,
    target_id: str,
    test_id: str,
    test_specification_digest: str,
    authorisation_id: str,
    session_id: str,
    contract_digest: str,
    claim_path: str,
    ownership: Any,
    ownership_record: str = "",
    fictional: bool,
    authoritative_root: str,
) -> FormalObservationExecutionLease:
    return FormalObservationExecutionLease(
        run_id=run_id,
        target_id=target_id,
        test_id=test_id,
        test_specification_digest=test_specification_digest,
        authorisation_id=authorisation_id,
        session_id=session_id,
        contract_digest=contract_digest,
        claim_path=claim_path,
        ownership=ownership,
        ownership_record=ownership_record,
        fictional=fictional,
        authoritative_root=authoritative_root,
        _seal=_LEASE_SEAL,
    )


def is_genuine_execution_lease(lease: Any) -> bool:
    return isinstance(lease, FormalObservationExecutionLease) and lease.is_genuine()


__all__ = [
    "FORMAL_OBSERVATION_OPERATION_CLASS",
    "FormalObservationExecutionLease",
    "is_genuine_execution_lease",
    "seal_formal_observation_execution_lease",
]
