"""Create replaceable target adapters from a target configuration name."""
from __future__ import annotations

from typing import Any

from atestframework.adapt.protocol import TargetAdapter
from atestframework.adapt.simulated import SimulatedAdapter
from atestframework.target_config import ALLOWED_ADAPTERS, TargetConfigError


def list_adapters() -> tuple[str, ...]:
    return tuple(sorted(ALLOWED_ADAPTERS))


def create_adapter(
    name: str,
    *,
    options: dict[str, Any] | None = None,
) -> TargetAdapter:
    key = name.strip().lower()
    opts = dict(options or {})
    if key == "simulated":
        return SimulatedAdapter()
    if key == "isolated_observation":
        return _create_isolated_observation_adapter(opts)
    raise TargetConfigError(
        f"unknown adapter {name!r}; allowed={sorted(ALLOWED_ADAPTERS)}"
    )


def _create_isolated_observation_adapter(options: dict[str, Any]) -> TargetAdapter:
    """Offline FakeAmiga-style observation adapter (verified isolated path).

    Uses SimulatedMcpExchange fixtures so portable observe_directory_listing
    definitions (exact path=RAM:) can run without physical ApolloOS contact.
    """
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
    # Default listing text yields one DIR entry (matches portable RAM: example).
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
