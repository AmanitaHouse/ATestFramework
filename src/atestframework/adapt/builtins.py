"""Built-in adapter factories registered into the adapter registry.

Physical contact adapters preserve existing safety restrictions: confined Echo
Shell-route only (no unrestricted EXEC); disposable observation uses the
verified FakeAmiga-style MCP path with an AmigaOS-shaped RAM: fixture.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from atestframework.adapt.registry import register_adapter
from atestframework.adapt.simulated import SimulatedAdapter
from atestframework.target_config import TargetConfigError

_BUILTINS_REGISTERED = False


def _factory_simulated(options: Mapping[str, Any]) -> SimulatedAdapter:
    environment = str(options.get("environment", "cli_without_workbench"))
    return SimulatedAdapter(environment=environment)


def _factory_isolated_observation(options: Mapping[str, Any]) -> Any:
    from atestframework.adapt.amigent.binding import TargetBinding
    from atestframework.adapt.amigent.lifecycle_adapter import (
        IsolatedAmigentObservationAdapter,
    )
    from atestframework.adapt.mcp.simulated import (
        SimulatedMcpExchange,
        SimulatedScenario,
    )

    framework_target_id = str(options.get("framework_target_id", "iso-obs-target"))
    machine_selector = str(options.get("machine_selector", "Box"))
    expected_roster_id = str(options.get("expected_roster_id", "id-box"))
    list_payload = options.get(
        "list_payload",
        "DIR          0 2026-11-02 10:00:00 T",
    )
    if list_payload is not None and not isinstance(list_payload, str):
        raise TargetConfigError("adapter_options.list_payload must be a string")

    binding = TargetBinding(
        framework_target_id=framework_target_id,
        machine_selector=machine_selector,
        expected_roster_id=expected_roster_id,
    )
    scenario = SimulatedScenario(
        require_machine_selector=machine_selector,
        list_payload=list_payload,
    )
    return IsolatedAmigentObservationAdapter(
        exchange=SimulatedMcpExchange(scenario),
        binding=binding,
    )


def _factory_disposable_amigaos_observation(options: Mapping[str, Any]) -> Any:
    """Verified disposable AmigaOS-shaped observation (FakeAmiga MCP fixtures).

    Default RAM: listing mirrors disposable Shell-route evidence
    (Clipboards, ENV, T) so portable path/recursion assertions apply without
    unrestricted EXEC. Live WinUAE MCP may be substituted later via a
    separately registered adapter — this factory does not open network ports.
    """
    opts = dict(options)
    opts.setdefault("framework_target_id", "disposable-amigaos-obs")
    # Keep roster/machine ids aligned with SimulatedScenario baseline identity
    # (id-box / Box); customise only the RAM: listing shape.
    opts.setdefault("machine_selector", "Box")
    opts.setdefault("expected_roster_id", "id-box")
    # Three DIR entries — matches disposable-r92 RAM: rehearsal layout names.
    opts.setdefault(
        "list_payload",
        "DIR          0 2026-11-02 10:00:00 Clipboards\n"
        "DIR          0 2026-11-02 10:00:00 ENV\n"
        "DIR          0 2026-11-02 10:00:00 T",
    )
    return _factory_isolated_observation(opts)


def _require_str(options: Mapping[str, Any], key: str) -> str:
    value = options.get(key)
    if not isinstance(value, str) or not value.strip():
        raise TargetConfigError(
            f"adapter_options.{key} is required for confined_echo_shell"
        )
    return value.strip()


def _factory_confined_echo_shell(options: Mapping[str, Any]) -> Any:
    """Confined Echo Shell-route adapter (physical ApolloOS or disposable).

    Requires host/port/roster/amigent_src and a key *reference* (``key_path`` or
    ``key_env``; inline ``key`` discouraged). ``objective_authorised`` must be
    explicitly true — default is false. Never enables classic EXEC.
    """
    from atestframework.adapt.amigent.physical_echo_shell_adapter import (
        PhysicalEchoShellAdapter,
    )
    from atestframework.secrets import resolve_path_option, resolve_secret_ref

    host = _require_str(options, "host")
    # Disposable loopback uses host as channel identity; physical uses roster id.
    roster = str(options.get("roster", "")).strip() or host
    key = resolve_secret_ref(options)
    amigent_src = resolve_path_option(options, "amigent_src")
    if not amigent_src.is_dir():
        raise TargetConfigError(
            f"adapter_options.amigent_src is not a directory: {amigent_src}"
        )
    port_raw = options.get("port", 6801)
    try:
        port = int(port_raw)
    except (TypeError, ValueError) as exc:
        raise TargetConfigError("adapter_options.port must be an integer") from exc
    environment = str(options.get("environment", "workbench"))
    # Fail closed: physical contact requires an explicit authorisation flag.
    authorised = options.get("objective_authorised", False)
    if isinstance(authorised, str):
        authorised = authorised.strip().lower() in {"1", "true", "yes"}
    else:
        authorised = bool(authorised)
    require_tls = options.get("require_tls", True)
    if isinstance(require_tls, str):
        require_tls = require_tls.strip().lower() in {"1", "true", "yes"}
    else:
        require_tls = bool(require_tls)
    app_binary_path = None
    workload_id = None
    expected_binary_sha256 = None
    max_binary_bytes = None
    if options.get("app_binary_path"):
        app_binary_path = resolve_path_option(options, "app_binary_path")
        if not app_binary_path.is_file():
            raise TargetConfigError(
                f"adapter_options.app_binary_path not a file: {app_binary_path}"
            )
        workload_id = str(options.get("workload_id") or "").strip()
        if not workload_id:
            raise TargetConfigError(
                "adapter_options.workload_id required when app_binary_path is set "
                "(native apps are trusted target code, not sandboxed)"
            )
        expected_binary_sha256 = str(
            options.get("expected_binary_sha256")
            or options.get("app_binary_sha256")
            or ""
        ).strip()
        if not expected_binary_sha256:
            raise TargetConfigError(
                "adapter_options.expected_binary_sha256 required when "
                "app_binary_path is set"
            )
        if "max_binary_bytes" in options and options.get("max_binary_bytes") is not None:
            try:
                max_binary_bytes = int(options["max_binary_bytes"])
            except (TypeError, ValueError) as exc:
                raise TargetConfigError(
                    "adapter_options.max_binary_bytes must be an integer"
                ) from exc
            if max_binary_bytes < 1:
                raise TargetConfigError(
                    "adapter_options.max_binary_bytes must be positive"
                )
    return PhysicalEchoShellAdapter(
        host=host,
        port=port,
        roster=roster,
        key=key,
        amigent_src=amigent_src,
        environment=environment,
        confined_echo_shell_route=True,
        objective_authorised=authorised,
        require_tls=require_tls,
        app_binary_path=app_binary_path,
        workload_id=workload_id,
        expected_binary_sha256=expected_binary_sha256,
        max_binary_bytes=max_binary_bytes,
        expected_machine_id=(
            str(options["machine_id"]).strip()
            if options.get("machine_id")
            else None
        ),
        authorised_objective_id=(
            str(options["authorised_objective_id"]).strip()
            if options.get("authorised_objective_id")
            else None
        ),
    )


def _factory_disposable_lifecycle(options: Mapping[str, Any]) -> Any:
    """Genuine disposable WinUAE lifecycle.application adapter (no physical AE)."""
    from atestframework.adapt.amigent.disposable_endpoint import (
        DISPOSABLE_MACHINE_ID,
        require_disposable_endpoint,
    )
    from atestframework.adapt.amigent.disposable_lifecycle_adapter import (
        DisposableLifecycleAdapter,
    )
    from atestframework.admit.disposable_registry import DisposableTargetRegistration
    from atestframework.secrets import resolve_path_option, resolve_secret_ref

    bound_reg = options.get("_bound_registration")
    if bound_reg is not None and not isinstance(
        bound_reg, DisposableTargetRegistration
    ):
        raise TargetConfigError("invalid internal _bound_registration object")

    host = (
        bound_reg.endpoint_host
        if bound_reg is not None and not options.get("host")
        else _require_str(options, "host")
    )
    roster = str(options.get("roster", "")).strip() or host
    opts_with_key = dict(options)
    if (
        bound_reg is not None
        and bound_reg.key_path
        and not opts_with_key.get("key_path")
        and not opts_with_key.get("key_env")
        and not opts_with_key.get("key")
    ):
        opts_with_key["key_path"] = bound_reg.key_path
    key = resolve_secret_ref(opts_with_key)
    amigent_src = resolve_path_option(options, "amigent_src")
    if not amigent_src.is_dir():
        raise TargetConfigError(
            f"adapter_options.amigent_src is not a directory: {amigent_src}"
        )
    # A wrong source root only fails at the first client import, after launch,
    # which taints the target; refuse it while the configuration is loaded.
    if not (amigent_src / "amigent" / "__init__.py").is_file():
        raise TargetConfigError(
            "adapter_options.amigent_src must be the AmiGent source root "
            f"containing amigent/__init__.py: {amigent_src}"
        )
    port_raw = options.get(
        "port", bound_reg.endpoint_port if bound_reg is not None else 16801
    )
    try:
        port = int(port_raw)
    except (TypeError, ValueError) as exc:
        raise TargetConfigError("adapter_options.port must be an integer") from exc
    machine_id = str(
        options.get("machine_id")
        or options.get("expected_machine_id")
        or (bound_reg.machine_id if bound_reg is not None else DISPOSABLE_MACHINE_ID)
    ).strip()
    try:
        require_disposable_endpoint(
            host=host,
            port=port,
            roster=roster,
            machine_id=machine_id,
            registration=bound_reg,
        )
    except Exception as exc:  # noqa: BLE001
        raise TargetConfigError(str(exc)) from exc
    authorised = options.get("objective_authorised", False)
    if isinstance(authorised, str):
        authorised = authorised.strip().lower() in {"1", "true", "yes"}
    else:
        authorised = bool(authorised)
    require_tls = options.get("require_tls", False)
    if isinstance(require_tls, str):
        require_tls = require_tls.strip().lower() in {"1", "true", "yes"}
    else:
        require_tls = bool(require_tls)
    durable_root = options.get("durable_artefact_root")
    durable_path = Path(str(durable_root)) if durable_root else None
    qualified_admission = None
    qualified_path_raw = options.get("qualified_environment_admission_path")
    if qualified_path_raw:
        import json

        from atestframework.adapt.application_ready_baseline import (
            validate_qualified_environment_admission,
        )
        from atestframework.qualification_profile import PROFILE_ID

        qualified_path = Path(str(qualified_path_raw)).resolve()
        if not qualified_path.is_file():
            raise TargetConfigError(
                "adapter_options.qualified_environment_admission_path is not a file: "
                f"{qualified_path}"
            )
        try:
            qualified_admission = validate_qualified_environment_admission(
                json.loads(qualified_path.read_text(encoding="utf-8")),
                profile_id=PROFILE_ID,
            )
        except Exception as exc:  # noqa: BLE001
            raise TargetConfigError(
                f"qualified environment admission refused: {exc}"
            ) from exc
    auth_obj = (
        str(options["authorised_objective_id"]).strip()
        if options.get("authorised_objective_id")
        else None
    )
    return DisposableLifecycleAdapter(
        host=host,
        port=port,
        roster=roster,
        key=key,
        amigent_src=amigent_src,
        environment=str(
            options.get(
                "environment",
                bound_reg.environment if bound_reg is not None else "workbench",
            )
        ),
        confined_echo_shell_route=True,
        disposable_lifecycle_observation=True,
        application_lifecycle_contract=True,
        objective_authorised=authorised,
        require_tls=require_tls,
        durable_artefact_root=durable_path,
        expected_machine_id=machine_id,
        registration=bound_reg,
        authorised_objective_id=auth_obj,
        qualified_environment_admission=qualified_admission,
    )


def ensure_builtin_adapters(*, force: bool = False) -> None:
    """Idempotently register built-in adapters into the process registry."""
    global _BUILTINS_REGISTERED
    if _BUILTINS_REGISTERED and not force:
        # Re-register if a prior clear emptied the registry.
        from atestframework.adapt.registry import list_adapters

        if list_adapters():
            return
    register_adapter("simulated", _factory_simulated, replace=True)
    register_adapter(
        "isolated_observation", _factory_isolated_observation, replace=True
    )
    register_adapter(
        "disposable_amigaos_observation",
        _factory_disposable_amigaos_observation,
        replace=True,
    )
    register_adapter(
        "confined_echo_shell", _factory_confined_echo_shell, replace=True
    )
    register_adapter(
        "disposable_lifecycle", _factory_disposable_lifecycle, replace=True
    )
    _BUILTINS_REGISTERED = True


# Register on import so ``create_adapter`` works without an explicit call.
ensure_builtin_adapters()
