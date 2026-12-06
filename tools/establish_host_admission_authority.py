#!/usr/bin/env python3
"""Establish the host's single authoritative disposable target registry (ADR-0014).

Writes the per-user host admission authority anchor once. It pins one
registry root and the explicitly declared protected (held) targets whose
storage boundaries are verified against their emulator configurations. An
existing anchor is never re-pointed to another root.

Protected declarations are a JSON list of objects with ``machine_id``,
``endpoint_port``, ``authoritative_disposition_dir``, ``config_paths``,
``writable_paths`` and optional ``emulator_kind``. Nothing in any declared
target's state is created or modified.

Usage::

    python tools/establish_host_admission_authority.py \\
        --registry-root <dir> [--protected-declarations <file.json>]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from atestframework.admit.disposable_registry import TargetAdmissionError  # noqa: E402
from atestframework.admit.host_authority import (  # noqa: E402
    ProtectedTargetDeclaration,
    authority_file_path,
    establish_host_authority,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry-root", type=Path, required=True)
    parser.add_argument("--protected-declarations", type=Path, default=None)
    args = parser.parse_args(argv)
    declarations: list[ProtectedTargetDeclaration] = []
    try:
        if args.protected_declarations is not None:
            raw = json.loads(args.protected_declarations.read_text(encoding="utf-8"))
            if not isinstance(raw, list):
                raise TargetAdmissionError("protected declarations must be a JSON list")
            declarations = [ProtectedTargetDeclaration.from_dict(d) for d in raw]
        authority = establish_host_authority(
            args.registry_root, protected_targets=declarations
        )
    except (OSError, ValueError, TargetAdmissionError) as exc:
        print(json.dumps({"status": "refused", "error": str(exc)}, indent=2))
        return 2
    print(
        json.dumps(
            {
                "status": "established",
                "anchor": str(authority_file_path()),
                **authority.to_dict(),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
