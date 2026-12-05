#!/usr/bin/env python3
"""Cursor beforeShellExecution: refuse git commit/tag with wrong identity."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys

CANON_NAME = "AmanitaHouse"
CANON_EMAIL = "226066545+AmanitaHouse@users.noreply.github.com"


def _cfg(key: str) -> str:
    try:
        return subprocess.check_output(
            ["git", "config", "--get", key], text=True, stderr=subprocess.DEVNULL
        ).strip()
    except Exception:
        return ""


def _effective(kind: str) -> tuple[str, str]:
    if kind == "author":
        return (
            os.environ.get("GIT_AUTHOR_NAME") or _cfg("user.name"),
            os.environ.get("GIT_AUTHOR_EMAIL") or _cfg("user.email"),
        )
    return (
        os.environ.get("GIT_COMMITTER_NAME")
        or os.environ.get("GIT_AUTHOR_NAME")
        or _cfg("user.name"),
        os.environ.get("GIT_COMMITTER_EMAIL")
        or os.environ.get("GIT_AUTHOR_EMAIL")
        or _cfg("user.email"),
    )


def main() -> int:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        payload = {}
    cmd = str(payload.get("command") or payload.get("commandLine") or "")
    # Match commit / annotated tag creation (not status/log).
    is_commit = bool(re.search(r"\bgit(?:\.exe)?\s+commit\b", cmd, re.I))
    is_ann_tag = bool(
        re.search(r"\bgit(?:\.exe)?\s+tag\b[^\n]*\s(-a|--annotate)\b", cmd, re.I)
    )
    if not is_commit and not is_ann_tag:
        print(json.dumps({"permission": "allow"}))
        return 0

    an, ae = _effective("author")
    cn, ce = _effective("committer")
    if is_commit:
        if (an, ae) != (CANON_NAME, CANON_EMAIL) or (cn, ce) != (CANON_NAME, CANON_EMAIL):
            print(
                json.dumps(
                    {
                        "permission": "deny",
                        "user_message": (
                            f"git-identity: local commit requires "
                            f"{CANON_NAME} <{CANON_EMAIL}> "
                            f"(got author={an} <{ae}>, committer={cn} <{ce}>). "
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
                            f"(got {cn} <{ce}>). Use tools/tag-annotated.sh "
                            "after identity is corrected."
                        ),
                    }
                )
            )
            return 0
    print(json.dumps({"permission": "allow"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
