"""Consumer-owned extensions, loaded through a target configuration's
``extensions`` list or ``atest --extension consumer_extensions``.

Extensions are trusted code that runs in the host process; they are not
sandboxed. Built-in operations, assertions and adapters cannot be overridden.
"""
from __future__ import annotations

from atestframework.adapt import register_adapter
from atestframework.adapt.simulated import SimulatedAdapter, SimulatedFault
from atestframework.extensions import register_assertion, register_operation


def _validate_tag(op, field: str) -> None:
    tag = op.args.get("tag")
    if not isinstance(tag, str) or not tag.strip():
        raise ValueError(f"{field}: tag_echo requires a non-empty tag")


def _simulate_tag_echo(adapter, op, *, phase, max_scratch_bytes, cleanup_mode, outputs):
    text = "TAG:" + str(op.args["tag"])
    adapter.last_output = text
    adapter.last_rc = 0
    outputs.append(text)


register_operation(
    "tag_echo",
    capability="consumer.tag_echo",
    mutating=False,
    write_scope="none",
    validate=_validate_tag,
    simulate=_simulate_tag_echo,
)


def _output_startswith(spec, output, view, observation):
    prefix = str(spec.args.get("value", ""))
    if not output.startswith(prefix):
        return False, f"output_startswith: output does not start with {prefix!r}"
    return True, "ok"


register_assertion("output_startswith", evaluate=_output_startswith)


def _comms_fault_adapter(options):
    # Simulated target whose connection drops during execution, to show how
    # an infrastructure failure is reported and how the target is then held.
    adapter = SimulatedAdapter(
        environment=str(options.get("environment", "cli_without_workbench"))
    )
    adapter.inject(SimulatedFault.COMMS_STAGE_5)
    return adapter


register_adapter("consumer_comms_fault", _comms_fault_adapter)
