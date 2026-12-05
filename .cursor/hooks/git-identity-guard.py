#!/usr/bin/env python3
"""Cursor beforeShellExecution: refuse git commit/tag with wrong identity."""
from __future__ import annotations

import json
import re
import subprocess
import sys

CANON_NAME = "AmanitaHouse"
CANON_EMAIL = "226066545+AmanitaHouse@users.noreply.github.com"


def _resolved(kind: str) -> tuple[str, str]:
    """Return (name, email) from `git var GIT_AUTHOR_IDENT` / `GIT_COMMITTER_IDENT`."""
    try:
        ident = subprocess.check_output(
            ["git", "var", kind], text=True, stderr=subprocess.DEVNULL
        ).strip()
    except Exception:
        return ("", "")
    m = re.match(r"^(.*) <([^>]+)>", ident)
    if not m:
        return ("", "")
    return (m.group(1), m.group(2))


def main() -> int:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        payload = {}
    cmd = str(payload.get("command") or payload.get("commandLine") or "")
    is_commit = bool(re.search(r"\bgit(?:\.exe)?\s+commit\b", cmd, re.I))
    is_ann_tag = bool(
        re.search(r"\bgit(?:\.exe)?\s+tag\b[^\n]*\s(-a|--annotate)\b", cmd, re.I)
    )
    is_push = bool(re.search(r"\bgit(?:\.exe)?\s+push\b", cmd, re.I))
    if not is_commit and not is_ann_tag and not is_push:
        print(json.dumps({"permission": "allow"}))
        return 0

    an, ae = _resolved("GIT_AUTHOR_IDENT")
    cn, ce = _resolved("GIT_COMMITTER_IDENT")

    if is_commit:
        if (an, ae) != (CANON_NAME, CANON_EMAIL) or (cn, ce) != (
            CANON_NAME,
            CANON_EMAIL,
        ):
            print(
                json.dumps(
                    {
                        "permission": "deny",
                        "user_message": (
                            f"git-identity: local commit requires "
                            f"{CANON_NAME} <{CANON_EMAIL}> "
                            f"(resolved author={an} <{ae}>, committer={cn} <{ce}>). "
                            "GitHub <noreply@github.com> is valid only for "
                            "GitHub web-flow merges."
                        ),
                    }
                )
            )
            return 0
    if is_ann_tag:
        if (cn, ce) != (CANON_NAME, CANON_EMAIL):
            print(
                json.dumps(
                    {
                        "permission": "deny",
                        "user_message": (
                            f"git-identity: annotated tag requires tagger "
                            f"{CANON_NAME} <{CANON_EMAIL}> "
                            f"(resolved {cn} <{ce}>). Use tools/tag-annotated.sh "
                            "after identity is corrected."
                        ),
                    }
                )
            )
            return 0
    if is_push:
        # Pre-push hook performs range verification; here only ensure local
        # resolved identity is canonical so force-pushes are not made under
        # a defective workstation identity.
        if (cn, ce) != (CANON_NAME, CANON_EMAIL):
            print(
                json.dumps(
                    {
                        "permission": "deny",
                        "user_message": (
                            f"git-identity: push requires resolved committer "
                            f"{CANON_NAME} <{CANON_EMAIL}> "
                            f"(got {cn} <{ce}>)."
                        ),
                    }
                )
            )
            return 0
    print(json.dumps({"permission": "allow"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
