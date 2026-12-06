#!/usr/bin/env python3
"""Record and check the SHA-256 identity of the exact release distributions.

``write`` hashes a distribution directory that must contain exactly the wheel and
sdist for one version, and creates a ``SHA256SUMS`` file (``sha256sum`` format)
outside that directory. It never overwrites an existing file.

``verify`` checks files against ``SHA256SUMS`` (for example after copying them to
another platform, or after downloading the published release assets) and,
optionally, that installed-package verification reports passed for exactly
those files and that the ApolloExplorer compatibility report checked exactly
that wheel.

Usage:
  python tools/release_checksums.py write <dist-dir> --output <SHA256SUMS> [--version V]
  python tools/release_checksums.py verify <SHA256SUMS> --dist-dir <dir>
      [--report R ...] [--compat-report C ...]
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import sys
from pathlib import Path

from write_once import OutputRefused, check_new_output, write_new_text

ROOT = Path(__file__).resolve().parents[1]
COMPATIBLE = "COMPATIBLE_WITH_VERSION_GATE_STUBBED"


def source_version() -> str:
    tree = ast.parse((ROOT / "src" / "atestframework" / "__init__.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "__version__" for t in node.targets):
            return ast.literal_eval(node.value)
    raise SystemExit("cannot read __version__")


def expected_names(version: str) -> set[str]:
    return {f"atestframework-{version}-py3-none-any.whl", f"atestframework-{version}.tar.gz"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def parse_sums(text: str) -> dict[str, str]:
    sums = {}
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        parts = line.split(None, 1)
        if len(parts) != 2 or len(parts[0]) != 64:
            raise ValueError(f"line {number} is not '<sha256>  <file>'")
        name = parts[1].strip().lstrip("*")
        if name in sums or "/" in name or "\\" in name:
            raise ValueError(f"line {number}: duplicate or non-plain file name {name!r}")
        sums[name] = parts[0].lower()
    return sums


def cmd_write(args) -> int:
    dist = args.dist_dir.resolve()
    version = args.version or source_version()
    if not dist.is_dir():
        print(f"refused: {args.dist_dir} is not a directory", file=sys.stderr)
        return 1
    present = {p.name for p in dist.iterdir()}
    if present != expected_names(version):
        print(f"refused: {args.dist_dir} must contain exactly {sorted(expected_names(version))}; "
              f"found {sorted(present)}", file=sys.stderr)
        return 1
    try:
        output = check_new_output(args.output, keep_clear_of={"dist directory": dist})
    except OutputRefused as exc:
        print(f"refused: --output {exc}", file=sys.stderr)
        return 1
    lines = [f"{sha256(dist / name)}  {name}" for name in sorted(present)]
    write_new_text(output, "\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"SHA256SUMS_WRITTEN {args.output}")
    return 0


def check_report(path: Path, sums: dict[str, str], version: str) -> list[str]:
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"{path}: unreadable report ({exc})"]
    problems = []
    if report.get("result") != "PASS":
        problems.append(f"{path}: result {report.get('result')}")
    failed = [c.get("check") for c in report.get("checks", []) if not c.get("ok")]
    if failed or not report.get("checks"):
        problems.append(f"{path}: failing or missing checks {failed}")
    if not any(c.get("check") == "distributions_unchanged_during_verification" and c.get("ok")
               for c in report.get("checks", [])):
        problems.append(f"{path}: no record that the distributions were unchanged during verification")
    if report.get("framework_version") != version:
        problems.append(f"{path}: framework_version {report.get('framework_version')} != {version}")
    for kind, entry in (report.get("distributions") or {}).items():
        if sums.get(entry.get("name")) != entry.get("sha256"):
            problems.append(f"{path}: {kind} {entry.get('name')} SHA-256 does not match SHA256SUMS")
    if {e.get("name") for e in (report.get("distributions") or {}).values()} != set(sums):
        problems.append(f"{path}: verified files differ from those in SHA256SUMS")
    return problems


def check_compat_report(path: Path, sums: dict[str, str]) -> list[str]:
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"{path}: unreadable report ({exc})"]
    problems = []
    if report.get("result") != COMPATIBLE or report.get("problems"):
        problems.append(f"{path}: result {report.get('result')} problems {report.get('problems')}")
    if not report.get("disclosure"):
        problems.append(f"{path}: the stubbed version gate is not disclosed")
    wheel = report.get("wheel") or {}
    if sums.get(wheel.get("name")) != wheel.get("sha256") or not str(wheel.get("name", "")).endswith(".whl"):
        problems.append(f"{path}: checked wheel {wheel.get('name')} does not match SHA256SUMS")
    if not str(report.get("wheel_source", "")).startswith("given"):
        problems.append(f"{path}: the wheel was rebuilt rather than given with --wheel")
    return problems


def cmd_verify(args) -> int:
    version = args.version or source_version()
    try:
        sums = parse_sums(args.sums.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"SHA256SUMS invalid: {exc}", file=sys.stderr)
        return 1
    problems = []
    if set(sums) != expected_names(version):
        problems.append(f"SHA256SUMS lists {sorted(sums)}, expected {sorted(expected_names(version))}")
    for name, digest in sorted(sums.items()):
        path = args.dist_dir / name
        if not path.is_file():
            problems.append(f"{name}: missing from {args.dist_dir}")
        elif sha256(path) != digest:
            problems.append(f"{name}: SHA-256 mismatch")
        else:
            print(f"{name}: OK")
    for report in args.report or []:
        problems += check_report(report, sums, version)
    for report in args.compat_report or []:
        problems += check_compat_report(report, sums)
    for problem in problems:
        print(f"problem: {problem}", file=sys.stderr)
    print("RELEASE_ASSETS_VERIFIED" if not problems else "RELEASE_ASSETS_NOT_VERIFIED")
    return 1 if problems else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    w = sub.add_parser("write", help="Create SHA256SUMS for a distribution directory")
    w.add_argument("dist_dir", type=Path)
    w.add_argument("--output", type=Path, required=True, help="New SHA256SUMS path outside the dist directory")
    w.add_argument("--version", help="Expected version (default: this checkout's __version__)")
    v = sub.add_parser("verify", help="Check files and reports against SHA256SUMS")
    v.add_argument("sums", type=Path)
    v.add_argument("--dist-dir", type=Path, required=True, help="Directory holding the wheel and sdist")
    v.add_argument("--report", type=Path, action="append", help="Installed-package verification report")
    v.add_argument("--compat-report", type=Path, action="append",
                   help="ApolloExplorer offline compatibility report for the given wheel")
    v.add_argument("--version", help="Expected version (default: this checkout's __version__)")
    args = parser.parse_args(argv)
    return cmd_write(args) if args.command == "write" else cmd_verify(args)


if __name__ == "__main__":
    sys.exit(main())
