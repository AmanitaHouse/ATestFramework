"""Disposable WinUAE endpoint, registration, and live-session admission (pre-contact).

Refuses non-loopback hosts, unregistered machine identities, mismatched ports,
disposition holds, and unmanaged/mismatched emulator sessions before any
AmiGent channel is opened.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from atestframework.adapt.errors import AdapterError
from atestframework.admit.disposable_registry import (
    LEGACY_DISPOSABLE_MACHINE_ID,
    LEGACY_DISPOSABLE_PORT,
    DisposableTargetRegistration,
    DisposableTargetRegistry,
    LiveSessionAdmissionReceipt,
    TargetAdmissionError,
    is_loopback_host,
    normalise_loopback_host,
    verify_live_session_target_admission,
)

# Historical protected defaults preserved (ADR-0014).
DISPOSABLE_ALLOWED_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
DISPOSABLE_ALLOWED_PORT = LEGACY_DISPOSABLE_PORT
DISPOSABLE_MACHINE_ID = LEGACY_DISPOSABLE_MACHINE_ID


def require_disposable_endpoint(
    *,
    host: str,
    port: int,
    roster: str | None = None,
    machine_id: str | None = None,
    target_id: str | None = None,
    registration: DisposableTargetRegistration | None = None,
) -> None:
    """Fail closed before contact when disposable identity/endpoint is wrong."""
    if not is_loopback_host(host or ""):
        raise AdapterError(
            f"disposable lifecycle contact refused: host {host!r} is not the "
            f"admitted loopback endpoint"
        )
    host_n = (host or "").strip().lower()
    try:
        port_i = int(port)
    except (TypeError, ValueError) as exc:
        raise AdapterError("disposable lifecycle contact refused: invalid port") from exc

    if roster is not None and str(roster).strip():
        roster_n = str(roster).strip().lower()
        if not is_loopback_host(roster_n) and roster_n != host_n:
            raise AdapterError(
                f"disposable lifecycle contact refused: roster {roster!r} "
                "is not the admitted loopback identity"
            )

    if registration is not None:
        exp_host = normalise_loopback_host(registration.endpoint_host)
        got_host = normalise_loopback_host(host)
        if got_host != exp_host:
            raise AdapterError(
                f"disposable lifecycle contact refused: host {host!r} does not "
                f"match registered {registration.endpoint_host!r}"
            )
        if port_i != int(registration.endpoint_port):
            raise AdapterError(
                f"disposable lifecycle contact refused: port {port_i} is not "
                f"{registration.endpoint_port}"
            )
        if machine_id is not None and str(machine_id).strip():
            if str(machine_id).strip() != registration.machine_id:
                raise AdapterError(
                    f"disposable lifecycle contact refused: machine_id {machine_id!r} "
                    f"does not match {registration.machine_id!r}"
                )
        return

    # Without an explicit registration record, only the legacy sentinel defaults
    # satisfy structural construction; unregistered identities and non-matching
    # ports fail closed immediately.
    for label, value in (("machine_id", machine_id), ("target_id", target_id)):
        if value is None or not str(value).strip():
            continue
        if str(value).strip() != DISPOSABLE_MACHINE_ID:
            raise AdapterError(
                f"disposable lifecycle contact refused: {label} {value!r} "
                f"does not match {DISPOSABLE_MACHINE_ID!r}"
            )
    if port_i != DISPOSABLE_ALLOWED_PORT:
        raise AdapterError(
            f"disposable lifecycle contact refused: port {port_i} is not "
            f"{DISPOSABLE_ALLOWED_PORT}"
        )


def assert_adapter_disposable_identity(adapter: Any) -> None:
    """Pre-contact check for DisposableLifecycleAdapter field values."""
    reg = getattr(adapter, "registration", None)
    require_disposable_endpoint(
        host=getattr(adapter, "host", ""),
        port=getattr(adapter, "port", -1),
        roster=getattr(adapter, "roster", None),
        machine_id=getattr(adapter, "expected_machine_id", None),
        target_id=(
            None
            if reg is not None
            else (getattr(adapter, "lifecycle_target_id", None) or None)
        ),
        registration=reg,
    )


def require_registered_disposable_for_loopback(
    *,
    host: str,
    port: int,
    adapter_name: str,
    machine_id: str | None = None,
    registry_dir: Path | str | None = None,
    objective_id: str | None = None,
    requested_state_dir: Path | str | None = None,
    allow_active_self_lock: bool = True,
) -> LiveSessionAdmissionReceipt | None:
    """Enforce registered disposable target & ManagedSession admission on loopback contact.

    Prevents alternative real-target adapters (such as ``confined_echo_shell``,
    ``PhysicalDosRegressionAdapter``, or ``PhysicalNativeCoverageAdapter``) from
    bypassing target registration, authoritative disposition holds, or managed
    session ownership when pointed at a loopback address.
    """
    if not is_loopback_host(host or ""):
        return None

    registry = DisposableTargetRegistry(
        Path(registry_dir) if registry_dir is not None else None
    )
    resolved_machine = (machine_id or "").strip()
    if not resolved_machine:
        # Attempt unambiguous port lookup in registry; otherwise fall back to legacy id.
        matches = [
            r.machine_id
            for r in registry.list_registrations()
            if int(r.endpoint_port) == int(port)
        ]
        if len(matches) == 1:
            resolved_machine = matches[0]
        elif int(port) == DISPOSABLE_ALLOWED_PORT:
            resolved_machine = DISPOSABLE_MACHINE_ID
        else:
            raise AdapterError(
                f"loopback contact on {host}:{port} via {adapter_name!r} refused: "
                "no registered disposable target owns this endpoint"
            )

    try:
        return verify_live_session_target_admission(
            registry,
            machine_id=resolved_machine,
            objective_id=objective_id,
            requested_state_dir=requested_state_dir,
            requested_host=host,
            requested_port=int(port),
            adapter_name=adapter_name,
            allow_active_self_lock=allow_active_self_lock,
        )
    except TargetAdmissionError as exc:
        raise AdapterError(str(exc)) from exc
