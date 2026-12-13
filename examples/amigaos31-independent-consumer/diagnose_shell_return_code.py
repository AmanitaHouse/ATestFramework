#!/usr/bin/env python3
"""Proposed execution workflow for NATIVE_SHELL_RETURN_CODE_CAPTURE_DIAGNOSTIC.

The live channel is disabled. This workflow runs the installed-package
preflight and records that an outside-managed-session probe is required
before any later launch. It does not call ``atestframework.session.cli``
and it does not start an emulator.

A later authorised execution, and only that execution, would:

1. Verify the non-editable wheel of the reviewed revision.
2. Probe the diagnostic specification outside a ManagedSession and require
   ``PREREQUISITE_BLOCKED`` / ``NOT_EXECUTED`` before contact.
3. Launch one fresh Commodore AmigaOS 3.1 disposable,
   ``amigaos31-a4000-shell-rc-diag-1``, for one three-case sequence.

That launch is not part of this preparation.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from diagnose_reclamation import probe_reached_session_gate  # noqa: E402
from workflow import verify_non_editable_dev_wheel_install  # noqa: E402

from atestframework.adapt.amigent.shell_rc_diagnostic import (  # noqa: E402
    OBJECTIVE_ID,
    PROPOSED_TARGET_ID,
    SHELL_RC_DIAGNOSTIC_LIVE_CHANNEL_ENABLED,
)

LIVE_CHANNEL_BLOCKER = (
    "SHELL_RC_DIAGNOSTIC_LIVE_CHANNEL_ENABLED is false; "
    "the disposable Shell route is connected, and the AmiGent channel "
    "is not opened"
)


def live_execution_permitted() -> bool:
    """The preparation grant does not authorise a launch."""
    return SHELL_RC_DIAGNOSTIC_LIVE_CHANNEL_ENABLED is True


def prepare_execution(*, wheel: Path | None) -> dict:
    """Installed-package preflight, then the live-channel refusal.

    ``probe_reached_session_gate`` is the outside-session check a later
    launch must pass before ``session.cli``. This function does not run it
    against a target.
    """
    if wheel is None:
        preflight: list[str] = ["installed-package wheel was not supplied"]
        preflight_info: dict = {}
    else:
        preflight_info, preflight = verify_non_editable_dev_wheel_install(wheel)
    return {
        "objective_id": OBJECTIVE_ID,
        "proposed_target_id": PROPOSED_TARGET_ID,
        "live_channel_enabled": live_execution_permitted(),
        "launch_permitted": False,
        "preflight": preflight_info,
        "preflight_problems": preflight,
        "outside_session_probe": probe_reached_session_gate.__name__,
        "blocker": None if live_execution_permitted() else LIVE_CHANNEL_BLOCKER,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, default=None)
    args = parser.parse_args(argv)
    report = prepare_execution(wheel=args.wheel)
    print(report["blocker"] or "live channel enabled")
    if report["preflight_problems"]:
        print("preflight:")
        for problem in report["preflight_problems"]:
            print(f"- {problem}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
