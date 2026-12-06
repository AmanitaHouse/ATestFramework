from __future__ import annotations

from atestframework.adapt.protocol import CapabilitySet, ResourceSnapshot
from atestframework.disposition.store import DispositionStore
from atestframework.model.types import BLOCKED_PHYSICAL_OPS, Operation, TestDefinition
from atestframework.extensions.registry import is_mutating_op
from atestframework.validate.validate import required_capabilities_for


class AdmissionError(Exception):
    def __init__(self, message: str, *, test_specific: bool = True) -> None:
        super().__init__(message)
        self.test_specific = test_specific


def check_disposition(store: DispositionStore, target_id: str) -> None:
    """Stage-1 prerequisite: durable disposition before any adapter contact."""
    ok, reason = store.is_admissible(target_id)
    if not ok:
        raise AdmissionError(reason, test_specific=False)


def _verified_formal_observation_ownership(
    defn: TestDefinition,
    adapter: object | None,
    execution_lease: object | None,
) -> bool:
    """Genuine sealed lease + adapter-verified non-fictional physical ownership."""
    from atestframework.lifecycle.lease import is_genuine_execution_lease

    if adapter is None or not is_genuine_execution_lease(execution_lease):
        return False
    if getattr(execution_lease, "fictional", True) is not False:
        return False
    allowed = getattr(adapter, "physical_contact_allowed", None)
    verify = getattr(adapter, "verify_execution_lease", None)
    if not callable(allowed) or not callable(verify):
        return False
    try:
        verify(execution_lease, defn)
    except Exception:  # noqa: BLE001 — any verification failure refuses
        return False
    return allowed() is True


def _verified_echo_shell_route_ownership(
    defn: TestDefinition,
    adapter: object | None,
) -> bool:
    """Confined Echo Shell-route behavioural ownership (not general EXEC).

    Admits a non-fictional adapter only when it is explicitly the confined
    Echo Shell-route adapter and the definition is the locked absolute
    ``C:Echo ATEST_ORACLE_OK`` behavioural op. Classic EXEC remains blocked.
    """
    from atestframework.amiga_dos_oracle import ORACLE_COMMAND_ABSOLUTE

    if adapter is None:
        return False
    if getattr(adapter, "confined_echo_shell_route", False) is not True:
        return False
    allowed = getattr(adapter, "physical_contact_allowed", None)
    if not callable(allowed) or allowed() is not True:
        return False
    if len(defn.execute) != 1:
        return False
    op = defn.execute[0]
    name = op.op.lower()
    if name == "observe_amiga_dos_command":
        return op.args.get("command") == ORACLE_COMMAND_ABSOLUTE
    if name == "observe_amiga_dos_regression":
        return op.args.get("suite") == "amiga_dos_small"
    if name == "observe_apolloos_native_coverage":
        return op.args.get("suite") == "apolloos_native_coverage"
    if name == "observe_confined_shell_app":
        # Same Shell-route ownership class; adapter must expose app binary path.
        return getattr(adapter, "app_binary_path", None) is not None
    return False


def _verified_application_lifecycle_ownership(
    defn: TestDefinition,
    adapter: object | None,
    execution_lease: object | None,
) -> bool:
    """Generic application-lifecycle ownership (not app-specific admission).

    Admits objective-scoped consumer-defined operations and assertions when the
    definition requires ``lifecycle.application`` and the adapter opts into the
    generic lifecycle contract. Does not lock tokens, ports, or product names.
    Classic EXEC remains blocked separately.
    """
    from atestframework.lifecycle.application_lifecycle import lifecycle_required

    if adapter is None or not lifecycle_required(defn):
        return False
    if getattr(adapter, "application_lifecycle_contract", False) is not True:
        return False
    allowed = getattr(adapter, "physical_contact_allowed", None)
    if not callable(allowed) or allowed() is not True:
        return False
    if _verified_formal_observation_ownership(defn, adapter, execution_lease):
        return True
    if getattr(adapter, "objective_authorised", False) is not True:
        return False
    verify = getattr(adapter, "verify_application_lifecycle_admission", None)
    if callable(verify):
        try:
            verify(defn, execution_lease)
        except Exception:  # noqa: BLE001 — any verification failure refuses
            return False
    return True


def admit_capabilities(
    defn: TestDefinition,
    caps: CapabilitySet,
    *,
    adapter: object | None = None,
    execution_lease: object | None = None,
) -> None:
    """Stage-1 prerequisite: environment and full derived capabilities.

    A non-fictional capability set is refused unless the runner presents a
    genuine formal-observation execution lease that the adapter verifies
    against sealed physical ownership, a confined Echo Shell-route behavioural
    adapter, **or** generic application-lifecycle contract ownership under
    ``lifecycle.application`` (ADR-0012 objective path; still not general EXEC).
    """
    if not caps.fictional and not (
        _verified_formal_observation_ownership(defn, adapter, execution_lease)
        or _verified_echo_shell_route_ownership(defn, adapter)
        or _verified_application_lifecycle_ownership(defn, adapter, execution_lease)
    ):
        raise AdmissionError(
            "non-fictional adapter refused without verified formal-observation, "
            "confined Echo Shell-route, or application-lifecycle ownership",
            test_specific=False,
        )
    if caps.environment != defn.environment:
        raise AdmissionError(
            f"environment mismatch: need {defn.environment!r}, "
            f"adapter reports {caps.environment!r}",
            test_specific=True,
        )
    needed = required_capabilities_for(defn)
    missing = sorted(c for c in needed if c not in caps.capabilities)
    if missing:
        raise AdmissionError(
            f"missing capabilities: {', '.join(missing)}",
            test_specific=True,
        )


def admit_resources_and_safety(
    defn: TestDefinition,
    resources: ResourceSnapshot,
    *,
    fictional_capabilities: bool = True,
) -> None:
    """Stage-2 resource and write-scope admission (after resource query)."""
    if not fictional_capabilities and not getattr(resources, "verified", False):
        raise AdmissionError(
            "non-fictional adapter refused unverified/fictional resource snapshot",
            test_specific=False,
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


def _assess_op(op: Operation, write_scope: str) -> None:
    name = op.op.lower()
    if name in BLOCKED_PHYSICAL_OPS:
        raise AdmissionError(
            f"operation {op.op!r} refused: general physical EXEC blocked "
            "(AmiGent Area C incomplete)",
            test_specific=True,
        )
    if is_mutating_op(name) and write_scope != "ram_volatile":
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
    check_disposition(store, target_id)
    admit_capabilities(defn, caps)
    admit_resources_and_safety(
        defn,
        resources,
        fictional_capabilities=caps.fictional,
    )
