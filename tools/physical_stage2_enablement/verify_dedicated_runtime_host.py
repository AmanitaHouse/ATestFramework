#!/usr/bin/env python3
"""Host-only dedicated AmiGent runtime verification for physical Stage 2 enablement.

Prefers the previously verified Linux candidate. Verifies live source content
against pinned blobs (with an explicitly bounded CRLF→LF normalisation for
Windows checkouts), the exact seven-tool restricted/testing intersection via
MCP metadata enumeration, and controlled dedicated configuration — without
target contact or production credentials.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

PIN = "f3990b6bcb1c08155da50701eea488d9ecf748ff"
PINNED_TREE = "3e37e1706c217ed3ee941e4b5e873015d5978423"
PINNED_DIGEST = "26752f2e0d570f35d2ca7f8148d16575afc0034ffb8d061a145b52d5aa0edd1c"
REQUIRED_TOOLS = frozenset({
    "amiga_baseline",
    "amiga_installs",
    "amiga_list",
    "amiga_loaded",
    "amiga_notes",
    "amiga_screen_text",
    "amiga_tasks",
})
# Explicit bounded normalisation: only CRLF→LF on text; refuse other drift.
_TEXT_SUFFIXES = {
    ".py", ".md", ".txt", ".toml", ".cfg", ".ini", ".json", ".yml", ".yaml",
    ".in", ".rst", ".typed",
}


def _git(cwd: Path, *args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=str(cwd))


def _normalize_for_compare(data: bytes, *, rel: str) -> bytes:
    """Bounded EOL policy: CRLF→LF for known text suffixes only."""
    suffix = Path(rel).suffix.lower()
    if suffix in _TEXT_SUFFIXES or rel in {"LICENSE", "MANIFEST.in"}:
        return data.replace(b"\r\n", b"\n")
    return data


def _verify_live_files_vs_git_blobs(amigent_src: Path) -> dict[str, Any]:
    """Refuse substantive modifications, missing files, unexpected executables."""
    listed = _git(amigent_src, "ls-files", "-z", "src").decode().split("\0")
    git_rels = sorted(
        p[len("src/") :]
        for p in listed
        if p.startswith("src/")
        and p[len("src/") :]
        and "__pycache__" not in p.split("/")
        and not p.endswith(".pyc")
        and not any(part.endswith(".egg-info") for part in p.split("/"))
    )
    src_root = amigent_src / "src"
    mismatches: list[dict[str, str]] = []
    missing: list[str] = []
    digest = hashlib.sha256()
    for rel in git_rels:
        path = src_root / rel
        if not path.is_file():
            missing.append(rel)
            continue
        live = path.read_bytes()
        blob = _git(amigent_src, "show", f"HEAD:src/{rel}")
        live_n = _normalize_for_compare(live, rel=rel)
        # Git blobs are LF-canonical; compare live after bounded CRLF→LF only.
        if live_n != blob:
            mismatches.append(
                {
                    "path": rel,
                    "live_sha256": hashlib.sha256(live).hexdigest(),
                    "blob_sha256": hashlib.sha256(blob).hexdigest(),
                    "after_crlf_normalise_equal": str(live_n == blob),
                }
            )
        # Digest domain matches compute_src_content_digest over pinned LF content.
        digest.update(rel.encode("utf-8"))
        digest.update(b"\0")
        digest.update(hashlib.sha256(blob).digest())

    # Unexpected files on disk under src/ (not in git, not cache).
    unexpected: list[str] = []
    executable_unexpected: list[str] = []
    git_set = set(git_rels)
    for path in sorted(src_root.rglob("*")):
        if not path.is_file():
            continue
        if "__pycache__" in path.parts or path.name.endswith(".pyc"):
            continue
        if any(part.endswith(".egg-info") for part in path.parts):
            continue
        rel = path.relative_to(src_root).as_posix()
        if rel not in git_set:
            unexpected.append(rel)
            if os.access(path, os.X_OK) and path.suffix == ".py":
                executable_unexpected.append(rel)

    content_digest = digest.hexdigest()
    ok = (
        not missing
        and not mismatches
        and not unexpected
        and content_digest == PINNED_DIGEST
    )
    return {
        "ok": ok,
        "content_digest_from_pinned_blobs": content_digest,
        "digest_expected": PINNED_DIGEST,
        "digest_match": content_digest == PINNED_DIGEST,
        "missing_files": missing,
        "substantive_mismatches": mismatches[:50],
        "unexpected_files": unexpected[:50],
        "unexpected_executable_sources": executable_unexpected,
        "eol_policy": "CRLF→LF for known text suffixes only; binary compared exact",
        "files_checked": len(git_rels),
    }


def _verify_live_files_vs_digest_archive(amigent_src: Path) -> dict[str, Any]:
    """When no .git (clean archive install), require live compute_src_content_digest."""
    root = Path(__file__).resolve().parents[2]
    sys.path[:0] = [str(root / "src")]
    from atestframework.adapt.mcp.isolated_amigent import compute_src_content_digest

    digest = compute_src_content_digest(amigent_src)
    pin_file = amigent_src / ".atest_pinned_revision"
    tree_file = amigent_src / ".atest_pinned_tree"
    digest_file = amigent_src / ".atest_src_digest"
    status_file = amigent_src / ".atest_source_status"
    pin = pin_file.read_text(encoding="utf-8").strip() if pin_file.is_file() else None
    tree = tree_file.read_text(encoding="utf-8").strip() if tree_file.is_file() else None
    recorded = (
        digest_file.read_text(encoding="utf-8").strip() if digest_file.is_file() else None
    )
    status = (
        status_file.read_text(encoding="utf-8").strip() if status_file.is_file() else None
    )
    ok = (
        digest == PINNED_DIGEST
        and recorded == PINNED_DIGEST
        and pin == PIN
        and tree == PINNED_TREE
        and status == "clean"
    )
    return {
        "ok": ok,
        "mode": "clean_archive_live_digest",
        "src_content_digest": digest,
        "digest_expected": PINNED_DIGEST,
        "digest_match": digest == PINNED_DIGEST,
        "pin_file": pin,
        "tree_file": tree,
        "digest_file": recorded,
        "source_status": status,
    }


def _enumerate_mcp_tools(
    *,
    python: Path,
    amigent_src: Path,
    xdg_config_home: Path,
) -> dict[str, Any]:
    """Enumerate tools via AmiGent server registry under controlled env."""
    script = Path(__file__).resolve().parent / "_probe_mcp.py"
    # Minimal controlled environment — do not inherit production PYTHONPATH /
    # PYTHONHOME / foreign VIRTUAL_ENV from the caller.
    # absolute() keeps venv/bin/python; resolve() would follow to /usr/bin/python3.
    prefix = Path(python).expanduser().absolute().parent.parent
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": os.environ.get("HOME", str(Path.home())),
        "LANG": os.environ.get("LANG", "C.UTF-8"),
        "LC_ALL": os.environ.get("LC_ALL", "C.UTF-8"),
        "VIRTUAL_ENV": str(prefix),
        "XDG_CONFIG_HOME": str(xdg_config_home),
        "AMIGENT_TESTING": "1",
        "AMIGENT_READ_ONLY": "1",
        "AMIGENT_REQUIRE_TLS": "1",
        "AMIGENT_NO_UPDATE_CHECK": "1",
        "PYTHONPATH": str((amigent_src / "src").resolve()),
    }
    proc = subprocess.run(
        [str(python), str(script)],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )
    if proc.returncode != 0:
        return {
            "ok": False,
            "stderr": (proc.stderr or "")[:2000],
            "stdout": (proc.stdout or "")[:2000],
        }
    data = json.loads(proc.stdout.strip().splitlines()[-1])
    tools = set(data.get("mcp_tool_names") or [])
    testing = set(data.get("testing_tools") or [])
    read_only = set(data.get("read_only_tools") or [])
    # Exact intersection required — no attribute-presence fallback.
    if tools:
        intersection_ok = tools == REQUIRED_TOOLS
        source = "mcp_tools_list"
    elif testing and read_only:
        inter = testing & read_only
        intersection_ok = inter == REQUIRED_TOOLS
        source = "safety_TESTING_and_READ_ONLY_intersection"
        data["mcp_enum_note"] = (
            "MCP registry enumeration empty; used safety profile intersection"
        )
    else:
        intersection_ok = False
        source = "unavailable"
    data["intersection_source"] = source
    data["restricted_testing_intersection_ok"] = intersection_ok
    data["required_tools"] = sorted(REQUIRED_TOOLS)
    data["ok"] = bool(
        intersection_ok
        and data.get("package_version") == "1.5.0"
        and data.get("mcp_version") == "1.30.0"
        and data.get("amigent_testing") == "1"
        and data.get("amigent_read_only") == "1"
        and Path(str(data.get("xdg_config_home") or "")).resolve()
        == Path(xdg_config_home).resolve()
    )
    return data


def verify(
    *,
    amigent_src: Path,
    python: Path,
    config_home: Path,
) -> dict[str, Any]:
    amigent_src = amigent_src.resolve()
    # Do not follow bin/python → /usr/bin/python3 symlinks (would leave the venv).
    python = Path(python).expanduser().absolute()
    config_home = config_home.resolve()
    if not python.is_file() and not python.is_symlink():
        return {"ok": False, "error": f"candidate python missing: {python}"}
    if not config_home.is_dir():
        return {
            "ok": False,
            "error": "dedicated XDG_CONFIG_HOME missing; establish before AmiGent import",
        }

    git_dir = amigent_src / ".git"
    git_file = amigent_src / ".git"
    has_git = git_dir.is_dir() or git_file.is_file()
    if has_git:
        try:
            head = _git(amigent_src, "rev-parse", "HEAD").decode().strip()
            tree = _git(amigent_src, "rev-parse", "HEAD^{tree}").decode().strip()
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"git identity: {e}"}
        live = _verify_live_files_vs_git_blobs(amigent_src)
        source_block = {
            "mode": "git_worktree_live_vs_blob",
            "source_revision": head,
            "source_tree": tree,
            "pin_match": head == PIN,
            "tree_match": tree == PINNED_TREE,
            "live_vs_blob": live,
        }
        source_ok = (
            source_block["pin_match"]
            and source_block["tree_match"]
            and live.get("ok") is True
        )
    else:
        live = _verify_live_files_vs_digest_archive(amigent_src)
        source_block = {
            "mode": "clean_archive",
            "source_revision": live.get("pin_file"),
            "source_tree": live.get("tree_file"),
            "pin_match": live.get("pin_file") == PIN,
            "tree_match": live.get("tree_file") == PINNED_TREE,
            "live_digest": live,
        }
        source_ok = live.get("ok") is True

    probe = _enumerate_mcp_tools(
        python=python, amigent_src=amigent_src, xdg_config_home=config_home
    )

    identity = None
    if source_ok and probe.get("ok"):
        identity = {
            "source_revision": PIN,
            "source_tree": PINNED_TREE,
            "src_content_digest": PINNED_DIGEST,
            "source_status": "clean",
            "has_amiga_baseline": True,
            "intersection_tools": sorted(REQUIRED_TOOLS),
            "executable": str(python),
            "candidate_python": str(python),
            "package_file": probe["package_file"],
            "package_version": probe["package_version"],
            "mcp_version": probe["mcp_version"],
            "launcher_identity": True,
        }

    report = {
        "physical_contact": False,
        "production_mcp_untouched": True,
        "credentials_imported_from_production": False,
        "host_only": True,
        "pin_expected": PIN,
        "tree_expected": PINNED_TREE,
        "digest_expected": PINNED_DIGEST,
        "source": source_block,
        "interpreter": probe,
        "dedicated_configuration": {
            "xdg_config_home": str(config_home),
            "established_before_import": True,
            "note": "Controlled env set before AmiGent import; production not inherited",
        },
        "launcher_identity_record": identity,
        "ok": bool(source_ok and probe.get("ok") and identity is not None),
    }
    return report


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--amigent-src", type=Path, required=True)
    p.add_argument("--python", type=Path, required=True)
    p.add_argument("--xdg-config-home", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--identity-out", type=Path, default=None)
    args = p.parse_args()
    report = verify(
        amigent_src=args.amigent_src,
        python=args.python,
        config_home=args.xdg_config_home,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if args.identity_out and report.get("launcher_identity_record"):
        args.identity_out.parent.mkdir(parents=True, exist_ok=True)
        args.identity_out.write_text(
            json.dumps(report["launcher_identity_record"], indent=2, sort_keys=True)
            + "\n",
            encoding="utf-8",
        )
    print(json.dumps({"ok": report["ok"], "out": str(args.out)}, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
