#!/usr/bin/env python3
"""Upload and run the standalone ScrollRaster reproducer.

Physical ApolloOS uses ADR-0012 Shell-route (dedicated ATEST-FW Shell).
Disposable AmigaOS 3.1 uses amigentd EXEC into an authorised RAM: scratch.

Oracle preserved: Autodocs ScrollRaster (+dx left, +dy up; vacate=BPen;
exterior outside scroll rect unchanged). ReadPixel + planar bits.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

STAGING = "RAM:atest-scroll"
REPORT = f"{STAGING}/report.txt"
BIN_NAME = "scrollraster_repro"
EXEC_SCRATCH = "RAM:atest-scroll-exec"
FRAMEWORK_SHELL_TITLE = "ATEST-FW"


def _amigent_src() -> Path:
    env = os.environ.get("AMIGENT_SRC")
    if env:
        return Path(env)
    return Path("/tmp/amigent-areac-c-req3/src")


def _connect_params(target: str) -> tuple[str, int, str, str | None, Path]:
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
        binary = ROOT / "native/scrollraster-repro/out/scrollraster_repro_68020"
        return "127.0.0.1", 16801, key, None, binary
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
    binary = ROOT / "native/scrollraster-repro/out/scrollraster_repro"
    return host, 6801, key, roster, binary


def _parse_report(text: str) -> dict:
    cases: list[dict] = []
    current: dict | None = None
    summary: dict = {}
    for raw in text.splitlines():
        line = raw.rstrip()
        if line.startswith("CASE "):
            if current:
                cases.append(current)
            current = {"header": line, "verdict": None, "lines": [line]}
        elif current is not None:
            current["lines"].append(line)
            if line.strip().startswith("VERDICT="):
                current["verdict"] = line.strip().split("=", 1)[1]
        if line.startswith("SUMMARY "):
            summary["raw"] = line
            summary["pass"] = "ATEST_SCROLL_PASS" in line
            if current:
                cases.append(current)
                current = None
    if current:
        cases.append(current)
    fails = [c for c in cases if c.get("verdict") == "FAIL"]
    passes = [c for c in cases if c.get("verdict") == "PASS"]
    return {
        "summary": summary,
        "cases": cases,
        "pass_count": len(passes),
        "fail_count": len(fails),
        "offscreen_failures": [
            c for c in fails if "offscreen" in c.get("header", "")
        ],
        "window_failures": [
            c for c in fails if "window" in c.get("header", "")
        ],
    }


def _rm_tree(ch, path: str) -> None:
    try:
        entries = ch.list_dir(path, recursive=False)
    except Exception:
        try:
            ch.delete(path)
        except Exception:
            pass
        return
    names = []
    if isinstance(entries, list):
        for item in entries:
            if isinstance(item, dict) and "name" in item:
                names.append(str(item["name"]))
            else:
                names.append(str(item))
    for n in names:
        child = f"{path}/{n}"
        _rm_tree(ch, child)
    try:
        ch.delete(path)
    except Exception:
        pass


def _run_via_exec(ch, remote_bin: str):
    os.environ["AMIGENT_EXEC_VOLATILE_OK"] = "1"
    try:
        ch.makedir(EXEC_SCRATCH)
    except Exception:
        pass
    result = ch.exec(remote_bin, scratch=EXEC_SCRATCH, timeout=120.0)
    rc = getattr(result, "rc", None)
    if rc is None and isinstance(result, dict):
        rc = result.get("rc")
    return rc, "exec"


def _run_via_shell(ch, Amigentd, screentext, host: str, port: int, key: str,
                   roster: str | None, remote_bin: str):
    """ADR-0012: type command into dedicated ATEST-FW Shell."""
    screen = Amigentd(roster or host, port, timeout=60, key=key)
    screen.connect()
    try:
        tree = screen.ui_tree()
        wins = tree if isinstance(tree, list) else []
        for w in wins:
            if not isinstance(w, dict):
                continue
            if str(w.get("title", "")) == FRAMEWORK_SHELL_TITLE:
                screen.click(
                    int(w["x"]) + max(40, int(w["w"]) // 2),
                    int(w["y"]) + 8,
                    "left",
                    False,
                )
                time.sleep(0.25)
                break
        def type_verified(cmd: str) -> None:
            for _ in range(24):
                screen.press("backspace")
            time.sleep(0.05)
            screen.type_text(cmd)
            time.sleep(0.35)
            shown = screentext.render(
                screentext.parse(ch.screen_text()), "", "", None, False
            )
            if cmd not in shown and cmd.split("/")[-1] not in shown:
                raise RuntimeError(
                    f"Shell command not observed before Return: {cmd!r}"
                )
            screen.press("return")
            time.sleep(0.6)

        type_verified(f"C:Protect {remote_bin} +e")
        type_verified(remote_bin)
        for _ in range(50):
            time.sleep(0.4)
            try:
                if ch.stat(REPORT):
                    break
            except Exception:
                pass
    finally:
        try:
            screen.close()
        except Exception:
            pass
    return None, "shell"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=("physical", "disposable"), required=True)
    parser.add_argument(
        "--route",
        choices=("auto", "shell", "exec"),
        default="auto",
        help="auto: shell on physical, exec on disposable",
    )
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    host, port, key, roster, binary = _connect_params(args.target)
    if not binary.is_file():
        print(f"missing binary: {binary}", file=sys.stderr)
        return 2

    route = args.route
    if route == "auto":
        # Physical ApolloOS amigentd has no exec_scratch — ADR-0012 Shell-route.
        # Disposable may use EXEC when the daemon advertises exec_scratch.
        route = "shell" if args.target == "physical" else "exec"

    os.environ.setdefault("AMIGENT_TESTING", "1")
    os.environ.setdefault("AMIGENT_REQUIRE_TLS", "1" if args.target == "physical" else "0")
    os.environ.setdefault("AMIGENT_TLS", "on" if args.target == "physical" else "off")
    os.environ["AMIGENT_KEY"] = key
    if roster:
        os.environ.setdefault("AMIGENT_HOST", roster)
    sys.path.insert(0, str(_amigent_src()))

    from amigent import safety, screentext
    from amigent.amigentd import Amigentd
    from amigent.channel import AmigaChannel

    def channel() -> AmigaChannel:
        if roster:
            return AmigaChannel(roster, port, timeout=60, key=key, address=host)
        # disposable often needs address=host with host as roster identity
        return AmigaChannel(host, port, timeout=60, key=key, address=host)

    data = binary.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    route_used = route
    process_rc = None
    report = ""
    err = None
    ch = None
    try:
        last_exc: Exception | None = None
        for attempt in range(8):
            safety.resume(host)
            time.sleep(0.6 + 0.2 * attempt)
            try:
                ch = channel()
                ch.connect()
                last_exc = None
                break
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                try:
                    if ch:
                        ch.close()
                except Exception:
                    pass
                ch = None
        if ch is None:
            raise RuntimeError(f"connect failed after resumes: {last_exc!r}")

        _rm_tree(ch, STAGING)
        try:
            ch.makedir(STAGING)
        except Exception:
            pass
        remote_bin = f"{STAGING}/{BIN_NAME}"
        ch.write_file(remote_bin, data)

        if route == "shell":
            process_rc, route_used = _run_via_shell(
                ch, Amigentd, screentext, host, port, key, roster, remote_bin
            )
        else:
            process_rc, route_used = _run_via_exec(ch, remote_bin)

        try:
            raw = ch.read_file(REPORT)
            report = (
                raw.decode("latin-1", errors="replace")
                if isinstance(raw, (bytes, bytearray))
                else str(raw)
            )
        except Exception as exc:
            report = f"READ_FAIL: {exc!r}"

        _rm_tree(ch, STAGING)
        _rm_tree(ch, EXEC_SCRATCH)
    except Exception as exc:  # noqa: BLE001
        err = repr(exc)
        report = report or f"RUN_FAIL: {exc!r}"
    finally:
        try:
            ch.close()
        except Exception:
            pass

    parsed = _parse_report(report) if not report.startswith(("READ_FAIL", "RUN_FAIL")) else {}
    payload = {
        "target": args.target,
        "host": host,
        "port": port,
        "route": route_used,
        "binary": str(binary),
        "binary_sha256": digest,
        "process_rc": process_rc,
        "error": err,
        "report": report,
        "parsed": parsed,
        "finished_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    out = args.json_out
    if out is None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        out = ROOT / (
            ".atestframework/host-state/physical-enablement/"
            f"scrollraster-repro/{args.target}_{stamp}.json"
        )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    # Also write a sanitised fixture-friendly copy of the report text
    report_path = out.with_suffix(".report.txt")
    report_path.write_text(report, encoding="utf-8")

    print(
        json.dumps(
            {
                "target": args.target,
                "route": route_used,
                "process_rc": process_rc,
                "error": err,
                "pass_count": parsed.get("pass_count"),
                "fail_count": parsed.get("fail_count"),
                "summary": parsed.get("summary"),
                "offscreen_fail_n": len(parsed.get("offscreen_failures") or []),
                "window_fail_n": len(parsed.get("window_failures") or []),
                "json_out": str(out),
            },
            indent=2,
        )
    )
    if err or report.startswith(("READ_FAIL", "RUN_FAIL")):
        return 3
    return 0 if parsed.get("summary", {}).get("pass") else 1


if __name__ == "__main__":
    raise SystemExit(main())
