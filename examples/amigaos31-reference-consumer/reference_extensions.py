"""Consumer-owned extensions for the AmigaOS 3.1 reference workflow.

The simulated operations replay host-inspected facts about C:Avail and SYS:C.
They do not execute anything on an Amiga, and they do not invent command output
that was not read from the reference files.
"""
from __future__ import annotations

import json
from pathlib import Path

from atestframework.adapt import register_adapter
from atestframework.adapt.simulated import SimulatedAdapter, SimulatedFault
from atestframework.extensions import register_operation

_HERE = Path(__file__).resolve().parent
_UTILITIES = json.loads(
    (_HERE / "reference" / "recorded-utilities.json").read_text(encoding="utf-8")
)["utilities"]
_LISTING = json.loads(
    (_HERE / "reference" / "sys-c-listing.json").read_text(encoding="utf-8")
)


def _validate_recorded_utility(op, field: str) -> None:
    name = op.args.get("name")
    if name not in _UTILITIES:
        raise ValueError(
            f"{field}: recorded_utility name must be one of "
            f"{sorted(_UTILITIES)}; got {name!r}"
        )


def _simulate_recorded_utility(adapter, op, *, phase, max_scratch_bytes, cleanup_mode, outputs):
    text = _UTILITIES[str(op.args["name"])]["ver"]
    adapter.last_output = text
    adapter.last_rc = 0
    outputs.append(text)


register_operation(
    "recorded_utility_version",
    capability="consumer.recorded_utility_version",
    mutating=False,
    write_scope="none",
    validate=_validate_recorded_utility,
    simulate=_simulate_recorded_utility,
)


def _reference_adapter(options):
    adapter = SimulatedAdapter(
        environment=str(options.get("environment", "cli_without_workbench"))
    )
    adapter.directory_listing_fixtures[str(_LISTING["path"])] = {
        "empty_directory": bool(_LISTING["empty_directory"]),
        "entry_count": int(_LISTING["file_count"]),
        "unparsed_line_count": 0,
    }
    return adapter


def _comms_fault_adapter(options):
    adapter = _reference_adapter(options)
    adapter.inject(SimulatedFault.COMMS_STAGE_5)
    return adapter


register_adapter("amigaos31_reference_sim", _reference_adapter)
register_adapter("amigaos31_reference_comms_fault", _comms_fault_adapter)
