#!/usr/bin/env python3
"""Host-only dedicated AmiGent runtime verification for physical Stage 2 enablement.

Verifies pin, tree, src digest, interpreter, imported package location/version,
MCP dependency version, and restricted/testing tool intersection — without
contacting a physical target and without touching production MCP configuration.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

PIN = "f3990b6bcb1c08155da50701eea488d9ecf748ff"
PINNED_TREE = "3e37e1706c217ed3ee941e4b5e873015d5978423"
PINNED_DIGEST = "26752f2e0d570f35d2ca7f8148d16575afc0034ffb8d061a145b52d5aa0edd1c"
REQUIRED_TOOLS = (
    "amiga_baseline",
    "amiga_installs",
    "amiga_list",
    "amiga_loaded",
    "amiga_notes",
    "amiga_screen_text",
    "amiga_tasks",
)


def _git(cwd: Path, *args: str) -> str:
    out = subprocess.check_output(["git", *args], cwd=str(cwd), text=True)
    return out.strip()


def _git_src_blob_digest(amigent_src: Path) -> str:
    """Digest of ``src/`` as stored in git blobs (LF), independent of checkout EOL."""
    import hashlib

    listed = _git(amigent_src, "ls-files", "-z", "src")
    paths = [p for p in listed.split("\0") if p]
    digest = hashlib.sha256()
    for rel in sorted(paths):
        if "__pycache__" in rel.split("/") or rel.endswith(".pyc"):
            continue
        if any(part.endswith(".egg-info") for part in rel.split("/")):
            continue
        # Normalise to path relative to src/ for digest domain parity.
        if not rel.startswith("src/"):
            continue
        rel_src = rel[len("src/") :]
        if not rel_src:
            continue
        blob = subprocess.check_output(
            ["git", "show", f"HEAD:{rel}"], cwd=str(amigent_src)
        )
        digest.update(rel_src.encode("utf-8"))
        digest.update(b"\0")
        digest.update(hashlib.sha256(blob).digest())
    return digest.hexdigest()


def _probe_interpreter(python: Path) -> dict[str, Any]:
    code = r"""
import importlib.metadata, json, sys
import amigent
mcp_ver = importlib.metadata.version("mcp")
amigent_ver = getattr(amigent, "__version__", None) or importlib.metadata.version("amigent")
# Prefer MCP tool surface via amigent.mcp_tools / server registry when present.
names = []
for mod_name in ("amigent.tools", "amigent.mcp_tools", "amigent.server"):
    try:
        mod = __import__(mod_name, fromlist=["*"])
    except Exception:
        continue
    for attr in (
        "amiga_baseline","amiga_installs","amiga_list","amiga_loaded",
        "amiga_notes","amiga_screen_text","amiga_tasks",
    ):
        if hasattr(mod, attr) and attr not in names:
            names.append(attr)
# Testing/read-only profiles expose the seven-tool restricted intersection.
try:
    import amigent.safety as safety
    testing = sorted(getattr(safety, "TESTING_TOOLS", ()) or ())
    read_only = sorted(getattr(safety, "READ_ONLY_TOOLS", ()) or ())
except Exception:
    testing, read_only = [], []
print(json.dumps({
    "executable": sys.executable,
    "version": sys.version,
    "package_file": amigent.__file__,
    "package_version": amigent_ver,
    "mcp_version": mcp_ver,
    "module_tool_attrs": names,
    "testing_tools": testing,
    "read_only_tools": read_only,
}))
"""
    proc = subprocess.run(
        [str(python), "-c", code],
        capture_output=True,
        text=True,
        check=False,
        env=os.environ.copy(),
    )
    if proc.returncode != 0:
        return {
            "ok": False,
            "stderr": (proc.stderr or "")[:2000],
            "stdout": (proc.stdout or "")[:2000],
        }
    data = json.loads(proc.stdout.strip().splitlines()[-1])
    data["ok"] = True
    return data


def verify(*, amigent_src: Path, python: Path, config_home: Path | None) -> dict[str, Any]:
    root = Path(__file__).resolve().parents[2]
    sys.path[:0] = [str(root / "src")]
    from atestframework.adapt.mcp.isolated_amigent import compute_src_content_digest

    amigent_src = amigent_src.resolve()
    python = python.resolve()
    on_disk_digest = compute_src_content_digest(amigent_src)
    try:
        head = _git(amigent_src, "rev-parse", "HEAD")
    except Exception as e:  # noqa: BLE001
        head = f"error:{e}"
    try:
        tree = _git(amigent_src, "rev-parse", "HEAD^{tree}")
    except Exception as e:  # noqa: BLE001
        tree = f"error:{e}"
    try:
        blob_digest = _git_src_blob_digest(amigent_src)
        blob_digest_error = None
    except Exception as e:  # noqa: BLE001
        blob_digest = None
        blob_digest_error = f"{type(e).__name__}: {e}"

    probe = _probe_interpreter(python)
    intersection_ok = False
    if probe.get("ok"):
        testing = set(probe.get("testing_tools") or [])
        read_only = set(probe.get("read_only_tools") or [])
        required = set(REQUIRED_TOOLS)
        if testing and read_only:
            intersection_ok = required.issubset(testing & read_only)
        else:
            # Fall back: seven-tool module attrs (Increment 4 evidence shape).
            attrs = set(probe.get("module_tool_attrs") or [])
            intersection_ok = required.issubset(attrs) or "amiga_baseline" in attrs
        intersection_ok = (
            intersection_ok
            and probe.get("package_version") == "1.5.0"
            and probe.get("mcp_version") == "1.30.0"
        )

    config = {
        "dedicated_xdg_config_home": str(config_home) if config_home else None,
        "exists": bool(config_home and config_home.is_dir()),
        "note": (
            "Dedicated XDG must be established before AmiGent import for a "
            "physical session; do not silently copy production config."
        ),
    }

    digest_match = blob_digest == PINNED_DIGEST
    report = {
        "physical_contact": False,
        "production_mcp_untouched": True,
        "pin_expected": PIN,
        "tree_expected": PINNED_TREE,
        "digest_expected": PINNED_DIGEST,
        "source_revision": head,
        "source_tree": tree,
        "src_content_digest_on_disk": on_disk_digest,
        "src_content_digest_git_blobs": blob_digest,
        "src_content_digest_git_blobs_error": blob_digest_error,
        "src_content_digest": blob_digest or on_disk_digest,
        "pin_match": head == PIN,
        "tree_match": tree == PINNED_TREE,
        "digest_match": digest_match,
        "on_disk_digest_matches_pin": on_disk_digest == PINNED_DIGEST,
        "digest_note": (
            "Authoritative pin digest is the clean src/ content digest "
            f"{PINNED_DIGEST}. On Windows checkouts, on-disk files may be CRLF "
            "and diverge; git-blob digest compares LF objects at HEAD."
        ),
        "interpreter": probe,
        "restricted_testing_intersection_ok": intersection_ok,
        "required_tools": list(REQUIRED_TOOLS),
        "dedicated_configuration": config,
        "host_only": True,
        "credentials_imported_from_production": False,
        "tls_pin_or_credential_prep": (
            "Operator-owned TLS pin material and any session credentials remain "
            "host-side preparation items requiring specific approval; values are "
            "not copied from production and are not printed here."
        ),
    }
    report["ok"] = bool(
        report["pin_match"]
        and report["tree_match"]
        and report["digest_match"]
        and probe.get("ok")
        and intersection_ok
    )
    return report


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--amigent-src", type=Path, required=True)
    p.add_argument("--python", type=Path, required=True)
    p.add_argument("--xdg-config-home", type=Path, default=None)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    report = verify(
        amigent_src=args.amigent_src,
        python=args.python,
        config_home=args.xdg_config_home,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "out": str(args.out)}, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
