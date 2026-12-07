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

This tool is the supported production installation path. It always adds the
framework's own host state (``.atestframework/host-state`` in this repository)
to the scan roots. While the reserved legacy target is held in the framework's
store, the tool requires the legacy declaration to name exactly that store. A
different registry root or narrower scan roots therefore cannot leave the
legacy target out of the anchor.

``--verify-only`` performs every establishment check and reports the anchor
that would be written, without creating the anchor, the registry root or any
other file. Nothing in any declared target's state is created or modified.
It reports the real anchor location and the interpreter, and applies the same
location boundary as establishment: it refuses from WSL, from a packaged
Windows interpreter (for example the Microsoft Store Python), and while any
package-private copy of the authority folder exists. When an anchor already
exists it reports that establishment would retain it unchanged.

Run this tool with a conventional (unpackaged) Python interpreter on Windows.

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
from atestframework.admit.disposable_registry import (  # noqa: E402
    LEGACY_DISPOSABLE_MACHINE_ID,
    TargetAdmissionError,
    canonicalise_host_path,
)
from atestframework.admit.host_authority import (  # noqa: E402
    ProtectedTargetDeclaration,
    establish_host_authority,
    load_prepared_configuration,
)

# The framework's own host state, where its tools keep sessions, the physical
# enablement targets and the reserved legacy target. These locations match the
# tools that write that state, so they do not depend on the configuration.
FRAMEWORK_HOST_STATE = ROOT / ".atestframework" / "host-state"
LEGACY_AUTHORITATIVE_DISPOSITION = (
    FRAMEWORK_HOST_STATE / "disposable-lifecycle-acceptance" / "disposition"
)


def _framework_boundary(
    declarations: tuple[ProtectedTargetDeclaration, ...], scan_roots: tuple[str, ...]
) -> tuple[str, ...]:
    """Always scan the framework host state; pin the reserved legacy store.

    Returns the scan roots to use. When the framework's legacy store holds a
    held record, the reserved legacy target must be declared with exactly that
    authoritative disposition directory.
    """
    roots = list(scan_roots)
    if FRAMEWORK_HOST_STATE.is_dir():
        roots.append(str(FRAMEWORK_HOST_STATE))
    record = LEGACY_AUTHORITATIVE_DISPOSITION / "targets" / f"{LEGACY_DISPOSABLE_MACHINE_ID}.json"
    if record.exists():
        try:
            held = json.loads(record.read_text(encoding="utf-8")).get("disposition") != "CLEAN"
        except (OSError, ValueError, AttributeError) as exc:
            raise TargetAdmissionError(f"unreadable legacy disposition record {record}: {exc}") from exc
        if held:
            expected = canonicalise_host_path(
                str(LEGACY_AUTHORITATIVE_DISPOSITION), must_exist=True
            ).norm_key
            legacy = next(
                (d for d in declarations if d.machine_id == LEGACY_DISPOSABLE_MACHINE_ID), None
            )
            if legacy is None or canonicalise_host_path(
                legacy.authoritative_disposition_dir, must_exist=False
            ).norm_key != expected:
                raise TargetAdmissionError(
                    f"reserved target {LEGACY_DISPOSABLE_MACHINE_ID!r} is held in the framework "
                    f"store {LEGACY_AUTHORITATIVE_DISPOSITION}; it must be declared with that "
                    f"authoritative disposition directory"
                )
    unique: dict[str, str] = {}
    for root in roots:
        unique.setdefault(canonicalise_host_path(root, must_exist=False).norm_key, root)
    return tuple(unique.values())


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
    try:
        registry_root, declarations, scan_roots = _configuration(args)
        scan_roots = _framework_boundary(declarations, scan_roots)
        if args.verify_only:
            report = host_authority.verify_host_authority_establishment(
                registry_root,
                protected_targets=declarations,
                completeness_scan_roots=scan_roots,
            )
            print(
                json.dumps(
                    {"status": "verified", "anchor_written": False, **report},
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
                "anchor": authority.anchor_path,
                **authority.to_dict(),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
