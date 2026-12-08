#!/usr/bin/env python3
"""Historical confined Echo demo — refused under PORTABLE_COMPATIBILITY_READINESS.

This entry point previously set ``objective_authorised=True`` and used a
temporary disposition store. That path is **not** authoritative admission and
must not bypass portable Echo readiness gates.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atestframework.portable_echo_compatibility import (  # noqa: E402
    refuse_legacy_demo_self_authorisation,
)


def main() -> int:
    decision = refuse_legacy_demo_self_authorisation()
    out = {
        "outcome": "LEGACY_PHYSICAL_ECHO_DEMO_REFUSED",
        "allowed": decision.allowed,
        "reason": decision.reason,
        "checks": dict(decision.checks),
        "note": (
            "Use a sealed portable Echo binding with authoritative disposition, "
            "enabled physical admission and issued session authority under a "
            "separately authorised live objective. ADR-0011 discovery is not "
            "Echo authorisation."
        ),
    }
    print(json.dumps(out, indent=2), flush=True)
    print("PHYSICAL_ECHO_REFUSED", flush=True)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
