#!/usr/bin/env python3
"""Establish the host's single authoritative disposable target registry (ADR-0014).

Writes the per-user host admission authority anchor once. It pins one
registry root and the explicitly declared protected (held) targets whose
storage boundaries are verified against their emulator configurations. An
existing anchor is never re-pointed to another root.

The configuration comes either from a prepared file (``--config``, schema
``atestframework.prepared_host_admission_authority.v1`` with
``registry_root``, ``protected_targets`` and ``completeness_scan_roots``) or
from ``--registry-root`` with ``--protected-declarations`` and ``--scan-root``.
Protected declarations are objects with ``machine_id``, ``endpoint_port``,
``authoritative_disposition_dir``, ``config_paths``, ``writable_paths`` and
optional ``emulator_kind``. At least one completeness scan root is required,
and the roots must cover the host state directory holding the registry root
and every declared or registered path. Every configuration under them that
mounts protected storage must be declared for that target, every held
disposition record under them must belong to a declared or registered target,
and any unreadable location refuses.

``--verify-only`` performs every establishment check and reports the anchor
that would be written, without creating the anchor, the registry root or any
other file. Nothing in any declared target's state is created or modified.

Usage::

    python tools/establish_host_admission_authority.py --config <prepared.json> [--verify-only]
    python tools/establish_host_admission_authority.py \\
        --registry-root <dir> [--protected-declarations <file.json>] \\
        --scan-root <dir> [--scan-root <dir> ...] [--verify-only]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from atestframework.admit import host_authority  # noqa: E402
from atestframework.admit.disposable_registry import TargetAdmissionError  # noqa: E402
from atestframework.admit.host_authority import (  # noqa: E402
    ProtectedTargetDeclaration,
    establish_host_authority,
    load_prepared_configuration,
    prepare_host_authority,
)


def _configuration(args: argparse.Namespace):
    if args.config is not None:
        if args.registry_root or args.protected_declarations or args.scan_root:
            raise TargetAdmissionError(
                "--config cannot be combined with --registry-root, "
                "--protected-declarations or --scan-root"
            )
        return load_prepared_configuration(args.config)
    if args.registry_root is None:
        raise TargetAdmissionError("either --config or --registry-root is required")
    declarations: tuple[ProtectedTargetDeclaration, ...] = ()
    if args.protected_declarations is not None:
        raw = json.loads(args.protected_declarations.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            raise TargetAdmissionError("protected declarations must be a JSON list")
        declarations = tuple(ProtectedTargetDeclaration.from_dict(d) for d in raw)
    return str(args.registry_root), declarations, tuple(str(p) for p in args.scan_root)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=None)
    parser.add_argument("--registry-root", type=Path, default=None)
    parser.add_argument("--protected-declarations", type=Path, default=None)
    parser.add_argument("--scan-root", type=Path, action="append", default=[])
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args(argv)
    anchor = host_authority.authority_file_path()
    try:
        registry_root, declarations, scan_roots = _configuration(args)
        if args.verify_only:
            prepared = prepare_host_authority(
                registry_root,
                protected_targets=declarations,
                completeness_scan_roots=scan_roots,
            )
            print(
                json.dumps(
                    {
                        "status": "verified",
                        "anchor": str(anchor),
                        "anchor_present": anchor.exists(),
                        "anchor_written": False,
                        **prepared.report(),
                        "anchor_payload": prepared.anchor_payload(),
                    },
                    indent=2,
                )
            )
            return 0
        authority = establish_host_authority(
            registry_root,
            protected_targets=declarations,
            completeness_scan_roots=scan_roots,
        )
    except (OSError, ValueError, TargetAdmissionError) as exc:
        print(json.dumps({"status": "refused", "error": str(exc)}, indent=2))
        return 2
    print(
        json.dumps(
            {
                "status": "established",
                "anchor": str(anchor),
                **authority.to_dict(),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
