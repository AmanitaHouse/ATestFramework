#!/usr/bin/env python3
"""Empirical reclaim differentials on genuine disposable AmigaOS WinUAE.

Preserves each run's report and disposition history. Does not relax reclaim
tolerance or re-run to synthesise PASS.

Phases:
  1. Session ownership verification (identity/ctime/config/endpoint)
  2. Idle + observation-only overhead
  3. RAM fixture create/delete
  4. Shell startup/termination (NewShell/EndShell)
  5. Echo within an established Shell
  6. Complete lifecycle execute/cleanup (corrected observation mechanism)

Bounds: no ApolloExplorer, no physical ApolloOS, no unrestricted EXEC.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

from disposable_winuae_session import (  # noqa: E402
    EXPECTED_UAE,
    wait_for_owned_session,
    verify_session_ownership,
)

PHYS_EN = ROOT / ".atestframework" / "host-state" / "physical-enablement"
WINUAE_SCRIPT = PHYS_EN / "_relaunch_winuae_shellroute.ps1"
HARNESS = PHYS_EN / "disposable-r92-a4000" / "DH1" / "Harness"
DISPOSABLE_KEY = (
    PHYS_EN
    / "disposable-r92-a4000"
    / "evidence"
    / "shell-route-rehearsal"
    / "disposable-shell-route.key"
)
AMIGENT_SRC = Path(os.environ.get("AMIGENT_SRC", str(ROOT.parent / "amigent" / "src")))
EVIDENCE_ROOT = (
    ROOT / ".atestframework" / "host-state" / "disposable-lifecycle-acceptance"
)
RUNS_ROOT = EVIDENCE_ROOT / "investigation-runs"
SESSION_PID_PATH = EVIDENCE_ROOT / "session_winuae.pid"
DISPOSITION_ROOT = EVIDENCE_ROOT / "disposition"
ABSOLUTE_CLAMP = 64


def _utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    print("+", " ".join(cmd), flush=True)
    return subprocess.run(cmd, cwd=str(ROOT), text=True, capture_output=True)


def _read_session_pid() -> int | None:
    if not SESSION_PID_PATH.is_file():
        return None
    try:
        return int(SESSION_PID_PATH.read_text(encoding="ascii").strip())
    except ValueError:
        return None


def _stop_owned(pid: int | None) -> dict:
    quitf = HARNESS / "quit.txt"
    try:
        quitf.write_text("1", encoding="ascii")
        quit_status = "quit_signalled"
    except OSError as exc:
        quit_status = f"quit_write_failed:{exc}"
    if pid is None:
        return {"status": "no_pid", "quit": quit_status}
    deadline = time.monotonic() + 15.0
    while time.monotonic() < deadline:
        check = _run(
            [
                "powershell.exe",
                "-NoProfile",
                "-Command",
                f"if (Get-Process -Id {pid} -ErrorAction SilentlyContinue) "
                f"{{ 'RUNNING' }} else {{ 'GONE' }}",
            ]
        )
        if "GONE" in (check.stdout or ""):
            try:
                SESSION_PID_PATH.unlink()
            except OSError:
                pass
            return {"status": "stopped_cooperative", "pid": pid, "quit": quit_status}
        time.sleep(1.0)
    stop = _run(
        [
            "powershell.exe",
            "-NoProfile",
            "-Command",
            f"Stop-Process -Id {pid} -Force -ErrorAction SilentlyContinue; "
            f"Start-Sleep -Seconds 1; "
            f"if (Get-Process -Id {pid} -ErrorAction SilentlyContinue) "
            f"{{ 'STILL_RUNNING' }} else {{ 'STOPPED' }}",
        ]
    )
    out = (stop.stdout or "").strip()
    if "STOPPED" in out:
        try:
            SESSION_PID_PATH.unlink()
        except OSError:
            pass
    return {"status": out or "force_attempted", "pid": pid, "quit": quit_status}


def _restore_winuae() -> dict:
    ready = HARNESS / "daemon-ready.txt"
    quitf = HARNESS / "quit.txt"
    for p in (ready, quitf):
        try:
            p.unlink()
        except OSError:
            pass
    claimed = _read_session_pid()
    # Verify existing ownership first — do not trust saved PID alone.
    existing = verify_session_ownership(claimed_pid=None)
    if existing.get("status") == "owned":
        # Reuse verified session; update saved PID to verified owner.
        SESSION_PID_PATH.parent.mkdir(parents=True, exist_ok=True)
        SESSION_PID_PATH.write_text(str(existing["verified_pid"]), encoding="ascii")
        return {
            "status": "reused_verified_session",
            "session_ownership": existing,
            "session_pid": existing["verified_pid"],
            "prior_claimed_pid": claimed,
        }
    if claimed is not None:
        _stop_owned(claimed)
    args = [
        "powershell.exe",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(WINUAE_SCRIPT),
        "-OwnedPid",
        "0",
        "-NoMassKill",
    ]
    launched = _run(args)
    if launched.returncode != 0:
        return {
            "status": "launch_failed",
            "returncode": launched.returncode,
            "stdout": launched.stdout,
            "stderr": launched.stderr,
        }
    m = re.search(r"started pid=(\d+)", launched.stdout or "")
    if not m:
        return {
            "status": "launch_pid_missing",
            "stdout": launched.stdout,
            "stderr": launched.stderr,
        }
    pid = int(m.group(1))
    SESSION_PID_PATH.parent.mkdir(parents=True, exist_ok=True)
    SESSION_PID_PATH.write_text(str(pid), encoding="ascii")
    owned = wait_for_owned_session(claimed_pid=pid, timeout=180.0)
    if owned.get("status") != "owned":
        # Accept verified owner if saved PID raced during start.
        owned = wait_for_owned_session(claimed_pid=None, timeout=30.0)
    if owned.get("status") == "owned":
        SESSION_PID_PATH.write_text(str(owned["verified_pid"]), encoding="ascii")
        return {
            "status": "ready",
            "session_pid": owned["verified_pid"],
            "session_ownership": owned,
            "launch_stdout": launched.stdout,
        }
    return {
        "status": "ownership_not_verified",
        "launch_pid": pid,
        "session_ownership": owned,
    }


def _channel_factory(key: str):
    sys.path.insert(0, str(AMIGENT_SRC))
    from amigent import safety
    from amigent.channel import AmigaChannel

    os.environ["AMIGENT_TESTING"] = "1"
    os.environ["AMIGENT_TLS"] = "off"
    os.environ["AMIGENT_HOST"] = "127.0.0.1"
    os.environ["AMIGENT_KEY"] = key

    def open_ch():
        safety.resume("127.0.0.1")
        ch = AmigaChannel(
            "127.0.0.1", 16801, timeout=60.0, key=key, address="127.0.0.1"
        )
        ch.connect()
        return ch

    return open_ch


def _sysinfo_free(open_ch: Callable[[], Any]) -> dict[str, Any]:
    from atestframework.adapt.amigent.resource_measure import snapshot_from_sysinfo

    ch = open_ch()
    try:
        info = ch.sysinfo()
        if not isinstance(info, dict):
            raise RuntimeError("sysinfo not a mapping")
        snap, source = snapshot_from_sysinfo(info)
        return {
            "free_bytes": snap.free_bytes,
            "source": source,
            "total_free": info.get("total_free"),
            "chip_free": info.get("chip_free"),
            "fast_free": info.get("fast_free"),
            "observed_at": _utc(),
        }
    finally:
        try:
            ch.close()
        except Exception:  # noqa: BLE001
            pass


def _delta(before: dict, after: dict) -> dict[str, Any]:
    b = int(before["free_bytes"])
    a = int(after["free_bytes"])
    d = a - b
    return {
        "before_free_bytes": b,
        "after_free_bytes": a,
        "delta_free_bytes": d,
        "abs_delta": abs(d),
        "within_framework_clamp_64": abs(d) <= ABSOLUTE_CLAMP,
        "classification_hint": (
            "transient_or_noise"
            if abs(d) <= ABSOLUTE_CLAMP
            else (
                "retained_or_unreclaimed"
                if d < 0
                else "free_bytes_increased"
            )
        ),
    }


def phase_idle_and_observation(open_ch: Callable[[], Any]) -> dict[str, Any]:
    samples = []
    for i in range(5):
        samples.append(_sysinfo_free(open_ch))
        time.sleep(1.0)
    frees = [int(s["free_bytes"]) for s in samples]
    idle = {
        "samples": samples,
        "min": min(frees),
        "max": max(frees),
        "span": max(frees) - min(frees),
        "mean": sum(frees) / len(frees),
    }
    before = _sysinfo_free(open_ch)
    # Observation-only: list + tasks + screen_text (no mutations).
    ch = open_ch()
    obs: dict[str, Any] = {"ops": []}
    try:
        listing = ch.list_dir("RAM:", recursive=False)
        obs["ops"].append({"op": "list_dir", "path": "RAM:", "ok": True})
        tasks = ch.tasks()
        obs["ops"].append({"op": "tasks", "count": len(tasks) if isinstance(tasks, list) else None})
        try:
            st = ch.screen_text()
            obs["ops"].append(
                {
                    "op": "screen_text",
                    "ok": True,
                    "excerpt_len": len(str(st) or ""),
                }
            )
        except Exception as exc:  # noqa: BLE001
            obs["ops"].append({"op": "screen_text", "ok": False, "error": str(exc)})
    finally:
        ch.close()
    after = _sysinfo_free(open_ch)
    return {
        "idle": idle,
        "observation_only": {
            **obs,
            **_delta(before, after),
            "before": before,
            "after": after,
        },
    }


def phase_ram_fixture(open_ch: Callable[[], Any]) -> dict[str, Any]:
    path = "RAM:atest/reclaim-probe/"
    marker = path + "probe-marker"
    payload = b"ATF-RECLAIM-PROBE\n" * 64
    before = _sysinfo_free(open_ch)
    ch = open_ch()
    try:
        try:
            ch.makedir("RAM:atest")
        except Exception:  # noqa: BLE001
            pass
        ch.makedir(path.rstrip("/"))
        ch.write_file(marker, payload, append=False)
        mid = None
    finally:
        ch.close()
    after_create = _sysinfo_free(open_ch)
    ch = open_ch()
    try:
        try:
            ch.delete(marker)
        except Exception as exc:  # noqa: BLE001
            mid = str(exc)
        try:
            ch.delete(path.rstrip("/"))
        except Exception as exc:  # noqa: BLE001
            mid = f"{mid};{exc}" if mid else str(exc)
        # Confirm absence
        try:
            ch.list_dir(path.rstrip("/"), recursive=False)
            presence = "still_listable"
        except Exception as exc:  # noqa: BLE001
            err = str(exc).lower()
            presence = (
                "confirmed_absent"
                if any(t in err for t in ("not found", "no such", "couldn't find"))
                else f"list_failed:{exc}"
            )
    finally:
        ch.close()
    after_delete = _sysinfo_free(open_ch)
    return {
        "path": path,
        "payload_bytes": len(payload),
        "create": _delta(before, after_create),
        "delete_vs_create": _delta(after_create, after_delete),
        "delete_vs_before": _delta(before, after_delete),
        "presence_after_delete": presence,
        "delete_errors": mid,
        "before": before,
        "after_create": after_create,
        "after_delete": after_delete,
    }


def _ui_helpers(key: str):
    """Bind UI helpers for Shell NewShell/EndShell and Echo-in-shell probes."""
    sys.path.insert(0, str(AMIGENT_SRC))
    from amigent import safety, screentext
    from amigent.amigentd import Amigentd
    from amigent.channel import AmigaChannel

    safety.resume("127.0.0.1")

    def channel():
        safety.resume("127.0.0.1")
        ch = AmigaChannel(
            "127.0.0.1", 16801, timeout=60.0, key=key, address="127.0.0.1"
        )
        ch.connect()
        return ch

    def list_dir(path: str):
        ch = channel()
        try:
            return ch.list_dir(path, recursive=False)
        finally:
            ch.close()

    def mkdir(path: str):
        ch = channel()
        try:
            ch.makedir(path)
        finally:
            ch.close()

    def put_bytes(data: bytes, amiga_path: str):
        ch = channel()
        try:
            ch.write_file(amiga_path, data, append=False)
        finally:
            ch.close()

    def delete(path: str):
        ch = channel()
        try:
            ch.delete(path)
        finally:
            ch.close()

    def read_text(path: str) -> str:
        ch = channel()
        try:
            data = ch.read_file(path)
            if isinstance(data, bytes):
                return data.decode("iso-8859-1", errors="replace")
            return str(data)
        finally:
            ch.close()

    def screen_text() -> str:
        ch = channel()
        try:
            return screentext.render(
                screentext.parse(ch.screen_text()), "", "", None, False
            )
        finally:
            ch.close()

    screen = Amigentd("127.0.0.1", 16801, timeout=60, key=key)
    screen.connect()

    def menu_select(path: str) -> str:
        parts = [p.strip().lower() for p in path.split("/") if p.strip()]
        entries = screen.menus()

        def find(kind, prefix, name):
            hits = [
                e
                for e in entries
                if e["kind"] == kind
                and e["path"][: len(prefix)] == prefix
                and e["text"].strip().lower() == name
            ]
            hits = hits or [
                e
                for e in entries
                if e["kind"] == kind
                and e["path"][: len(prefix)] == prefix
                and e["text"].strip().lower().startswith(name)
            ]
            if not hits:
                raise RuntimeError(f"no menu entry {name!r}")
            return hits[0]

        chain = []
        prefix: list = []
        for kind, name in zip(("menu", "item", "sub"), parts):
            entry = find(kind, prefix, name)
            if not entry["enabled"]:
                raise RuntimeError(f"{entry['text']!r} disabled")
            chain.append(entry)
            prefix = entry["path"]
        if len(chain) < 2:
            raise RuntimeError("need menu/item")
        screen.move(*_centre(chain[0]))
        time.sleep(0.05)
        screen.button("right", True)
        time.sleep(0.15)
        for entry in chain[1:]:
            screen.move(*_centre(entry))
            time.sleep(0.15)
        screen.button("right", False)
        return " / ".join(e["text"] for e in chain)

    return {
        "list_dir": list_dir,
        "mkdir": mkdir,
        "put_bytes": put_bytes,
        "delete": delete,
        "read_text": read_text,
        "screen_text": screen_text,
        "screen": screen,
        "ui_tree": screen.ui_tree,
        "type_text": screen.type_text,
        "key": screen.press,
        "menus": screen.menus,
        "menu_select": menu_select,
        "move": screen.move,
        "button": screen.button,
        "click": screen.click,
    }


def _find_shell(tree: Any) -> dict | None:
    if not isinstance(tree, list):
        return None
    windows = [w for w in tree if isinstance(w, dict) and w.get("kind") == "window"]
    for hint in ("shell", "cli", "atest"):
        for w in windows:
            title = str(w.get("title", "")).lower()
            if hint in title and w.get("active"):
                return w
        for w in windows:
            title = str(w.get("title", "")).lower()
            if hint in title:
                return w
    return None


def _centre(entry: dict) -> tuple[int, int]:
    return (
        int(entry["x"]) + max(1, int(entry["w"]) // 2),
        int(entry["y"]) + max(1, int(entry["h"]) // 2),
    )


def _open_newshell_via_execute(helpers: dict[str, Any]) -> dict[str, Any]:
    """Workbench Execute → C:NewShell with verify-before-Return."""
    from atestframework.adapt.amigent.shell_command_delivery import (
        ShellCommandDeliveryError,
    )

    menu_select = helpers.get("menu_select")
    if callable(menu_select):
        menu_select("Workbench/Execute command...")
        time.sleep(0.6)
    else:
        raise ShellCommandDeliveryError("menu_select unavailable for NewShell")
    for _ in range(40):
        helpers["key"]("backspace")
    helpers["type_text"]("C:NewShell")
    time.sleep(0.25)
    shown = helpers["screen_text"]()
    if "C:NewShell" not in shown and "NewShell" not in shown:
        raise ShellCommandDeliveryError(
            "C:NewShell not observed in Execute requester before Return"
        )
    if "NewShellNewShell" in shown.replace(" ", ""):
        raise ShellCommandDeliveryError("concatenated NewShell in Execute requester")
    helpers["key"]("return")
    time.sleep(1.8)
    shell = _find_shell(helpers["ui_tree"]())
    if shell is None:
        raise ShellCommandDeliveryError("C:NewShell did not yield Shell window")
    return {"shell": shell, "screen_excerpt": shown[:400]}


def _tasks_fn(open_ch: Callable[[], Any]) -> Callable[[], list[str]]:
    def tasks() -> list[str]:
        ch = open_ch()
        try:
            rows = ch.tasks()
            return [str(r) for r in (rows or [])]
        finally:
            try:
                ch.close()
            except Exception:  # noqa: BLE001
                pass

    return tasks


def phase_shell_cycle(open_ch: Callable[[], Any], key: str) -> dict[str, Any]:
    """NewShell → EndShell differential with reliable command delivery."""
    from atestframework.adapt.amigent.shell_command_delivery import (
        ShellCommandDeliveryError,
        confirm_shell_terminated,
        deliver_shell_command,
    )

    helpers = _ui_helpers(key)
    screen = helpers["screen"]
    before = _sysinfo_free(open_ch)
    steps: list[dict[str, Any]] = []
    try:
        # Require a clean start: no leftover Shell from prior failed delivery.
        pre = _find_shell(helpers["ui_tree"]())
        steps.append({"step": "pre_shell", "present": pre is not None})
        if pre is not None:
            try:
                deliver_shell_command(
                    command="EndShell",
                    type_text=helpers["type_text"],
                    key=helpers["key"],
                    screen_text=helpers["screen_text"],
                    shell=pre,
                    click=helpers.get("click"),
                    settle_after_return=1.0,
                )
                time.sleep(0.5)
            except ShellCommandDeliveryError as exc:
                return {
                    "status": "blocked",
                    "reason": "preexisting_shell_endshell_delivery_failed",
                    "error": str(exc),
                    "before": before,
                    "steps": steps,
                    "infrastructure_failure": True,
                }
            term = confirm_shell_terminated(
                ui_tree=helpers["ui_tree"],
                find_shell=_find_shell,
                tasks=_tasks_fn(open_ch),
            )
            if not term["ok"]:
                return {
                    "status": "blocked",
                    "reason": "preexisting_shell_not_terminated",
                    "termination": term,
                    "before": before,
                    "steps": steps,
                    "infrastructure_failure": True,
                }
            steps.append({"step": "cleared_preexisting_shell", "termination": term})

        opened = _open_newshell_via_execute(helpers)
        shell = opened["shell"]
        steps.append({"step": "newshell", "present": True})
        after_open = _sysinfo_free(open_ch)

        deliver_shell_command(
            command="EndShell",
            type_text=helpers["type_text"],
            key=helpers["key"],
            screen_text=helpers["screen_text"],
            shell=shell,
            click=helpers.get("click"),
            settle_after_return=1.0,
        )
        time.sleep(0.5)
        term = confirm_shell_terminated(
            ui_tree=helpers["ui_tree"],
            find_shell=_find_shell,
            tasks=_tasks_fn(open_ch),
        )
        steps.append({"step": "endshell", "termination": term})
        after_close = _sysinfo_free(open_ch)
        if not term["ok"]:
            return {
                "status": "blocked",
                "reason": "shell_not_terminated_after_endshell",
                "termination": term,
                "open_delta": _delta(before, after_open),
                "close_vs_open": _delta(after_open, after_close),
                "full_cycle": _delta(before, after_close),
                "before": before,
                "after_open": after_open,
                "after_close": after_close,
                "steps": steps,
                "infrastructure_failure": True,
            }
        return {
            "status": "ok",
            "open_delta": _delta(before, after_open),
            "close_vs_open": _delta(after_open, after_close),
            "full_cycle": _delta(before, after_close),
            "before": before,
            "after_open": after_open,
            "after_close": after_close,
            "steps": steps,
            "termination": term,
        }
    except ShellCommandDeliveryError as exc:
        return {
            "status": "blocked",
            "reason": "shell_command_delivery_failed",
            "error": str(exc),
            "before": before,
            "steps": steps,
            "infrastructure_failure": True,
        }
    finally:
        try:
            screen.close()
        except Exception:  # noqa: BLE001
            pass


def phase_echo_in_shell(open_ch: Callable[[], Any], key: str) -> dict[str, Any]:
    """Echo inside an established Shell; typed oracle text is not execution proof."""
    from atestframework.adapt.amigent.shell_command_delivery import (
        ShellCommandDeliveryError,
        confirm_shell_terminated,
        deliver_shell_command,
        oracle_output_line_present,
        typed_command_is_not_execution_evidence,
    )
    from atestframework.amiga_dos_oracle import ORACLE_STDOUT

    helpers = _ui_helpers(key)
    screen = helpers["screen"]
    before = _sysinfo_free(open_ch)
    steps: list[dict[str, Any]] = []
    try:
        if _find_shell(helpers["ui_tree"]()) is not None:
            return {
                "status": "blocked",
                "reason": "shell_still_present_from_prior_phase",
                "before": before,
                "infrastructure_failure": True,
            }
        opened = _open_newshell_via_execute(helpers)
        shell = opened["shell"]
        steps.append({"step": "opened_shell_for_echo", "present": True})
        after_shell = _sysinfo_free(open_ch)

        # Confirm Echo by independent file capture — not by OCR of typed text.
        # AmigaDOS: Echo [>][file] {text}. Typed-command visibility of the oracle
        # token is explicitly insufficient.
        out_path = "RAM:atest/echo-inv-out"
        try:
            helpers["mkdir"]("RAM:atest")
        except Exception:  # noqa: BLE001
            pass
        try:
            helpers["delete"](out_path)
        except Exception:  # noqa: BLE001
            pass
        echo_cmd = f"C:Echo >{out_path} {ORACLE_STDOUT}"
        delivery = deliver_shell_command(
            command=echo_cmd,
            type_text=helpers["type_text"],
            key=helpers["key"],
            screen_text=helpers["screen_text"],
            shell=shell,
            click=helpers.get("click"),
            settle_after_return=1.0,
        )
        after_echo = _sysinfo_free(open_ch)
        text_after = helpers["screen_text"]()
        typed_only = typed_command_is_not_execution_evidence(
            delivery.screen_before_return, echo_cmd, ORACLE_STDOUT
        )
        output_line = oracle_output_line_present(text_after, ORACLE_STDOUT)
        captured = ""
        capture_ok = False
        capture_detail = ""
        try:
            captured = helpers["read_text"](out_path)
            from atestframework.amiga_dos_oracle import evaluate_oracle_capture

            capture_ok, capture_detail = evaluate_oracle_capture(captured, 0)
        except Exception as exc:  # noqa: BLE001
            capture_detail = f"read_failed:{exc}"
        steps.append(
            {
                "step": "echo",
                "command": echo_cmd,
                "delivery_ok": True,
                "typed_command_only_before_return": typed_only,
                "standalone_oracle_output_line": output_line,
                "file_capture_ok": capture_ok,
                "file_capture_detail": capture_detail,
                "note": (
                    "execution confirmed by file capture; "
                    "screen token in typed command is not evidence"
                ),
            }
        )
        if not capture_ok:
            return {
                "status": "blocked",
                "reason": "echo_execution_not_confirmed",
                "detail": (
                    f"file capture failed ({capture_detail}); "
                    "typed-command visibility is not execution evidence"
                ),
                "shell_establish": _delta(before, after_shell),
                "echo_in_shell": _delta(after_shell, after_echo),
                "before": before,
                "after_shell": after_shell,
                "after_echo": after_echo,
                "steps": steps,
                "infrastructure_failure": True,
            }
        try:
            helpers["delete"](out_path)
        except Exception:  # noqa: BLE001
            pass

        shell = _find_shell(helpers["ui_tree"]())
        deliver_shell_command(
            command="EndShell",
            type_text=helpers["type_text"],
            key=helpers["key"],
            screen_text=helpers["screen_text"],
            shell=shell,
            click=helpers.get("click"),
            settle_after_return=1.0,
        )
        time.sleep(0.5)
        term = confirm_shell_terminated(
            ui_tree=helpers["ui_tree"],
            find_shell=_find_shell,
            tasks=_tasks_fn(open_ch),
        )
        after_close = _sysinfo_free(open_ch)
        if not term["ok"]:
            return {
                "status": "blocked",
                "reason": "shell_not_terminated_after_echo",
                "termination": term,
                "shell_establish": _delta(before, after_shell),
                "echo_in_shell": _delta(after_shell, after_echo),
                "close_after_echo": _delta(after_echo, after_close),
                "full": _delta(before, after_close),
                "steps": steps,
                "infrastructure_failure": True,
            }
        return {
            "status": "ok",
            "shell_establish": _delta(before, after_shell),
            "echo_in_shell": _delta(after_shell, after_echo),
            "close_after_echo": _delta(after_echo, after_close),
            "full": _delta(before, after_close),
            "termination": term,
            "before": before,
            "after_shell": after_shell,
            "after_echo": after_echo,
            "after_close": after_close,
            "steps": steps,
        }
    except ShellCommandDeliveryError as exc:
        return {
            "status": "blocked",
            "reason": "shell_command_delivery_failed",
            "error": str(exc),
            "before": before,
            "steps": steps,
            "infrastructure_failure": True,
        }
    finally:
        try:
            screen.close()
        except Exception:  # noqa: BLE001
            pass


def phase_lifecycle(key: str, ownership: dict) -> dict[str, Any]:
    """One corrected lifecycle demonstration — no reclaim clamp relaxation."""
    from atestframework.adapt.amigent.disposable_endpoint import DISPOSABLE_MACHINE_ID
    from atestframework.adapt.amigent.disposable_lifecycle_adapter import (
        DISPOSABLE_LIFECYCLE_SESSION_PATH,
        DisposableLifecycleAdapter,
    )
    from atestframework.disposition.store import DispositionStore, TargetDisposition
    from atestframework.lifecycle.application_lifecycle import (
        ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
        seal_lifecycle_objective_authorisation,
    )
    from atestframework.lifecycle.durable_artefacts import DurableRetainedArtefactStore
    from atestframework.lifecycle.runner import LifecycleRunner
    from atestframework.model.load import load_test_definition
    from atestframework.results.types import (
        CleanupDisposition,
        FunctionalVerdict,
        InfrastructureOutcome,
    )

    assert ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES == 64
    run_tag = str(uuid.uuid4())
    artefact_root = EVIDENCE_ROOT / "artefacts"
    # Preserve e0186352 TAINTED history under DISPOSITION_ROOT — never delete it.
    # Mechanism-demo runs use a sibling store so recovery does not erase that record.
    demo_disp = EVIDENCE_ROOT / "disposition-investigation"
    demo_disp.mkdir(parents=True, exist_ok=True)
    DISPOSITION_ROOT.mkdir(parents=True, exist_ok=True)
    adapter = DisposableLifecycleAdapter(
        host="127.0.0.1",
        port=16801,
        roster="127.0.0.1",
        key=key,
        amigent_src=AMIGENT_SRC,
        objective_authorised=True,
        require_tls=False,
        durable_artefact_root=artefact_root,
        expected_machine_id=DISPOSABLE_MACHINE_ID,
    )
    defn = load_test_definition(
        {
            "id": "lifecycle.disposable.minimal",
            "description": (
                "disposable WinUAE Echo observation-mechanism demonstration "
                "(not long-running application lifecycle proof)"
            ),
            "environment": "workbench",
            "required_capabilities": [
                "lifecycle.application",
                "obs.amiga_dos_command",
                "sim.baseline",
                "sim.cleanup",
                "sim.filesystem",
            ],
            "safety": {"write_scope": "ram_volatile"},
            "resources": {"min_free_bytes": 100, "max_scratch_bytes": 65536},
            "prepare": [{"op": "mkdir", "path": DISPOSABLE_LIFECYCLE_SESSION_PATH}],
            "execute": [{"op": "observe_application_lifecycle"}],
            "assertions": [{"kind": "output_equals", "value": "ATEST_ORACLE_OK"}],
            "evidence": [
                {"kind": "stdout"},
                {"kind": "application_lifecycle"},
                {"kind": "baseline"},
            ],
            "cleanup": [{"op": "rmdir", "path": DISPOSABLE_LIFECYCLE_SESSION_PATH}],
            "cleanup_verify": [
                {"kind": "path_absent", "path": DISPOSABLE_LIFECYCLE_SESSION_PATH},
            ],
        }
    )
    auth = seal_lifecycle_objective_authorisation(
        objective_id="objective.lifecycle.disposable",
        target_id=DISPOSABLE_MACHINE_ID,
        session_id="session.lifecycle.disposable.investigation",
        test_id=defn.id,
        permitted_prepare=[
            {"op": op.op, "args": dict(op.args)} for op in defn.prepare
        ],
        permitted_execute=[
            {"op": op.op, "args": dict(op.args)} for op in defn.execute
        ],
        permitted_cleanup=[
            {"op": op.op, "args": dict(op.args)} for op in defn.cleanup
        ],
        fictional=False,
        max_reclaim_tolerance_bytes=64,
    )
    preserved = DispositionStore(DISPOSITION_ROOT)
    preserved_rec = preserved.load_target(DISPOSABLE_MACHINE_ID)
    store = DispositionStore(demo_disp)
    prior = store.load_target(DISPOSABLE_MACHINE_ID)
    runner = LifecycleRunner(
        store, adapter, target_id=DISPOSABLE_MACHINE_ID, machine_id=DISPOSABLE_MACHINE_ID
    )
    result = runner.run(defn, lifecycle_authorisation=auth)
    post: dict[str, Any] = {}
    durable_dir = artefact_root / result.run_id
    try:
        reloaded = DurableRetainedArtefactStore.load(durable_dir)
        arts = []
        for aid, record in reloaded._records.items():
            issues = reloaded.verify(
                artefact_id=aid,
                expected_digest=record.content_digest,
                domain=record.domain,
            )
            arts.append(
                {
                    "artefact_id": aid,
                    "domain": record.domain,
                    "digest": record.content_digest,
                    "issues": issues,
                }
            )
        post = {
            "status": "ok" if all(not a["issues"] for a in arts) else "failed",
            "artefact_count": len(arts),
            "artefacts": arts,
        }
    except Exception as exc:  # noqa: BLE001
        post = {"status": "failed", "error": str(exc)}
    after = store.load_target(DISPOSABLE_MACHINE_ID)
    success = (
        result.functional == FunctionalVerdict.PASS
        and result.infrastructure == InfrastructureOutcome.COMPLETED
        and result.cleanup == CleanupDisposition.CLEAN
        and not result.tainted
        and after.disposition == TargetDisposition.CLEAN
        and post.get("status") == "ok"
    )
    return {
        "investigation_tag": run_tag,
        "run_id": result.run_id,
        "functional": result.functional.value,
        "infrastructure": result.infrastructure.value,
        "cleanup": result.cleanup.value,
        "tainted": result.tainted,
        "taint_reason": result.taint_reason,
        "messages": list(result.messages),
        "reclaim_delta_bytes": getattr(adapter, "last_reclaim_delta_bytes", None),
        "framework_clamp_bytes": 64,
        "accepted_lifecycle_pass": False,
        "mechanism_demo_success": success,
        "prior_disposition": prior.disposition.value,
        "disposition": after.disposition.value,
        "preserved_main_disposition": preserved_rec.disposition.value,
        "preserved_main_disposition_reason": preserved_rec.reason,
        "disposition_store_demo": str(demo_disp),
        "disposition_store_preserved": str(DISPOSITION_ROOT),
        "post_runner_artefact_retrieval": post,
        "session_ownership_at_start": {
            "verified_pid": ownership.get("verified_pid"),
            "verified_start_time": ownership.get("verified_start_time"),
        },
        "notes": (
            "Echo Shell-route is an observation-mechanism demonstration; "
            "not long-running application lifecycle proof. "
            "Reclaim clamp not relaxed. "
            "Main disposition TAINTED from e0186352 preserved separately."
        ),
    }


def _classify(report: dict[str, Any]) -> dict[str, Any]:
    """Separate transient, retained infrastructure, and unreclaimed."""
    idle_span = int(report.get("idle_observation", {}).get("idle", {}).get("span") or 0)
    obs = report.get("idle_observation", {}).get("observation_only", {})
    ram = report.get("ram_fixture", {})
    shell = report.get("shell_cycle", {})
    echo = report.get("echo_in_shell", {})
    life = report.get("lifecycle", {})

    transient = []
    retained = []
    unreclaimed = []

    if idle_span <= ABSOLUTE_CLAMP:
        transient.append({"kind": "idle_span", "bytes": idle_span})
    else:
        retained.append({"kind": "idle_span_exceeds_clamp", "bytes": idle_span})

    obs_abs = int(obs.get("abs_delta") or 0)
    if obs_abs <= ABSOLUTE_CLAMP:
        transient.append({"kind": "observation_only", "bytes": obs_abs})
    else:
        retained.append({"kind": "observation_channel_overhead", "bytes": obs.get("delta_free_bytes")})

    ram_full = ram.get("delete_vs_before", {})
    if ram.get("presence_after_delete") == "confirmed_absent":
        abs_d = int(ram_full.get("abs_delta") or 0)
        if abs_d <= ABSOLUTE_CLAMP:
            transient.append(
                {
                    "kind": "ram_fixture_fully_reclaimed",
                    "bytes": ram_full.get("delta_free_bytes"),
                }
            )
        elif abs_d <= 256:
            retained.append(
                {
                    "kind": "ram_fixture_allocator_residual",
                    "bytes": ram_full.get("delta_free_bytes"),
                    "note": (
                        "path confirmed absent; small free_bytes residual "
                        "treated as allocator/measurement noise, not missing files"
                    ),
                }
            )
        else:
            unreclaimed.append(
                {
                    "kind": "ram_fixture_bytes_not_restored",
                    "bytes": ram_full.get("delta_free_bytes"),
                    "note": "path confirmed absent but free_bytes not restored",
                }
            )
    else:
        unreclaimed.append(
            {
                "kind": "ram_fixture_presence",
                "presence": ram.get("presence_after_delete"),
            }
        )

    shell_open = shell.get("open_delta", {})
    shell_close = shell.get("close_vs_open", {})
    if shell.get("status") == "ok":
        # Prefer open/close legs: full_cycle can include preexisting-Shell cleanup.
        if int(shell_close.get("delta_free_bytes") or 0) > ABSOLUTE_CLAMP:
            retained.append(
                {
                    "kind": "shell_close_released_bytes",
                    "bytes": shell_close.get("delta_free_bytes"),
                    "note": "free_bytes increased on EndShell (infrastructure release)",
                }
            )
        open_d = int(shell_open.get("delta_free_bytes") or 0)
        if open_d < -512:
            retained.append(
                {
                    "kind": "newshell_open_cost",
                    "bytes": open_d,
                    "note": "Shell open allocation (expected while window exists)",
                }
            )
        # Net loss only if close did not restore relative to open baseline.
        net = int(shell_open.get("delta_free_bytes") or 0) + int(
            shell_close.get("delta_free_bytes") or 0
        )
        if net < -512:
            unreclaimed.append(
                {
                    "kind": "newshell_endshell_net_loss",
                    "bytes": net,
                }
            )
        elif abs(net) <= 512:
            transient.append(
                {
                    "kind": "newshell_endshell_net",
                    "bytes": net,
                    "note": "net within AmigaOS 3.1 NewShell reference ≤512",
                }
            )

    echo_full = echo.get("full", {})
    if echo.get("status") in {"ok", "echo_text_uncertain"}:
        # Separate shell establish vs echo vs close.
        se = echo.get("shell_establish", {})
        ei = echo.get("echo_in_shell", {})
        cl = echo.get("close_after_echo", {})
        if int(ei.get("abs_delta") or 0) <= ABSOLUTE_CLAMP:
            transient.append(
                {
                    "kind": "echo_in_established_shell",
                    "bytes": ei.get("delta_free_bytes"),
                }
            )
        elif int(ei.get("abs_delta") or 0) <= 256:
            retained.append(
                {
                    "kind": "echo_in_shell_small_residual",
                    "bytes": ei.get("delta_free_bytes"),
                    "note": "small delta while Shell open; not lifecycle reclaim",
                }
            )
        else:
            unreclaimed.append(
                {
                    "kind": "echo_in_shell_delta",
                    "bytes": ei.get("delta_free_bytes"),
                }
            )
        if int(se.get("abs_delta") or 0) > 512:
            retained.append(
                {
                    "kind": "shell_infrastructure_while_open",
                    "bytes": se.get("delta_free_bytes"),
                }
            )
        # Closing Shell often *releases* tens of KB (free_bytes increases) —
        # that is retained infrastructure state being freed, not unreclaimed loss.
        if int(cl.get("delta_free_bytes") or 0) > ABSOLUTE_CLAMP:
            retained.append(
                {
                    "kind": "shell_close_released_bytes",
                    "bytes": cl.get("delta_free_bytes"),
                    "note": "free_bytes increased on EndShell (infrastructure release)",
                }
            )
        elif int(echo_full.get("delta_free_bytes") or 0) < -512:
            unreclaimed.append(
                {
                    "kind": "shell_plus_echo_cycle_net_loss",
                    "bytes": echo_full.get("delta_free_bytes"),
                }
            )

    life_delta = life.get("reclaim_delta_bytes")
    if life_delta is not None:
        if int(life_delta) <= ABSOLUTE_CLAMP:
            transient.append({"kind": "lifecycle_reclaim", "bytes": life_delta})
        else:
            unreclaimed.append(
                {
                    "kind": "lifecycle_reclaim_exceeds_clamp",
                    "bytes": life_delta,
                    "clamp": ABSOLUTE_CLAMP,
                    "mechanism_demo_success": life.get("mechanism_demo_success"),
                    "functional": life.get("functional"),
                    "taint_reason": life.get("taint_reason"),
                }
            )

    return {
        "transient_allocation_or_noise": transient,
        "retained_infrastructure_state": retained,
        "genuinely_unreclaimed_or_unexplained": unreclaimed,
        "framework_clamp_bytes": ABSOLUTE_CLAMP,
        "clamp_relaxed": False,
    }


def main() -> int:
    RUNS_ROOT.mkdir(parents=True, exist_ok=True)
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    report_path = RUNS_ROOT / f"reclaim-investigation-{run_id}.json"
    report: dict[str, Any] = {
        "investigation_id": run_id,
        "objective_id": "GENUINE_DISPOSABLE_LIFECYCLE_OBSERVATION",
        "started_at": _utc(),
        "expected_uae": str(EXPECTED_UAE),
        "framework_clamp_bytes": ABSOLUTE_CLAMP,
        "clamp_relaxed": False,
        "prior_provisional_run": "d21072d1-9b6c-4df1-963a-ba6a452b2efb",
        "evidence_quality_commit": "ff29403",
    }

    if not DISPOSABLE_KEY.is_file():
        report["status"] = "BLOCKED"
        report["reason"] = f"missing key: {DISPOSABLE_KEY}"
        report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 2
    if not AMIGENT_SRC.is_dir():
        report["status"] = "BLOCKED"
        report["reason"] = f"missing AMIGENT_SRC: {AMIGENT_SRC}"
        report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 2

    restore = _restore_winuae()
    report["winuae_restore"] = {
        "status": restore.get("status"),
        "session_pid": restore.get("session_pid"),
        "ownership_status": (restore.get("session_ownership") or {}).get("status"),
        "verified_pid": (restore.get("session_ownership") or {}).get("verified_pid"),
        "verified_start_time": (restore.get("session_ownership") or {}).get(
            "verified_start_time"
        ),
        "reason": (restore.get("session_ownership") or {}).get("reason"),
    }
    ownership = restore.get("session_ownership") or {}
    if restore.get("status") not in {"ready", "reused_verified_session"}:
        report["status"] = "BLOCKED"
        report["reason"] = "session ownership not verified before contact"
        report["winuae_restore_detail"] = restore
        report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 2

    # Re-verify immediately before contact.
    ownership = verify_session_ownership(claimed_pid=ownership.get("verified_pid"))
    report["pre_contact_ownership"] = {
        "status": ownership.get("status"),
        "verified_pid": ownership.get("verified_pid"),
        "verified_start_time": ownership.get("verified_start_time"),
        "verified_path": ownership.get("verified_path"),
        "uae_config": ownership.get("uae_config"),
        "endpoint": ownership.get("endpoint"),
        "owned_candidates": ownership.get("owned_candidates"),
        "reason": ownership.get("reason"),
        # Omit full command lines from sanitised summary later; keep locally.
        "process_count": len(ownership.get("winuae_processes") or []),
    }
    if ownership.get("status") != "owned":
        report["status"] = "BLOCKED"
        report["reason"] = "pre-contact ownership verification failed"
        report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 2

    key = DISPOSABLE_KEY.read_text(encoding="ascii").strip()
    open_ch = _channel_factory(key)

    def _safe(label: str, fn):
        print(f"phase: {label}", flush=True)
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001
            return {
                "status": "error",
                "error": f"{type(exc).__name__}: {exc}",
                "infrastructure_failure": True,
            }

    def _phase_ok(result: dict[str, Any]) -> bool:
        if not isinstance(result, dict):
            return False
        if result.get("infrastructure_failure"):
            return False
        status = str(result.get("status") or "")
        if status in {"blocked", "error"}:
            return False
        return True

    report["idle_observation"] = _safe(
        "idle + observation-only", lambda: phase_idle_and_observation(open_ch)
    )
    report["ram_fixture"] = _safe("RAM fixture", lambda: phase_ram_fixture(open_ch))
    report["shell_cycle"] = _safe(
        "Shell NewShell/EndShell", lambda: phase_shell_cycle(open_ch, key)
    )
    if not _phase_ok(report["shell_cycle"]):
        report["echo_in_shell"] = {
            "status": "aborted",
            "reason": "preceding_shell_cycle_postcondition_failed",
            "infrastructure_failure": True,
        }
        report["lifecycle"] = {
            "status": "aborted",
            "reason": "preceding_shell_cycle_postcondition_failed",
            "infrastructure_failure": True,
            "accepted_lifecycle_pass": False,
            "mechanism_demo_success": False,
        }
    else:
        report["echo_in_shell"] = _safe(
            "Echo in established Shell", lambda: phase_echo_in_shell(open_ch, key)
        )
        if not _phase_ok(report["echo_in_shell"]):
            report["lifecycle"] = {
                "status": "aborted",
                "reason": "preceding_echo_in_shell_postcondition_failed",
                "infrastructure_failure": True,
                "accepted_lifecycle_pass": False,
                "mechanism_demo_success": False,
            }
        else:
            report["lifecycle"] = _safe(
                "complete lifecycle", lambda: phase_lifecycle(key, ownership)
            )

    report["classification"] = _classify(report)
    report["finished_at"] = _utc()

    life = report["lifecycle"]
    unreclaimed = report["classification"]["genuinely_unreclaimed_or_unexplained"]
    infra_fail = any(
        isinstance(report.get(k), dict) and report[k].get("infrastructure_failure")
        for k in ("shell_cycle", "echo_in_shell", "lifecycle", "idle_observation", "ram_fixture")
    )
    report["preserved_prior_lifecycle_run"] = "e0186352-c5d0-41d6-8fac-dd9729bf9ca2"
    report["preserved_prior_disposition"] = "TAINTED"
    report["memory_tolerance_relaxed"] = False
    report["amigaos_attribution_deferred"] = (
        "360-byte discrepancy not attributed to AmigaOS until command-delivery "
        "infrastructure is reliable"
    )
    if infra_fail:
        report["status"] = "INFRASTRUCTURE_FAILURE"
        report["acceptance"] = "blocked"
        report["blocking_limitation"] = {
            "kind": "test_infrastructure_shell_command_delivery",
            "note": (
                "Operator observed EndShell typed without Return, then concatenated "
                "EndShellEndShell. Dependent phases aborted on failed postconditions."
            ),
            "shell_cycle": report.get("shell_cycle"),
            "echo_in_shell": report.get("echo_in_shell"),
            "lifecycle": {
                "status": life.get("status"),
                "reason": life.get("reason"),
                "functional": life.get("functional"),
                "taint_reason": life.get("taint_reason"),
                "reclaim_delta_bytes": life.get("reclaim_delta_bytes"),
            },
        }
    elif life.get("mechanism_demo_success"):
        life_delta = life.get("reclaim_delta_bytes")
        life_within = life_delta is not None and int(life_delta) <= ABSOLUTE_CLAMP
        if life_within and not unreclaimed:
            report["status"] = "MECHANISM_OK_RECLAIM_WITHIN_CLAMP"
            report["acceptance"] = "eligible_for_operator_review"
            report["investigation_residuals"] = retained
        elif life_within:
            # Lifecycle clamp satisfied; remaining items are investigation residuals.
            report["status"] = "MECHANISM_OK_RECLAIM_WITHIN_CLAMP"
            report["acceptance"] = "eligible_for_operator_review"
            report["investigation_residuals"] = retained + unreclaimed
            report["blocking_limitation"] = None
            report["note"] = (
                "Lifecycle reclaim within clamp; investigation differentials "
                "recorded as residuals — not used to attribute AmigaOS defect"
            )
        else:
            report["status"] = "MECHANISM_OK_RECLAIM_LIMITATION"
            report["acceptance"] = "blocked"
            report["blocking_limitation"] = {
                "lifecycle_reclaim_delta_bytes": life_delta,
                "clamp": ABSOLUTE_CLAMP,
                "other": unreclaimed,
            }
    else:
        report["status"] = "LIMITATION_OBSERVED"
        report["acceptance"] = "blocked"
        report["blocking_limitation"] = {
            "lifecycle": {
                "functional": life.get("functional"),
                "cleanup": life.get("cleanup"),
                "tainted": life.get("tainted"),
                "taint_reason": life.get("taint_reason"),
                "reclaim_delta_bytes": life.get("reclaim_delta_bytes"),
                "messages": life.get("messages"),
            },
            "classification_unreclaimed": unreclaimed,
        }

    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    # Also write a pointer without overwriting prior lifecycle report.
    pointer = EVIDENCE_ROOT / "LATEST_RECLAIM_INVESTIGATION.json"
    pointer.write_text(
        json.dumps({"path": str(report_path), "investigation_id": run_id}, indent=2)
        + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, indent=2))
    # Shutdown only verified owned PID.
    report_shutdown = _stop_owned(int(ownership["verified_pid"]))
    # Append shutdown to saved report.
    report["winuae_shutdown"] = report_shutdown
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0 if report.get("acceptance") == "eligible_for_operator_review" else 1


if __name__ == "__main__":
    raise SystemExit(main())
