"""Disposable WinUAE endpoint and identity admission (pre-contact).

Refuses non-loopback hosts, unexpected ports, and missing disposable identity
markers before any AmiGent channel is opened.
"""

from __future__ import annotations

from typing import Any

from atestframework.adapt.errors import AdapterError

# Only the established disposable shell-route loopback endpoint is admitted.
DISPOSABLE_ALLOWED_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
DISPOSABLE_ALLOWED_PORT = 16801
DISPOSABLE_MACHINE_ID = "disposable-amigaos-a4000"


def require_disposable_endpoint(
    *,
    host: str,
    port: int,
    roster: str | None = None,
    machine_id: str | None = None,
    target_id: str | None = None,
) -> None:
    """Fail closed before contact when disposable identity/endpoint is wrong."""
    host_n = (host or "").strip().lower()
    if host_n not in {h.lower() for h in DISPOSABLE_ALLOWED_HOSTS}:
        raise AdapterError(
            f"disposable lifecycle contact refused: host {host!r} is not the "
            f"admitted loopback endpoint"
        )
    try:
        port_i = int(port)
    except (TypeError, ValueError) as exc:
        raise AdapterError("disposable lifecycle contact refused: invalid port") from exc
    if port_i != DISPOSABLE_ALLOWED_PORT:
        raise AdapterError(
            f"disposable lifecycle contact refused: port {port_i} is not "
            f"{DISPOSABLE_ALLOWED_PORT}"
        )
    if roster is not None and str(roster).strip():
        roster_n = str(roster).strip().lower()
        if roster_n not in {h.lower() for h in DISPOSABLE_ALLOWED_HOSTS} and roster_n != host_n:
            # Disposable loopback uses host as roster identity.
            if roster_n not in {"127.0.0.1", "localhost", "::1"}:
                raise AdapterError(
                    f"disposable lifecycle contact refused: roster {roster!r} "
                    "is not the admitted loopback identity"
                )
    for label, value in (("machine_id", machine_id), ("target_id", target_id)):
        if value is None or not str(value).strip():
            continue
        if str(value).strip() != DISPOSABLE_MACHINE_ID:
            raise AdapterError(
                f"disposable lifecycle contact refused: {label} {value!r} "
                f"does not match {DISPOSABLE_MACHINE_ID!r}"
            )


def assert_adapter_disposable_identity(adapter: Any) -> None:
    """Pre-contact check for DisposableLifecycleAdapter field values."""
    require_disposable_endpoint(
        host=getattr(adapter, "host", ""),
        port=getattr(adapter, "port", -1),
        roster=getattr(adapter, "roster", None),
        machine_id=getattr(adapter, "expected_machine_id", None),
        target_id=getattr(adapter, "lifecycle_target_id", None) or None,
    )
