"""Bind real-target loopback runs to the authoritative disposition (ADR-0014).

Every real-target adapter pointed at a loopback endpoint is admitted only
through :func:`bind_registered_loopback_run`, which the lifecycle runner calls
before disposition or contact. The binding ties the run to:

- the registered machine owning the endpoint in the host's authoritative registry;
- the runner's disposition store, which must be that machine's authoritative store;
- the registered objective's capabilities, operations and commands.

- the live ``ManagedSession`` (session id, emulator PID and creation token)
  admitted when the run was bound.

The runner attaches the binding to the run identifier once it holds the
execution exclusion, and revokes it when the run ends on every path
(completion, refusal, interruption and exception). Adapters then require the
genuine, active binding on every contact
(:func:`require_bound_loopback_contact`): the contact must occur inside the
bound run, which must still hold the authoritative exclusion, under the same
managed session. Endpoint verification alone is insufficient.
"""

from __future__ import annotations

import json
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
from atestframework.amiga_dos_oracle import (
    ADMITTED_ECHO_APPLICATION_TEST_ID,
    COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE,
    DISPOSABLE_ECHO_ROUTE_COMMAND,
    ORACLE_COMMAND_ABSOLUTE,
)
from atestframework.qualification_plans import (
    ADR0015_QUALIFICATION_PLAN,
    plan_commands,
)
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
    session_id: str = ""
    session_pid: int = 0
    session_creation_token: str = ""


_GENUINE_BINDINGS: "weakref.WeakSet[RegisteredLoopbackBinding]" = weakref.WeakSet()
_BOUND_RUN_IDS: "weakref.WeakKeyDictionary[RegisteredLoopbackBinding, str]" = (
    weakref.WeakKeyDictionary()
)


def is_genuine_binding(binding: Any) -> bool:
    """True only for a framework-issued binding that has not been revoked."""
    return isinstance(binding, RegisteredLoopbackBinding) and binding in _GENUINE_BINDINGS


def bound_run_id(binding: Any) -> str | None:
    if not is_genuine_binding(binding):
        return None
    return _BOUND_RUN_IDS.get(binding)


def attach_binding_to_run(binding: Any, run_id: str) -> None:
    """Tie an active binding to the run now holding the execution exclusion."""
    if not is_genuine_binding(binding):
        raise TargetAdmissionError("cannot attach a revoked or forged binding to a run")
    existing = _BOUND_RUN_IDS.get(binding)
    if existing is not None and existing != run_id:
        raise TargetAdmissionError(
            f"binding is already attached to run {existing!r}; refusing re-attachment "
            f"to {run_id!r}"
        )
    _BOUND_RUN_IDS[binding] = str(run_id)


def revoke_binding(binding: Any) -> None:
    """Withdraw a binding's admission; later contact through it is refused."""
    if isinstance(binding, RegisteredLoopbackBinding):
        _GENUINE_BINDINGS.discard(binding)
        _BOUND_RUN_IDS.pop(binding, None)


def _require_active_run(binding: RegisteredLoopbackBinding, run_id: str) -> None:
    """The bound run must still hold this machine's authoritative exclusion."""
    in_progress = Path(binding.authoritative_disposition_dir) / "in_progress"
    meta_path = in_progress / f"{binding.machine_id}.json"
    lock_path = in_progress / f"{binding.machine_id}.lock"
    try:
        marker = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        marker = None
    if (
        not lock_path.exists()
        or not isinstance(marker, dict)
        or marker.get("run_id") != run_id
        or marker.get("status") != "in_progress"
        or int(marker.get("pid") or 0) != os.getpid()
    ):
        raise TargetAdmissionError(
            f"loopback contact for {binding.machine_id!r} refused: bound run "
            f"{run_id!r} is not the active run holding the authoritative exclusion"
        )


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
    application_commands = set(grant.allowed_commands)
    qualification_commands = set(grant.qualification_commands)
    live_echo = oid == COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE
    for op in getattr(defn, "execute", ()) or ():
        op_name = str(op.op).lower()
        cmd = op.args.get("command")
        if cmd is None and op_name == "observe_application_lifecycle":
            cmd = DEFAULT_LIFECYCLE_COMMAND
        if op_name == "observe_application_lifecycle":
            if live_echo:
                if getattr(defn, "id", None) != ADMITTED_ECHO_APPLICATION_TEST_ID:
                    raise TargetAdmissionError(
                        "application definition is not the admitted resident Echo "
                        f"workload under objective {oid!r}"
                    )
                if str(cmd) != DISPOSABLE_ECHO_ROUTE_COMMAND:
                    raise TargetAdmissionError(
                        f"command {cmd!r} is not the admitted resident Echo "
                        f"application under objective {oid!r}"
                    )
                if str(cmd) in qualification_commands:
                    raise TargetAdmissionError(
                        f"qualification command {cmd!r} is not an application "
                        f"workload under objective {oid!r}"
                    )
            elif cmd is not None and str(cmd) not in application_commands:
                raise TargetAdmissionError(
                    f"command {cmd!r} is not permitted under objective {oid!r} "
                    f"(allowed: {sorted(application_commands)})"
                )
        elif cmd is not None and str(cmd) not in application_commands:
            raise TargetAdmissionError(
                f"command {cmd!r} is not permitted under objective {oid!r} "
                f"(allowed: {sorted(application_commands)})"
            )
        if op_name == "qualify_execution_environment":
            plan = op.args.get("plan")
            if live_echo and plan != ADR0015_QUALIFICATION_PLAN:
                raise TargetAdmissionError(
                    f"qualification plan {plan!r} is not the admitted ADR-0015 plan "
                    f"{ADR0015_QUALIFICATION_PLAN!r} under objective {oid!r}"
                )
            if live_echo and qualification_commands != set(
                plan_commands(ADR0015_QUALIFICATION_PLAN)
            ):
                raise TargetAdmissionError(
                    "qualification commands are not bound to the admitted "
                    f"ADR-0015 plan under objective {oid!r}"
                )
            universe = (
                qualification_commands if qualification_commands else application_commands
            )
            try:
                missing = sorted(set(plan_commands(plan)) - universe)
            except (TypeError, ValueError) as exc:
                raise TargetAdmissionError(str(exc)) from exc
            if missing:
                raise TargetAdmissionError(
                    f"qualification plan {plan!r} needs commands {missing} "
                    f"not permitted under objective {oid!r}"
                )
        if op_name == "diagnose_shell_return_code":
            from atestframework.adapt.amigent.shell_rc_diagnostic import (
                ADMITTED_COMMANDS,
                INTERACTIVE_COMMANDS,
                INTERACTIVE_OBJECTIVE_ID,
                INTERACTIVE_SEQUENCE_ID,
                OBJECTIVE_ID,
                SEQUENCE_ID,
            )

            sequence = op.args.get("sequence")
            if oid == OBJECTIVE_ID and sequence == SEQUENCE_ID:
                expected_commands = ADMITTED_COMMANDS
            elif oid == INTERACTIVE_OBJECTIVE_ID and sequence == INTERACTIVE_SEQUENCE_ID:
                expected_commands = INTERACTIVE_COMMANDS
            else:
                raise TargetAdmissionError(
                    "diagnose_shell_return_code is not permitted under objective "
                    f"{oid!r}"
                )
            if tuple(grant.allowed_commands) != expected_commands:
                raise TargetAdmissionError(
                    "diagnose_shell_return_code commands are not the admitted "
                    f"lines under objective {oid!r}"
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
    receipt = verify_live_session_target_admission(
        registry,
        machine_id=reg.machine_id,
        objective_id=grant.objective_id,
        requested_state_dir=Path(auth.canonical_path),
        requested_host=host,
        requested_port=int(port),
        adapter_name=adapter_name,
        allow_active_self_lock=True,
    )
    binding = RegisteredLoopbackBinding(
        machine_id=reg.machine_id,
        adapter_name=adapter_name,
        objective_id=grant.objective_id,
        registry_root=str(registry.root),
        authoritative_disposition_dir=auth.canonical_path,
        endpoint_host=reg.endpoint_host,
        endpoint_port=int(reg.endpoint_port),
        session_id=receipt.session_id,
        session_pid=int(receipt.session_pid),
        session_creation_token=receipt.session_creation_token,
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
    pre_run_admission: bool = False,
) -> LiveSessionAdmissionReceipt | None:
    """Per-contact gate: loopback contact needs an active binding plus live admission.

    ``pre_run_admission`` is for scope validation the runner performs between
    binding and taking the execution exclusion; it never permits target contact.
    Every other call requires the binding to be attached to the run that still
    holds the authoritative exclusion, under the managed session it was bound to.
    """
    if not is_loopback_host(host or ""):
        return None
    if not is_genuine_binding(binding):
        raise TargetAdmissionError(
            f"loopback contact on {host}:{port} via {adapter_name!r} refused: the "
            "run is not bound to a registered target's authoritative disposition, "
            "or its binding was revoked when the run ended (real-target adapters "
            "on loopback run only inside an active LifecycleRunner run)"
        )
    if binding.adapter_name != adapter_name or int(port) != binding.endpoint_port:
        raise TargetAdmissionError(
            f"loopback contact via {adapter_name!r} on port {port} does not match "
            f"the run binding ({binding.adapter_name!r}, port {binding.endpoint_port})"
        )
    registry = DisposableTargetRegistry()
    if os.path.normcase(str(registry.root)) != os.path.normcase(binding.registry_root):
        raise TargetAdmissionError("authoritative registry changed since the run was bound")
    run_id = _BOUND_RUN_IDS.get(binding)
    if run_id is None:
        if not pre_run_admission:
            raise TargetAdmissionError(
                f"loopback contact for {binding.machine_id!r} refused: the binding "
                "is not attached to an active run"
            )
    else:
        _require_active_run(binding, run_id)
    receipt = verify_live_session_target_admission(
        registry,
        machine_id=binding.machine_id,
        objective_id=binding.objective_id,
        requested_state_dir=Path(binding.authoritative_disposition_dir),
        requested_host=host,
        requested_port=int(port),
        adapter_name=adapter_name,
        allow_active_self_lock=allow_active_self_lock,
    )
    if (
        receipt.session_id != binding.session_id
        or int(receipt.session_pid) != int(binding.session_pid)
        or receipt.session_creation_token != binding.session_creation_token
    ):
        raise TargetAdmissionError(
            f"loopback contact for {binding.machine_id!r} refused: managed session "
            f"{receipt.session_id!r} (pid {receipt.session_pid}) is not the session "
            f"{binding.session_id!r} (pid {binding.session_pid}) the run was bound to"
        )
    return receipt
