#!/usr/bin/env python3
"""Live NewShell/NewCLI reclaim reproducer (ADR-0012 fail-closed).

Oracle: after verified open→end with window absent, |Δ sysinfo.total_free| ≤ 512.
Observed ApolloOS −53208 is diagnostic evidence only — not a pass criterion.

Command text must be observed in screen_text before Return; otherwise halt.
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
    DIAGNOSTIC_APOLLOOS_NEWSHELL_ENDSHELL_BYTES,
    RECLAIM_SLACK_BYTES,
    diagnostic_quantum_match,
    near_zero,
    reclaim_oracle_fail_reason,
    reclaim_oracle_pass,
)


class ReproHalt(RuntimeError):
    """Fail-closed halt — do not continue the cycle."""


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
    parser.add_argument("--target", choices=("disposable", "physical"), required=True)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--open-cmd", default="C:NewShell")
    parser.add_argument("--end-cmd", default="EndShell")
    parser.add_argument("--json-out", type=Path, default=None)
    parser.add_argument(
        "--require-oracle",
        action="store_true",
        help="Exit non-zero if reclaim oracle fails (routine regression)",
    )
    args = parser.parse_args()

    sys.path.insert(0, str(_amigent_src()))
    os.environ.setdefault("AMIGENT_TESTING", "1")

    from amigent import safety, screentext
    from amigent.amigentd import Amigentd
    from amigent.channel import AmigaChannel

    host, port, key, roster = _connect_params(args.target)
    os.environ["AMIGENT_KEY"] = key

    def channel() -> AmigaChannel:
        if roster:
            return AmigaChannel(roster, port, timeout=30, key=key, address=host)
        return AmigaChannel(host, port, timeout=30, key=key, address=host)

    def free_and_sysinfo() -> tuple[int, dict]:
        ch = channel()
        ch.connect()
        try:
            info = dict(ch.sysinfo())
            return int(info["total_free"]), info
        finally:
            ch.close()

    def render_screen(file_ch: AmigaChannel) -> str:
        return screentext.render(
            screentext.parse(file_ch.screen_text()), "", "", None, False
        )

    def shell_wins(tree):
        out = []
        for w in tree if isinstance(tree, list) else []:
            if not isinstance(w, dict) or w.get("kind") != "window":
                continue
            t = str(w.get("title", "")).lower()
            if "shell" in t or "cli" in t or t == "atest":
                out.append(w)
        return out

    def focus_wb(screen) -> None:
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
                return
        raise ReproHalt("Workbench menu strip not available after focus")

    def menu_execute(screen) -> None:
        entries = screen.menus()
        menu = next(
            (
                e
                for e in entries
                if e.get("kind") == "menu"
                and str(e.get("text", "")).lower() == "workbench"
            ),
            None,
        )
        item = next(
            (
                e
                for e in entries
                if e.get("kind") == "item"
                and str(e.get("text", "")).lower().startswith("execute command")
            ),
            None,
        )
        if not menu or not item:
            raise ReproHalt("Workbench/Execute command… menu path missing")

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

    def type_verified(screen, file_ch: AmigaChannel, text: str) -> None:
        """Type command; require complete text in screen_text before Return."""
        for _ in range(30):
            screen.press("backspace")
        time.sleep(0.05)
        screen.type_text(text)
        time.sleep(0.35)
        shown = render_screen(file_ch)
        if text not in shown and text.split()[-1] not in shown:
            raise ReproHalt(
                f"complete command text {text!r} not observed before Return"
            )
        screen.press("return")
        time.sleep(0.5)

    safety.resume(host)
    free0, sysinfo0 = free_and_sysinfo()
    results = []
    halt_reason = None

    for rep in range(1, args.repeats + 1):
        try:
            # No per-iteration safety.resume — fail-closed on connect/ops errors.
            before, _ = free_and_sysinfo()
            screen = Amigentd(
                roster if roster else host, port, timeout=60, key=key
            )
            file_ch = channel()
            screen.connect()
            file_ch.connect()
            try:
                focus_wb(screen)
                titles_before = {
                    str(w.get("title")) for w in shell_wins(screen.ui_tree())
                }
                menu_execute(screen)
                type_verified(screen, file_ch, args.open_cmd)
                time.sleep(1.5)
                wins = shell_wins(screen.ui_tree())
                target = next(
                    (w for w in wins if str(w.get("title")) not in titles_before),
                    None,
                )
                if target is None:
                    target = next(
                        (
                            w
                            for w in wins
                            if str(w.get("title", "")).lower() != "atest"
                        ),
                        None,
                    )
                if target is None:
                    raise ReproHalt("open failed — no new Shell/CLI window")
                screen.click(
                    int(target["x"]) + max(40, int(target["w"]) // 2),
                    int(target["y"]) + 8,
                    "left",
                    False,
                )
                time.sleep(0.3)
                # Active shell: type End* with verify
                screen.type_text(args.end_cmd)
                time.sleep(0.35)
                shown = render_screen(file_ch)
                if args.end_cmd not in shown:
                    raise ReproHalt(
                        f"complete command text {args.end_cmd!r} not observed "
                        "before Return"
                    )
                screen.press("return")
                time.sleep(1.8)
                after_wins = shell_wins(screen.ui_tree())
                window_gone = len(after_wins) < len(wins)
                if not window_gone:
                    raise ReproHalt("Shell/CLI window still present after End")
            finally:
                try:
                    screen.close()
                except Exception:
                    pass
                try:
                    file_ch.close()
                except Exception:
                    pass
            time.sleep(1.0)
            after, _ = free_and_sysinfo()
            delta = after - before
            row = {
                "rep": rep,
                "free_before": before,
                "free_after": after,
                "delta": delta,
                "window_gone": True,
                "process_termination": "unverified",
                "reclaim_oracle_pass": near_zero(delta),
                "diagnostic_quantum_match": within_slack_diag(delta),
            }
            results.append(row)
            print(
                f"r{rep} delta={delta} reclaim_ok={row['reclaim_oracle_pass']} "
                f"diag_quantum={row['diagnostic_quantum_match']}"
            )
        except ReproHalt as halt:
            halt_reason = str(halt)
            print("HALT", halt_reason)
            break

    deltas = [r["delta"] for r in results if isinstance(r.get("delta"), int)]
    oracle_ok = reclaim_oracle_pass(deltas) if deltas else False
    payload = {
        "target": args.target,
        "open_cmd": args.open_cmd,
        "end_cmd": args.end_cmd,
        "oracle": {
            "require_reclaim_within_bytes": RECLAIM_SLACK_BYTES,
            "pass": oracle_ok,
            "fail_reason": reclaim_oracle_fail_reason(deltas),
        },
        "diagnostic": {
            "apolloos_newshell_quantum_bytes": DIAGNOSTIC_APOLLOOS_NEWSHELL_ENDSHELL_BYTES,
            "quantum_match": diagnostic_quantum_match(deltas) if deltas else False,
        },
        "process_termination": "unverified",
        "sysinfo_baseline": {
            k: sysinfo0.get(k)
            for k in (
                "total_free",
                "chip_free",
                "fast_free",
                "kickstart",
                "exec_version",
                "graphics",
                "cpu",
                "os",
                "emu68",
                "bsdsocket",
            )
        },
        "baseline_free": free0,
        "results": results,
        "halt_reason": halt_reason,
    }
    print(json.dumps({"deltas": deltas, "oracle_pass": oracle_ok}, indent=2))
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    if halt_reason:
        return 2
    if args.require_oracle and not oracle_ok:
        return 1
    return 0


def within_slack_diag(delta: int) -> bool:
    return abs(delta - DIAGNOSTIC_APOLLOOS_NEWSHELL_ENDSHELL_BYTES) <= RECLAIM_SLACK_BYTES


if __name__ == "__main__":
    raise SystemExit(main())
