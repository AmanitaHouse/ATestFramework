"""Bind real-target loopback runs to the authoritative disposition (ADR-0014).

Every real-target adapter pointed at a loopback endpoint is admitted only
through :func:`bind_registered_loopback_run`, which the lifecycle runner calls
before disposition or contact. The binding ties the run to:

- the registered machine owning the endpoint in the host's authoritative registry;
- the runner's disposition store, which must be that machine's authoritative store;
- the registered objective's capabilities, operations and commands.

Adapters then require the genuine binding on every contact
(:func:`require_bound_loopback_contact`); endpoint verification alone is
insufficient.
"""

from __future__ import annotations

import os
import weakref
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from atestframework.admit.disposable_registry import (
    ACTIVE_OBJECTIVE_ENV,
    LEGACY_DISPOSABLE_MACHINE_ID,
    LEGACY_DISPOSABLE_PORT,
    DisposableTargetRegistration,
    DisposableTargetRegistry,
    LiveSessionAdmissionReceipt,
    ObjectiveAuthorisationGrant,
    TargetAdmissionError,
    canonicalise_host_path,
    inspect_registered_disposition,
    is_loopback_host,
    normalise_loopback_host,
    verify_live_session_target_admission,
)
from atestframework.amiga_dos_oracle import ORACLE_COMMAND_ABSOLUTE
from atestframework.validate.validate import required_capabilities_for

DEFAULT_LIFECYCLE_COMMAND = ORACLE_COMMAND_ABSOLUTE


@dataclass(frozen=True, eq=False)
class RegisteredLoopbackBinding:
    machine_id: str
    adapter_name: str
    objective_id: str
    registry_root: str
    authoritative_disposition_dir: str
    endpoint_host: str
    endpoint_port: int


_GENUINE_BINDINGS: "weakref.WeakSet[RegisteredLoopbackBinding]" = weakref.WeakSet()


def is_genuine_binding(binding: Any) -> bool:
    return isinstance(binding, RegisteredLoopbackBinding) and binding in _GENUINE_BINDINGS


def enforce_objective_grant_scope(
    registration: DisposableTargetRegistration,
    grant: ObjectiveAuthorisationGrant,
    defn: Any,
    *,
    adapter_name: str,
) -> None:
    """Refuse a definition exceeding the registered objective's authority."""
    if adapter_name not in set(registration.permitted_adapters):
        raise TargetAdmissionError(
            f"adapter {adapter_name!r} is not permitted for target "
            f"{registration.machine_id!r} (permitted: {list(registration.permitted_adapters)})"
        )
    if defn is None:
        raise TargetAdmissionError(
            f"objective scope for {registration.machine_id!r} cannot be verified "
            "without the test definition"
        )
    oid = grant.objective_id
    needed = set(required_capabilities_for(defn))
    excess = sorted(needed - set(grant.permitted_capabilities))
    if excess:
        raise TargetAdmissionError(
            f"capabilities {excess} are not permitted under objective {oid!r} "
            f"for {registration.machine_id!r}"
        )

    def _check_ops(ops: Any, permitted: tuple[str, ...], phase: str) -> None:
        allowed = {p.lower() for p in permitted}
        for op in ops or ():
            name = str(op.op).lower()
            if name not in allowed:
                raise TargetAdmissionError(
                    f"{phase} operation {op.op!r} is not permitted under objective "
                    f"{oid!r} (permitted: {list(permitted)})"
                )

    _check_ops(getattr(defn, "prepare", ()), grant.permitted_prepare_ops, "prepare")
    _check_ops(getattr(defn, "execute", ()), grant.permitted_execute_ops, "execute")
    _check_ops(getattr(defn, "cleanup", ()), grant.permitted_cleanup_ops, "cleanup")
    commands = set(grant.allowed_commands)
    for op in getattr(defn, "execute", ()) or ():
        cmd = op.args.get("command")
        if cmd is None and str(op.op).lower() == "observe_application_lifecycle":
            cmd = DEFAULT_LIFECYCLE_COMMAND
        if cmd is not None and str(cmd) not in commands:
            raise TargetAdmissionError(
                f"command {cmd!r} is not permitted under objective {oid!r} "
                f"(allowed: {sorted(commands)})"
            )


def _resolve_machine(
    registry: DisposableTargetRegistry, *, host: str, port: int, machine_id: str | None
) -> DisposableTargetRegistration:
    mid = (machine_id or "").strip()
    if not mid:
        matches = [
            r.machine_id
            for r in registry.list_registrations()
            if int(r.endpoint_port) == int(port)
        ]
        if len(matches) == 1:
            mid = matches[0]
        elif int(port) == LEGACY_DISPOSABLE_PORT:
            mid = LEGACY_DISPOSABLE_MACHINE_ID
        else:
            raise TargetAdmissionError(
                f"loopback endpoint {host}:{port} is not owned by any registered "
                "disposable target in the authoritative registry"
            )
    reg = registry.load(mid)
    if normalise_loopback_host(host) != normalise_loopback_host(reg.endpoint_host) or int(
        port
    ) != int(reg.endpoint_port):
        raise TargetAdmissionError(
            f"endpoint {host}:{port} does not match registered "
            f"{reg.endpoint_host}:{reg.endpoint_port} for {reg.machine_id!r}"
        )
    return reg


def bind_registered_loopback_run(
    *,
    adapter_name: str,
    host: str,
    port: int,
    store: Any,
    ownership_id: str,
    defn: Any,
    machine_id: str | None = None,
    objective_id: str | None = None,
) -> RegisteredLoopbackBinding:
    """Bind one run on a loopback real-target adapter to authoritative state.

    Refuses unless the runner's store is the registered machine's authoritative
    disposition store, that state is intact and admissible, and the definition
    stays within the registered objective's capabilities and operations.
    """
    if not is_loopback_host(host or ""):
        raise TargetAdmissionError(f"host {host!r} is not a loopback endpoint")
    registry = DisposableTargetRegistry()
    reg = _resolve_machine(registry, host=host, port=int(port), machine_id=machine_id)
    if str(ownership_id) != reg.machine_id:
        raise TargetAdmissionError(
            f"disposition ownership mismatch: runner ownership_id {ownership_id!r} "
            f"must equal registered machine_id {reg.machine_id!r}"
        )
    store_root = getattr(store, "root", None)
    if store_root is None:
        raise TargetAdmissionError("runner disposition store has no root to bind")
    auth = canonicalise_host_path(reg.authoritative_disposition_dir, must_exist=True)
    got = canonicalise_host_path(os.path.abspath(str(store_root)), must_exist=True)
    if got.norm_key != auth.norm_key:
        raise TargetAdmissionError(
            f"disposition bypass refused for {reg.machine_id!r}: runner store "
            f"{str(store_root)!r} is not the authoritative disposition "
            f"{auth.canonical_path!r}"
        )
    ok, reason, _disp = inspect_registered_disposition(reg, registry_root=registry.root)
    if not ok:
        raise TargetAdmissionError(
            f"target {reg.machine_id!r} refused before contact: {reason}"
        )
    oid = (objective_id or os.environ.get(ACTIVE_OBJECTIVE_ENV) or "").strip()
    grant = reg.find_objective_grant(oid)
    enforce_objective_grant_scope(reg, grant, defn, adapter_name=adapter_name)
    binding = RegisteredLoopbackBinding(
        machine_id=reg.machine_id,
        adapter_name=adapter_name,
        objective_id=grant.objective_id,
        registry_root=str(registry.root),
        authoritative_disposition_dir=auth.canonical_path,
        endpoint_host=reg.endpoint_host,
        endpoint_port=int(reg.endpoint_port),
    )
    _GENUINE_BINDINGS.add(binding)
    return binding


def require_bound_loopback_contact(
    *,
    host: str,
    port: int,
    adapter_name: str,
    binding: Any,
    allow_active_self_lock: bool = True,
) -> LiveSessionAdmissionReceipt | None:
    """Per-contact gate: loopback contact needs a genuine binding plus live admission."""
    if not is_loopback_host(host or ""):
        return None
    if not is_genuine_binding(binding):
        raise TargetAdmissionError(
            f"loopback contact on {host}:{port} via {adapter_name!r} refused: the "
            "run is not bound to a registered target's authoritative disposition "
            "(real-target adapters on loopback run only through LifecycleRunner)"
        )
    if binding.adapter_name != adapter_name or int(port) != binding.endpoint_port:
        raise TargetAdmissionError(
            f"loopback contact via {adapter_name!r} on port {port} does not match "
            f"the run binding ({binding.adapter_name!r}, port {binding.endpoint_port})"
        )
    registry = DisposableTargetRegistry()
    if os.path.normcase(str(registry.root)) != os.path.normcase(binding.registry_root):
        raise TargetAdmissionError("authoritative registry changed since the run was bound")
    return verify_live_session_target_admission(
        registry,
        machine_id=binding.machine_id,
        objective_id=binding.objective_id,
        requested_state_dir=Path(binding.authoritative_disposition_dir),
        requested_host=host,
        requested_port=int(port),
        adapter_name=adapter_name,
        allow_active_self_lock=allow_active_self_lock,
    )
