from __future__ import annotations

from atestframework.adapt.protocol import CapabilitySet, ResourceSnapshot
from atestframework.disposition.store import DispositionStore
from atestframework.model.types import BLOCKED_PHYSICAL_OPS, Operation, TestDefinition


class AdmissionError(Exception):
    def __init__(self, message: str, *, test_specific: bool = True) -> None:
        super().__init__(message)
        self.test_specific = test_specific


def _assess_op(op: Operation, write_scope: str) -> None:
    name = op.op.lower()
    if name in BLOCKED_PHYSICAL_OPS:
        raise AdmissionError(
            f"operation {op.op!r} refused: general physical EXEC blocked "
            "(AmiGent Area C incomplete)",
            test_specific=True,
        )
    if name in {"mkdir", "write", "rmdir", "consume_memory"} and write_scope != "ram_volatile":
        raise AdmissionError(
            f"operation {op.op!r} refused: write_scope {write_scope!r} not admitted",
            test_specific=True,
        )


def admit_test(
    defn: TestDefinition,
    *,
    caps: CapabilitySet,
    resources: ResourceSnapshot,
    store: DispositionStore,
    target_id: str,
) -> None:
    ok, reason = store.is_admissible(target_id)
    if not ok:
        raise AdmissionError(reason, test_specific=False)

    if not caps.fictional:
        # Physical adapters are out of scope for this increment.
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

    usable = resources.free_bytes - resources.reserve_bytes
    if usable < defn.resources.min_free_bytes:
        raise AdmissionError(
            f"insufficient free memory after reserve: have {usable}, "
            f"need {defn.resources.min_free_bytes}",
            test_specific=True,
        )

    for op in (*defn.prepare, *defn.execute, *defn.cleanup):
        _assess_op(op, defn.safety.write_scope)
