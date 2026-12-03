from __future__ import annotations

from atestframework.adapt.protocol import CapabilitySet, ResourceSnapshot
from atestframework.disposition.store import DispositionStore
from atestframework.model.types import BLOCKED_PHYSICAL_OPS, Operation, TestDefinition
from atestframework.validate.validate import MUTATING_OPS


class AdmissionError(Exception):
    def __init__(self, message: str, *, test_specific: bool = True) -> None:
        super().__init__(message)
        self.test_specific = test_specific


def check_disposition(store: DispositionStore, target_id: str) -> None:
    """Stage-1 prerequisite: durable disposition before any adapter contact."""
    ok, reason = store.is_admissible(target_id)
    if not ok:
        raise AdmissionError(reason, test_specific=False)


def admit_capabilities(defn: TestDefinition, caps: CapabilitySet) -> None:
    """Stage-1 prerequisite: environment and capabilities (after probe)."""
    if not caps.fictional:
        raise AdmissionError(
            "non-fictional adapter refused in host-only increment",
            test_specific=False,
        )
    if caps.environment != defn.environment:
        raise AdmissionError(
            f"environment mismatch: need {defn.environment!r}, "
            f"adapter reports {caps.environment!r}",
            test_specific=True,
        )
    missing = [c for c in defn.required_capabilities if c not in caps.capabilities]
    if missing:
        raise AdmissionError(
            f"missing capabilities: {', '.join(missing)}",
            test_specific=True,
        )


def admit_resources_and_safety(
    defn: TestDefinition,
    resources: ResourceSnapshot,
) -> None:
    """Stage-2 resource and write-scope admission (after resource query)."""
    usable = resources.free_bytes - resources.reserve_bytes
    if usable < defn.resources.min_free_bytes:
        raise AdmissionError(
            f"insufficient free memory after reserve: have {usable}, "
            f"need {defn.resources.min_free_bytes}",
            test_specific=True,
        )
    for op in (*defn.prepare, *defn.execute, *defn.cleanup):
        _assess_op(op, defn.safety.write_scope)


def _assess_op(op: Operation, write_scope: str) -> None:
    name = op.op.lower()
    if name in BLOCKED_PHYSICAL_OPS:
        raise AdmissionError(
            f"operation {op.op!r} refused: general physical EXEC blocked "
            "(AmiGent Area C incomplete)",
            test_specific=True,
        )
    if name in MUTATING_OPS and write_scope != "ram_volatile":
        raise AdmissionError(
            f"operation {op.op!r} refused: write_scope {write_scope!r} not admitted",
            test_specific=True,
        )


# Back-compat name used by older tests — disposition must already be checked.
def admit_test(
    defn: TestDefinition,
    *,
    caps: CapabilitySet,
    resources: ResourceSnapshot,
    store: DispositionStore,
    target_id: str,
) -> None:
    check_disposition(store, target_id)
    admit_capabilities(defn, caps)
    admit_resources_and_safety(defn, resources)
