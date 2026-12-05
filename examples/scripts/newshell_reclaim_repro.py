#!/usr/bin/env python3
"""Permanent minimal reproducer for NewShell/EndShell unreclaimed free memory.

Usage (WSL / Linux host with AmiGent):

  # Disposable AmigaOS 3.1 reference (WinUAE + bsdsocket, port 16801):
  AMIGENT_TLS=off AMIGENT_TESTING=1 \\
    python3 examples/scripts/newshell_reclaim_repro.py --target disposable

  # Physical ApolloOS (requires session key + TLS):
  AMIGENT_TESTING=1 AMIGENT_REQUIRE_TLS=1 AMIGENT_TLS=on \\
    python3 examples/scripts/newshell_reclaim_repro.py --target physical

Prints per-cycle Δ sysinfo.total_free. ApolloOS expected ≈ -53208;
AmigaOS 3.1 disposable expected |Δ| ≤ 512.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from atestframework.newshell_reclaim import (  # noqa: E402
    APOLLOOS_NEWSHELL_ENDSHELL_QUANTUM_BYTES,
    RECLAIM_SLACK_BYTES,
    near_zero,
    within_slack,
)


def _amigent_src() -> Path:
    env = os.environ.get("AMIGENT_SRC")
    if env:
        return Path(env)
    return Path("/tmp/amigent-areac-c-req3/src")


def _connect_params(target: str) -> tuple[str, int, str, str | None]:
    if target == "disposable":
        key_path = ROOT / (
            ".atestframework/host-state/physical-enablement/"
            "disposable-r92-a4000/evidence/shell-route-rehearsal/"
            "disposable-shell-route.key"
        )
        if not key_path.is_file():
            # Fallback: DH0 S: key when evidence key absent
            key_path = ROOT / (
                ".atestframework/host-state/physical-enablement/"
                "disposable-r92-a4000/DH0/S/amigent.key"
            )
        key = key_path.read_text(encoding="ascii").strip()
        return "127.0.0.1", 16801, key, None
    xdg = Path(
        os.environ.get(
            "XDG_CONFIG_HOME",
            "/home/ami/.config/atestframework-physical-session",
        )
    )
    key = (xdg / "amigent" / "key").read_text(encoding="utf-8").strip()
    roster = os.environ.get(
        "AMIGENT_HOST", "amiga-38581fb312185f6b85f1ab249458af36"
    )
    host = os.environ.get("ATEST_PHYSICAL_HOST", "10.20.20.199")
    return host, 6801, key, roster


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--target",
        choices=("disposable", "physical"),
        required=True,
    )
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument(
        "--open-cmd",
        default="C:NewShell",
        help="Open command (C:NewShell or C:NewCLI)",
    )
    parser.add_argument(
        "--end-cmd",
        default="EndShell",
        help="End command (EndShell or EndCLI)",
    )
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    src = _amigent_src()
    sys.path.insert(0, str(src))
    os.environ.setdefault("AMIGENT_TESTING", "1")

    from amigent import safety
    from amigent.amigentd import Amigentd
    from amigent.channel import AmigaChannel

    host, port, key, roster = _connect_params(args.target)
    os.environ["AMIGENT_KEY"] = key
    address = roster or host

    def free_bytes() -> int:
        if roster:
            ch = AmigaChannel(roster, port, timeout=30, key=key, address=host)
        else:
            ch = AmigaChannel(host, port, timeout=30, key=key, address=host)
        ch.connect()
        try:
            info = ch.sysinfo()
            return int(info["total_free"])
        finally:
            ch.close()

    def focus_and_execute(screen) -> None:
        tree = screen.ui_tree()
        cands = [
            w
            for w in (tree if isinstance(tree, list) else [])
            if isinstance(w, dict)
            and w.get("kind") == "window"
            and int(w.get("w", 0)) * int(w.get("h", 0)) >= 200 * 100
        ]
        cands.sort(key=lambda w: int(w["w"]) * int(w["h"]), reverse=True)
        for w in cands[:2]:
            screen.click(
                int(w["x"]) + max(40, int(w["w"]) // 2),
                int(w["y"]) + 8,
                "left",
                False,
            )
            time.sleep(0.3)
            menus = screen.menus()
            if any(
                isinstance(e, dict)
                and e.get("kind") == "menu"
                and str(e.get("text", "")).lower() == "workbench"
                for e in (menus or [])
            ):
                break
        entries = screen.menus()
        menu = next(
            e
            for e in entries
            if e.get("kind") == "menu" and str(e.get("text", "")).lower() == "workbench"
        )
        item = next(
            e
            for e in entries
            if e.get("kind") == "item"
            and str(e.get("text", "")).lower().startswith("execute command")
        )

        def centre(e):
            return (
                int(e["x"]) + max(1, int(e["w"]) // 2),
                int(e["y"]) + max(1, int(e["h"]) // 2),
            )

        screen.move(*centre(menu))
        time.sleep(0.05)
        screen.button("right", True)
        time.sleep(0.15)
        screen.move(*centre(item))
        time.sleep(0.15)
        screen.button("right", False)
        time.sleep(0.5)

    def shell_wins(tree):
        out = []
        for w in tree if isinstance(tree, list) else []:
            if not isinstance(w, dict) or w.get("kind") != "window":
                continue
            t = str(w.get("title", "")).lower()
            if "shell" in t or "cli" in t or t == "atest":
                out.append(w)
        return out

    results = []
    for rep in range(1, args.repeats + 1):
        safety.resume(host)
        time.sleep(0.3)
        before = free_bytes()
        screen = Amigentd(address if roster else host, port, timeout=60, key=key)
        screen.connect()
        try:
            focus_and_execute(screen)
            titles_before = {str(w.get("title")) for w in shell_wins(screen.ui_tree())}
            for _ in range(24):
                screen.press("backspace")
            screen.type_text(args.open_cmd)
            time.sleep(0.3)
            screen.press("return")
            time.sleep(1.8)
            wins = shell_wins(screen.ui_tree())
            target = next(
                (w for w in wins if str(w.get("title")) not in titles_before),
                None,
            )
            if target is None:
                target = next(
                    (w for w in wins if str(w.get("title", "")).lower() != "atest"),
                    wins[-1] if wins else None,
                )
            if target is None:
                raise RuntimeError("open failed — no Shell/CLI window")
            screen.click(
                int(target["x"]) + max(40, int(target["w"]) // 2),
                int(target["y"]) + 8,
                "left",
                False,
            )
            time.sleep(0.3)
            screen.type_text(args.end_cmd)
            time.sleep(0.2)
            screen.press("return")
            time.sleep(1.8)
            after_wins = shell_wins(screen.ui_tree())
            window_gone = len(after_wins) < len(wins)
        finally:
            screen.close()
        time.sleep(1.0)
        after = free_bytes()
        delta = after - before
        row = {
            "rep": rep,
            "free_before": before,
            "free_after": after,
            "delta": delta,
            "window_gone": window_gone,
            "matches_apollo_quantum": within_slack(
                delta, APOLLOOS_NEWSHELL_ENDSHELL_QUANTUM_BYTES
            ),
            "near_zero": near_zero(delta),
        }
        results.append(row)
        print(
            f"r{rep} delta={delta} window_gone={window_gone} "
            f"apollo_match={row['matches_apollo_quantum']} near_zero={row['near_zero']}"
        )

    payload = {
        "target": args.target,
        "open_cmd": args.open_cmd,
        "end_cmd": args.end_cmd,
        "expected_apollo_quantum": APOLLOOS_NEWSHELL_ENDSHELL_QUANTUM_BYTES,
        "reclaim_slack_bytes": RECLAIM_SLACK_BYTES,
        "results": results,
    }
    print(json.dumps({"deltas": [r["delta"] for r in results]}, indent=2))
    if args.json_out:
        args.json_out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
