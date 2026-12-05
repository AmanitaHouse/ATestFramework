#!/usr/bin/env python3
"""ADR-0012: run formal Echo JSON via confined_echo_shell adapter + CLI wiring."""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atestframework.adapt.builtins import ensure_builtin_adapters
from atestframework.adapt.factory import create_adapter, list_adapters
from atestframework.disposition.store import DispositionStore
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.model.load import load_test_file


def main() -> int:
    ensure_builtin_adapters(force=True)
    print("adapters", list_adapters(), flush=True)

    key_path = Path(
        os.environ.get(
            "ATEST_PHYSICAL_KEY",
            "/home/ami/.config/atestframework-physical-session/amigent/key",
        )
    )
    amigent_src = Path(
        os.environ.get("ATEST_PHYSICAL_AMIGENT_SRC", "/tmp/amigent-areac-c-req3/src")
    )
    roster = os.environ.get(
        "ATEST_PHYSICAL_ROSTER", "amiga-38581fb312185f6b85f1ab249458af36"
    )
    host = os.environ.get("ATEST_PHYSICAL_HOST", "10.20.20.199")
    port = int(os.environ.get("ATEST_PHYSICAL_PORT", "6801"))
    key = key_path.read_text(encoding="utf-8").strip()

    os.environ["AMIGENT_TESTING"] = "1"
    os.environ["AMIGENT_REQUIRE_TLS"] = "1"
    os.environ["AMIGENT_TLS"] = "on"
    os.environ.pop("AMIGENT_READ_ONLY", None)
    os.environ["AMIGENT_HOST"] = roster
    os.environ["AMIGENT_KEY"] = key

    adapter = create_adapter(
        "confined_echo_shell",
        options={
            "host": host,
            "port": port,
            "roster": roster,
            "key": key,
            "amigent_src": str(amigent_src),
            "environment": "workbench",
            "objective_authorised": True,
        },
    )
    defn = load_test_file(ROOT / "examples/tests/amiga_dos_echo_oracle_formal.json")
    with tempfile.TemporaryDirectory() as tmp:
        result = LifecycleRunner(
            DispositionStore(Path(tmp)), adapter, target_id="apollo-v4-sa-phys-1"
        ).run(defn)

    out = {
        "functional": result.functional.value,
        "infrastructure": result.infrastructure.value,
        "cleanup": result.cleanup.value,
        "messages": list(result.messages),
        "stages": [
            {"stage": s.stage, "name": s.name, "status": s.status, "detail": s.detail}
            for s in result.stages
        ],
        "last_output": adapter.last_output,
        "last_rc": adapter.last_rc,
        "route_outcome": None
        if adapter.last_route is None
        else adapter.last_route.outcome,
        "route_reason": None
        if adapter.last_route is None
        else adapter.last_route.reason,
        "general_exec": False,
        "adapter": "confined_echo_shell",
        "test_id": defn.id,
    }
    print(json.dumps(out, indent=2), flush=True)
    ok = (
        result.functional.value == "PASS"
        and result.infrastructure.value == "COMPLETED"
    )
    print("PHYSICAL_ECHO_PASS" if ok else "PHYSICAL_ECHO_FAIL", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
