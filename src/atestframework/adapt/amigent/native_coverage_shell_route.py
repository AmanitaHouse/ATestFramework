"""Run ApolloOS native coverage harness via the proven Shell-route.

Stages evidence under ``RAM:atest-apollo-cov/``, executes the harness from
explicit ``RAM:T/`` (ARexx scratch likewise), and keeps ``RAM:atest-run`` as
a session-owned marker only. Host mouse/keyboard actions are
observation-driven. Classic amiga_exec refused. Staging-lock residual is
recorded separately from suite PASS/FAIL.
"""

from __future__ import annotations

import json
import os
import secrets
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from atestframework.apolloos_native_coverage import (
    BATCH_ORDER,
    EXEC_SCRATCH,
    HARNESS_NAME,
    RUN_ROOT,
    STAGING,
    BatchResult,
    CaseResult,
    flatten_cases,
    parse_batch_output,
    parse_process_rc,
    suite_summary,
)

# Dedicated Workbench Shell owned by the framework for routine reuse.
# Intentional residency is recorded separately from normal cleanup.
FRAMEWORK_SHELL_TITLE = "ATEST-FW"
FRAMEWORK_NEWSHELL_CMD = f"C:NewShell CON:0/40/720/180/{FRAMEWORK_SHELL_TITLE}"


@dataclass
class NativeCoverageEvidence:
    steps: list[dict[str, Any]] = field(default_factory=list)
    batches: list[BatchResult] = field(default_factory=list)
    cases: list[CaseResult] = field(default_factory=list)
    outcome: str = "NOT_STARTED"
    reason: str = ""
    suite_passed: bool = False
    output_token: str = ""
    suite_rc: int | None = None  # verdict rc from case oracles
    process_rc: int | None = None  # harness-written process return code
    shell_rc: int | None = None  # Shell $RC after harness command completion
    session_id: str = ""
    owned_paths: list[str] = field(default_factory=list)
    free_bytes_before: int | None = None
    free_bytes_after: int | None = None
    staging_lock: dict[str, Any] = field(default_factory=dict)
    interim_failures: list[dict[str, Any]] = field(default_factory=list)
    cleanup_verified: bool | None = None
    staging_absent_after: bool | None = None
    run_root_absent_after: bool | None = None
    host_actions: list[dict[str, Any]] = field(default_factory=list)
    mem_samples: dict[str, int | None] = field(default_factory=dict)
    lock_diagnosis: list[dict[str, Any]] = field(default_factory=list)
    free_bytes_after_cleanup: int | None = None
    functional_ok: bool | None = None
    normal_cleanup_ok: bool | None = None
    reboot_assisted_required: bool | None = None
    # Intentional framework Shell residency (not part of normal_cleanup_ok).
    shell_residency: dict[str, Any] = field(default_factory=dict)


class NativeCoverageHalt(Exception):
    def __init__(self, outcome: str, reason: str):
        super().__init__(reason)
        self.outcome = outcome
        self.reason = reason


def _entry_names(listing: Any) -> set[str]:
    out: set[str] = set()
    if isinstance(listing, list):
        for item in listing:
            if isinstance(item, dict) and "name" in item:
                out.add(str(item["name"]))
            else:
                out.add(str(item))
    return out


def _find_framework_shell(tree: Any) -> dict | None:
    """Return the dedicated ATEST-FW Shell window if present."""
    if not isinstance(tree, list):
        return None
    needle = FRAMEWORK_SHELL_TITLE.lower()
    windows = [w for w in tree if isinstance(w, dict) and w.get("kind") == "window"]
    for w in windows:
        if needle in str(w.get("title", "")).lower() and w.get("active"):
            return w
    for w in windows:
        if needle in str(w.get("title", "")).lower():
            return w
    return None


def _find_shell(tree: Any, *, prefer_framework: bool = False) -> dict | None:
    if prefer_framework:
        fw = _find_framework_shell(tree)
        if fw is not None:
            return fw
    if not isinstance(tree, list):
        return None
    windows = [w for w in tree if isinstance(w, dict) and w.get("kind") == "window"]
    for w in windows:
        title = str(w.get("title", "")).lower()
        if ("shell" in title or "cli" in title) and w.get("active"):
            return w
    for w in windows:
        title = str(w.get("title", "")).lower()
        if "shell" in title or "cli" in title:
            return w
    return None


def _centre(entry: dict) -> tuple[int, int]:
    return (
        int(entry["x"]) + max(1, int(entry["w"]) // 2),
        int(entry["y"]) + max(1, int(entry["h"]) // 2),
    )


def _find_named_ui(tree: Any, name: str) -> dict | None:
    """Depth-first search for a ui_tree node whose text/title/name matches."""
    needle = name.lower()

    def walk(node: Any) -> dict | None:
        if isinstance(node, dict):
            for key in ("text", "title", "name", "label"):
                val = str(node.get(key, "")).lower()
                if needle in val and node.get("w", 1) and node.get("h", 1):
                    return node
            for child in node.get("children") or node.get("nodes") or []:
                hit = walk(child)
                if hit:
                    return hit
        elif isinstance(node, list):
            for item in node:
                hit = walk(item)
                if hit:
                    return hit
        return None

    return walk(tree)


def _ledger_load(path: Path | None) -> set[str]:
    if path is None or not path.is_file():
        return set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {str(x) for x in data.get("session_ids", [])}
    except Exception:  # noqa: BLE001
        return set()


def _ledger_add(path: Path | None, session_id: str) -> None:
    if path is None:
        return
    ids = _ledger_load(path)
    ids.add(session_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"session_ids": sorted(ids)}, indent=2) + "\n",
        encoding="utf-8",
    )


def run_native_coverage_suite(
    *,
    harness_bytes: bytes,
    list_dir: Callable[[str], Any],
    mkdir: Callable[[str], Any],
    write_file: Callable[[str, bytes], Any],
    delete: Callable[[str], Any],
    ui_tree: Callable[[], Any],
    screen_text: Callable[[], str],
    type_text: Callable[[str], Any],
    key: Callable[[str], Any],
    read_text: Callable[[str], str],
    menus: Callable[[], list] | None = None,
    menu_select: Callable[[str], str] | None = None,
    move: Callable[[int, int], Any] | None = None,
    button: Callable[[str, bool], Any] | None = None,
    click: Callable[..., Any] | None = None,
    drag: Callable[..., Any] | None = None,
    rename: Callable[[str, str], Any] | None = None,
    sample_rgb: Callable[[int, int, int, int], Any] | None = None,
    harness_mode: str = "all",
    session_ledger: Path | None = None,
    free_bytes_before: int | None = None,
    poll_seconds: float = 90.0,
    reuse_shell: bool = False,
) -> NativeCoverageEvidence:
    if os.environ.get("AMIGENT_TESTING") != "1":
        raise NativeCoverageHalt("ENV", "AMIGENT_TESTING=1 required")
    if not harness_bytes:
        raise NativeCoverageHalt("ENV", "harness_bytes empty")

    ev = NativeCoverageEvidence()
    ev.free_bytes_before = free_bytes_before
    drawer = "atest-apollo-cov"
    run_drawer = "atest-run"
    owned: set[str] = set()
    session_id = secrets.token_hex(8)
    ev.session_id = session_id
    host_done: set[str] = set()

    def note(step: str, detail: str = "") -> None:
        ev.steps.append({"step": step, "detail": detail[:800]})

    def _reuse_enabled() -> bool:
        env = os.environ.get("ATEST_REUSE_SHELL", "").strip()
        if env == "0":
            return False
        if env == "1":
            return True
        return bool(reuse_shell)

    def focus_active_shell() -> dict:
        shell = _find_shell(ui_tree(), prefer_framework=_reuse_enabled())
        if shell is None:
            raise NativeCoverageHalt("UNCERTAIN-HALT", "no Shell window for verify")
        if click is not None:
            click(
                int(shell["x"]) + max(40, int(shell["w"]) // 2),
                int(shell["y"]) + 8,
                "left",
                False,
            )
            time.sleep(0.25)
        shell2 = _find_shell(ui_tree(), prefer_framework=_reuse_enabled())
        if shell2 is None:
            raise NativeCoverageHalt("UNCERTAIN-HALT", "Shell lost after focus")
        if not shell2.get("active"):
            raise NativeCoverageHalt(
                "UNCERTAIN-HALT", "intended Shell is not active before typing"
            )
        return shell2

    def shell_line(text: str, *, verify_full: bool = True) -> None:
        """Type full command into the active Shell; require complete text before Return."""
        focus_active_shell()
        type_text(text)
        time.sleep(0.3)
        shown = screen_text()
        needle = text if verify_full else text.split()[0]
        if needle not in shown:
            raise NativeCoverageHalt(
                "UNCERTAIN-HALT",
                f"complete command text {needle!r} not observed in active Shell "
                "before Return",
            )
        key("return")
        time.sleep(0.5)

    def rm_owned_tree(path: str) -> None:
        """Delete only under a positively owned staging path."""
        try:
            names = _entry_names(list_dir(path))
        except Exception as exc:  # noqa: BLE001
            note("rm_list", f"{path} {exc!r}")
            return
        for n in sorted(names):
            child = f"{path}/{n}"
            try:
                nested = _entry_names(list_dir(child))
            except Exception:
                nested = set()
                for _ in range(4):
                    try:
                        delete(child)
                        break
                    except Exception:
                        time.sleep(0.5)
                continue
            if nested:
                rm_owned_tree(child)
            for _ in range(4):
                try:
                    delete(child)
                    break
                except Exception:
                    time.sleep(0.5)

    def _drawer_owned_by_ledger(root: str, contents: set[str]) -> tuple[bool, str]:
        """Ownership from session.owned record + host ledger — not filenames alone.

        Empty leftover drawers are **not** treated as owned: absence of
        ``session.owned`` is a collision (prep must clear empties explicitly).
        """
        if "session.owned" not in contents:
            if not contents:
                return False, "empty leftover without session.owned"
            return False, "missing session.owned record"
        try:
            sid = read_text(f"{root}/session.owned").strip().splitlines()[0].strip()
        except Exception as exc:  # noqa: BLE001
            return False, f"session.owned unreadable: {exc}"
        if not sid:
            return False, "empty session.owned"
        if sid not in _ledger_load(session_ledger):
            return False, f"session_id {sid!r} not in ledger"
        return True, sid

    def _clear_owned_leftover(root: str, ram_name: str) -> None:
        try:
            leftover = _entry_names(list_dir(root))
        except Exception as exc:  # noqa: BLE001
            raise NativeCoverageHalt(
                "COLLISION", f"leftover {root} unreadable: {exc}"
            ) from exc
        ours, why = _drawer_owned_by_ledger(root, leftover)
        if not ours:
            raise NativeCoverageHalt(
                "COLLISION",
                f"leftover {root} not session-owned ({why}); "
                f"contents={sorted(leftover)}",
            )
        note(f"P0_clear_owned_{ram_name}", why)
        owned.add(root)
        try:
            rm_owned_tree(root)
            for _ in range(5):
                try:
                    delete(root)
                    break
                except Exception:
                    time.sleep(0.6)
                    rm_owned_tree(root)
        except Exception as exc:
            raise NativeCoverageHalt(
                "COLLISION", f"could not clear owned leftover {root}: {exc}"
            ) from exc
        owned.discard(root)
        names_now = _entry_names(list_dir("RAM:"))
        if ram_name in names_now:
            raise NativeCoverageHalt(
                "COLLISION", f"owned leftover {root} remains"
            )

    try:
        names = _entry_names(list_dir("RAM:"))
        note("P0_list_ram", f"names={sorted(names)}")
        if drawer in names:
            _clear_owned_leftover(STAGING, drawer)
            names = _entry_names(list_dir("RAM:"))
        if run_drawer in names:
            # Same lock class as staging: resident CurrentDir on RUN_ROOT
            # must not silently migrate the deletability failure.
            _clear_owned_leftover(RUN_ROOT, run_drawer)
            names = _entry_names(list_dir("RAM:"))

        mkdir(STAGING)
        owned.add(STAGING)
        write_file(f"{STAGING}/session.owned", f"{session_id}\n")
        owned.add(f"{STAGING}/session.owned")
        mkdir(RUN_ROOT)
        owned.add(RUN_ROOT)
        write_file(f"{RUN_ROOT}/session.owned", f"{session_id}\n")
        owned.add(f"{RUN_ROOT}/session.owned")
        _ledger_add(session_ledger, session_id)
        ev.owned_paths = sorted(owned)
        note("S1_mkdir_session_drawers", f"session_id={session_id} run={RUN_ROOT}")

        tree0 = ui_tree()
        if isinstance(tree0, list):
            for w in tree0:
                if not isinstance(w, dict) or w.get("kind") != "window":
                    continue
                title = str(w.get("title", "")).lower()
                if "output" in title or "execute" in title:
                    if click is not None:
                        click(
                            int(w["x"]) + 10,
                            int(w["y"]) + 8,
                            "left",
                            False,
                        )
                        time.sleep(0.2)
                    key("lamiga+q")
                    time.sleep(0.4)
                    note("U0_dismiss", title)

        prefer_fw = _reuse_enabled()
        shell = _find_shell(ui_tree(), prefer_framework=prefer_fw)
        note("U0_ui", f"shell={shell} prefer_fw={prefer_fw}")
        if shell is None:
            if menu_select is not None:
                menu_select("Workbench/Execute command...")
                note("U0_menu", "Workbench/Execute command...")
                time.sleep(0.6)
            elif menus is not None and move is not None and button is not None:
                entries = menus()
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
                    raise NativeCoverageHalt("UNCERTAIN-HALT", "Execute menu missing")
                move(*_centre(menu))
                time.sleep(0.05)
                button("right", True)
                time.sleep(0.15)
                move(*_centre(item))
                time.sleep(0.15)
                button("right", False)
                time.sleep(0.6)
            else:
                raise NativeCoverageHalt("UNCERTAIN-HALT", "no Shell open path")
            for _ in range(24):
                key("backspace")
            time.sleep(0.1)
            open_cmd = FRAMEWORK_NEWSHELL_CMD if prefer_fw else "C:NewShell"
            type_text(open_cmd)
            note("U0_type_NewShell", open_cmd)
            time.sleep(0.3)
            shown = screen_text()
            ok_open = (
                open_cmd in shown
                or "NewShell" in shown
                or (prefer_fw and FRAMEWORK_SHELL_TITLE in shown)
            )
            if not ok_open:
                raise NativeCoverageHalt(
                    "UNCERTAIN-HALT",
                    f"{open_cmd!r} not observed before Return",
                )
            key("return")
            time.sleep(1.8)
            shell = _find_shell(ui_tree(), prefer_framework=prefer_fw)
            if shell is None:
                raise NativeCoverageHalt("UNCERTAIN-HALT", "NewShell failed")
            note("U0_shell", str(shell.get("title")))

        if click is not None and shell:
            click(
                int(shell["x"]) + max(40, int(shell["w"]) // 2),
                int(shell["y"]) + 8,
                "left",
                False,
            )
            time.sleep(0.3)

        shell_line("cd RAM:")

        harness_path = f"{STAGING}/{HARNESS_NAME}"
        write_file(harness_path, harness_bytes)
        owned.add(harness_path)
        ev.owned_paths = sorted(owned)
        note("S2_stage_harness", f"bytes={len(harness_bytes)}")

        shell_line(f"C:Protect {harness_path} +e")
        time.sleep(0.3)

        mode = (harness_mode or "all").strip() or "all"
        # Start RexxMast from SYS: — never from a process whose program
        # directory is the staging drawer (holds CurrentDir lock).
        if mode in ("all", "mixed", "arexx"):
            shell_line("cd SYS:")
            shell_line("Run >NIL: SYS:System/RexxMast")
            time.sleep(3.5)
            note("S2_rexxmast_shell_start", "RexxMast via Run from SYS:")
        # RUN_ROOT is session-owned but must not host the executable.
        # Explicit RAM:T/ only — no probes to unverified T: assigns.
        if RUN_ROOT not in owned or f"{RUN_ROOT}/session.owned" not in owned:
            raise NativeCoverageHalt(
                "ENV", "RUN_ROOT not session-owned before harness stage"
            )
        try:
            mkdir(EXEC_SCRATCH)
        except Exception:  # noqa: BLE001
            pass
        run_path = f"{EXEC_SCRATCH}/{HARNESS_NAME}"
        write_file(run_path, harness_bytes)
        owned.add(run_path)
        # Pre-declare ARexx scratch the harness may create under RAM:T/.
        owned.add(f"{EXEC_SCRATCH}/atest_ping.rexx")
        owned.add(f"{EXEC_SCRATCH}/atest_rexx_out")
        shell_line(f"C:Protect {run_path} +e")
        time.sleep(0.3)
        shell_line("cd SYS:")
        invoke = f"{run_path} {mode}"
        note("S2_harness_mode", mode)
        note("S2_run_exec_path", f"{run_path} (Shell cd SYS:; explicit RAM:T/)")
        focus_active_shell()
        type_text(invoke)
        time.sleep(0.3)
        shown = screen_text()
        if invoke not in shown:
            raise NativeCoverageHalt(
                "UNCERTAIN-HALT",
                f"complete invoke {invoke!r} not observed in active Shell before Return",
            )
        key("return")
        note("S3_invoke", invoke)

        from atestframework.adapt.errors import CommunicationsError

        def _write_host_ack(name: str) -> None:
            try:
                write_file(f"{STAGING}/{name}", "done\n")
                owned.add(f"{STAGING}/{name}")
            except Exception as exc:  # noqa: BLE001
                note("host_ack_write_err", f"{name} {exc!r}")

        def _find_window(needle: str) -> dict | None:
            tree = ui_tree()
            for w in tree if isinstance(tree, list) else []:
                if (
                    isinstance(w, dict)
                    and w.get("kind") == "window"
                    and needle.lower() in str(w.get("title", "")).lower()
                ):
                    return w
            return None

        def _activate_window_title_contains(needle: str) -> dict | None:
            """Focus a positively identified window (title click only)."""
            w = _find_window(needle)
            if w is None:
                return None
            if click is not None:
                click(
                    int(w["x"]) + max(20, int(w["w"]) // 2),
                    int(w["y"]) + 8,
                    "left",
                    False,
                )
                time.sleep(0.3)
                note("host_activate_window", str(w.get("title")))
            return w

        def _open_ram_drawer() -> bool:
            """Open or focus RAM: drawer so WB icons are visible. Purpose-bound."""
            w = _find_window("ram")
            if w is not None:
                if click is not None:
                    click(
                        int(w["x"]) + 24,
                        int(w["y"]) + 10,
                        "left",
                        False,
                    )
                    time.sleep(0.3)
                    note("host_focus_ram_drawer", str(w.get("title")))
                return True
            icon = _find_named_ui(ui_tree(), "RAM")
            if icon is not None and click is not None:
                cx, cy = _centre(icon)
                click(cx, cy, "left", False)
                time.sleep(0.15)
                click(cx, cy, "left", False)
                time.sleep(0.8)
                note("host_open_ram_drawer", f"icon@{cx},{cy}")
                return _find_window("ram") is not None
            note("host_ram_drawer_miss", "no RAM window or icon")
            return False

        def service_host_requests(staging_names: set[str]) -> None:
            """Perform OS input requested by the harness (genuine IDCMP/WB events).

            Every mouse/keyboard action here requires a positively identified
            target and an identifiable purpose. Speculative coordinate sweeps
            are forbidden. Host observations do not replace native oracles.
            """
            if (
                "host_req.gadget" in staging_names
                and "host_req.gadget" not in host_done
                and click is not None
            ):
                body = read_text(f"{STAGING}/host_req.gadget")
                parts = body.strip().split()
                if len(parts) >= 3 and parts[0] in {"click", "press"}:
                    x, y = int(parts[1]), int(parts[2])
                    win = _activate_window_title_contains("ATEST Intuition")
                    if win is None:
                        note("host_gadget_miss", "ATEST Intuition window absent")
                    else:
                        if move is not None and button is not None:
                            # Explicit press/release — RELVERIFY needs release.
                            move(x, y)
                            time.sleep(0.1)
                            button("left", True)
                            time.sleep(0.35)
                            button("left", False)
                            time.sleep(0.15)
                        else:
                            click(x, y, "left", False)
                            time.sleep(0.1)
                            click(x, y, "left", False)
                        host_done.add("host_req.gadget")
                        _write_host_ack("host_ack.gadget")
                        ev.host_actions.append(
                            {
                                "action": "gadget_press",
                                "purpose": "deliver_gadgtdown_relverify",
                                "x": x,
                                "y": y,
                                "event_class": "OS_GENERATED",
                            }
                        )
                        note("host_gadget_click", f"{parts[0]} {x},{y}")
            if (
                "host_req.menu" in staging_names
                and "host_req.menu" not in host_done
            ):
                body = read_text(f"{STAGING}/host_req.menu")
                # "menu ATest/Item"
                path = body.strip().split(None, 1)[-1] if body.strip() else ""
                win = _activate_window_title_contains("ATEST Intuition")
                selected = False
                if path and menu_select is not None:
                    try:
                        menu_select(path)
                        selected = True
                        note("host_menu_api", path)
                    except Exception as exc:  # noqa: BLE001
                        note("host_menu_select_err", repr(exc))
                if (
                    not selected
                    and path
                    and win is not None
                    and move is not None
                    and button is not None
                ):
                    # Fallback only when menus() exposes the intended item.
                    mx = int(win["x"]) + 28
                    my = int(win["y"]) + 4
                    move(mx, my)
                    time.sleep(0.05)
                    button("right", True)
                    time.sleep(0.25)
                    entries = menus() if menus is not None else []
                    item = next(
                        (
                            e
                            for e in entries
                            if isinstance(e, dict)
                            and e.get("kind") == "item"
                            and "item" in str(e.get("text", "")).lower()
                        ),
                        None,
                    )
                    if item is not None:
                        move(*_centre(item))
                        time.sleep(0.15)
                        button("right", False)
                        selected = True
                        note("host_menu_fallback", path)
                    else:
                        button("right", False)
                        note("host_menu_miss", f"no menu item for {path!r}")
                if selected:
                    host_done.add("host_req.menu")
                    _write_host_ack("host_ack.menu")
                    ev.host_actions.append(
                        {
                            "action": "menu_select",
                            "purpose": "deliver_menupick",
                            "path": path,
                            "event_class": "OS_GENERATED",
                        }
                    )
                    note("host_menu_select", path)
            if "host_req.gfx_sample" in staging_names:
                # Independent host RGB observation of window drawing.
                # Body: "expect_bright|expect_dark x y w h"
                # Key by body so successive samples in one suite are not skipped
                # when native rewrites the req before the host observes a gap.
                body = read_text(f"{STAGING}/host_req.gfx_sample")
                body_key = f"host_req.gfx_sample:{body.strip()}"
                if body_key not in host_done:
                    parts = body.strip().split()
                    observed: dict[str, Any] = {"raw": body.strip()[:120]}
                    ack_body = "INCONCLUSIVE parse\n"
                    if (
                        len(parts) >= 5
                        and parts[0] in {"expect_bright", "expect_dark", "sample"}
                    ):
                        try:
                            mode = parts[0]
                            x0, y0, ww, hh = map(int, parts[1:5])
                            if mode == "sample":
                                # Legacy x0 y0 x1 y1 → convert to x,y,w,h
                                ww = max(1, ww - x0)
                                hh = max(1, hh - y0)
                                mode = "expect_bright"
                            observed.update(
                                {"mode": mode, "x": x0, "y": y0, "w": ww, "h": hh}
                            )
                            win = _find_window("ATEST RTG")
                            observed["window"] = (
                                "absent"
                                if win is None
                                else {
                                    "x": int(win.get("x", 0)),
                                    "y": int(win.get("y", 0)),
                                    "w": int(win.get("w", 0)),
                                    "h": int(win.get("h", 0)),
                                }
                            )
                            if sample_rgb is None:
                                ack_body = "INCONCLUSIVE no_sample_rgb\n"
                            else:
                                rgb = sample_rgb(x0, y0, ww, hh)
                                observed["rgb_kind"] = type(rgb).__name__
                                # Pillow Image or raw bytes
                                lum: list[int] = []
                                if hasattr(rgb, "convert"):
                                    gray = rgb.convert("L")
                                    lum = list(gray.getdata())
                                elif isinstance(rgb, (bytes, bytearray)):
                                    lum = [
                                        (rgb[i] + rgb[i + 1] + rgb[i + 2]) // 3
                                        for i in range(0, len(rgb) - 2, 3)
                                    ]
                                nonzero = sum(1 for p in lum if p > 24)
                                mean = (
                                    (sum(lum) / len(lum)) if lum else 0.0
                                )
                                observed["nonzero"] = nonzero
                                observed["mean"] = round(mean, 2)
                                observed["n"] = len(lum)
                                if mode == "expect_bright":
                                    ok = nonzero >= max(4, len(lum) // 20)
                                else:
                                    ok = nonzero <= max(2, len(lum) // 50)
                                ack_body = (
                                    f"{'PASS' if ok else 'FAIL'} "
                                    f"nonzero={nonzero} mean={mean:.1f}\n"
                                )
                            host_done.add(body_key)
                            write_file(
                                f"{STAGING}/host_ack.gfx_sample",
                                ack_body.encode("ascii", errors="replace"),
                            )
                            owned.add(f"{STAGING}/host_ack.gfx_sample")
                            ev.host_actions.append(
                                {
                                    "action": "gfx_screen_sample",
                                    "purpose": "independent_observe_window_draw",
                                    "observed": observed,
                                    "ack": ack_body.strip(),
                                    "event_class": "HOST_OBSERVED",
                                }
                            )
                            note("host_gfx_sample", ack_body.strip()[:200])
                        except Exception as exc:  # noqa: BLE001
                            note("host_gfx_sample_err", repr(exc))
                            try:
                                write_file(
                                    f"{STAGING}/host_ack.gfx_sample",
                                    f"INCONCLUSIVE {exc!r}\n".encode(
                                        "ascii", errors="replace"
                                    ),
                                )
                                owned.add(f"{STAGING}/host_ack.gfx_sample")
                                host_done.add(body_key)
                            except Exception:
                                pass
                    else:
                        host_done.add(body_key)
                        write_file(
                            f"{STAGING}/host_ack.gfx_sample",
                            ack_body.encode("ascii", errors="replace"),
                        )
                        owned.add(f"{STAGING}/host_ack.gfx_sample")
            if (
                "host_req.appwin" in staging_names
                and "host_req.appwin" not in host_done
                and drag is not None
            ):
                body = read_text(f"{STAGING}/host_req.appwin")
                # appwin_drop L T W H icon=atest_drop
                parts = body.strip().split()
                if len(parts) >= 5 and parts[0] == "appwin_drop":
                    left, top, width, height = map(int, parts[1:5])
                    icon_name = "atest_drop"
                    icon_xy: tuple[int, int] | None = None
                    for p in parts[5:]:
                        if p.startswith("icon="):
                            icon_name = p.split("=", 1)[1]
                        elif p.startswith("icon_xy="):
                            try:
                                xs, ys = p.split("=", 1)[1].split(",", 1)
                                icon_xy = (int(xs), int(ys))
                            except ValueError:
                                icon_xy = None

                    # Positive IDs only — no speculative drawer-coordinate sweeps.
                    app_win = _find_window("ATEST AppWin OS")
                    dest = (left + width // 2, top + height // 2)
                    if app_win is None:
                        note("host_appwin_drop_miss", "destination AppWindow absent")
                    elif not _open_ram_drawer():
                        note("host_appwin_drop_miss", "RAM drawer not available")
                    else:
                        dest = (
                            int(app_win["x"]) + max(30, int(app_win["w"]) // 2),
                            int(app_win["y"]) + max(30, int(app_win["h"]) // 2),
                        )
                        time.sleep(0.5)
                        try:
                            ram_names = _entry_names(list_dir("RAM:"))
                            note("host_appwin_ram", str(sorted(ram_names)))
                        except Exception as exc:  # noqa: BLE001
                            note("host_appwin_ram_err", repr(exc))
                            ram_names = set()
                        icon = _find_named_ui(ui_tree(), icon_name)
                        sx = sy = None
                        origin_how = ""
                        if icon is not None:
                            sx, sy = _centre(icon)
                            origin_how = "ui_tree"
                        elif icon_xy is not None and icon_name in ram_names:
                            ram_win = _find_window("ram")
                            if ram_win is not None:
                                sx = int(ram_win["x"]) + 4 + icon_xy[0]
                                sy = int(ram_win["y"]) + 12 + icon_xy[1]
                                origin_how = "icon_xy+ram_win"
                                note(
                                    "host_appwin_icon_xy",
                                    f"single origin {sx},{sy}",
                                )
                        if sx is None or sy is None:
                            note(
                                "host_appwin_drop_miss",
                                f"icon {icon_name!r} not positively identified",
                            )
                        else:
                            # One deliberate WB drag. Destination disappearance
                            # is a lifecycle observation only — the native
                            # AppMessage assertion remains authoritative for
                            # event delivery / PASS.
                            if move is not None and button is not None:
                                move(sx, sy)
                                time.sleep(0.08)
                                button("left", True)
                                time.sleep(0.25)
                                steps = 12
                                for si in range(1, steps + 1):
                                    ix = sx + (dest[0] - sx) * si // steps
                                    iy = sy + (dest[1] - sy) * si // steps
                                    move(ix, iy)
                                    time.sleep(0.03)
                                move(dest[0], dest[1])
                                time.sleep(0.15)
                                button("left", False)
                            else:
                                if click is not None:
                                    click(sx, sy, "left", False)
                                    time.sleep(0.2)
                                drag(sx, sy, dest[0], dest[1], "left")
                            destination_gone = False
                            for _ in range(40):
                                if _find_window("ATEST AppWin OS") is None:
                                    destination_gone = True
                                    break
                                time.sleep(0.1)
                            host_done.add("host_req.appwin")
                            _write_host_ack("host_ack.appwin")
                            ev.host_actions.append(
                                {
                                    "action": "appwin_drop",
                                    "purpose": "deliver_appwindow_drop",
                                    "from": [sx, sy],
                                    "to": list(dest),
                                    "icon": icon_name,
                                    "origin": origin_how,
                                    "destination_gone": destination_gone,
                                    "event_delivery": (
                                        "native_appmessage_authoritative"
                                    ),
                                    "ram_has_icon": icon_name in ram_names,
                                    "event_class": "OS_GENERATED",
                                }
                            )
                            note(
                                "host_appwin_drop",
                                f"{icon_name}->{dest} origin={origin_how} "
                                f"destination_gone={destination_gone} "
                                "(AppMessage oracle is authoritative)",
                            )

        deadline = time.monotonic() + poll_seconds
        staging_names: set[str] = set()
        while time.monotonic() < deadline:
            try:
                staging_names = _entry_names(list_dir(STAGING))
            except CommunicationsError:
                raise
            except Exception as exc:  # noqa: BLE001
                note("S3_list_err", repr(exc))
                staging_names = set()
            try:
                service_host_requests(staging_names)
            except CommunicationsError:
                raise
            except Exception as exc:  # noqa: BLE001
                note("host_req_err", repr(exc))
            if (
                "suite.done" in staging_names
                or "suite.token" in staging_names
                or "suite.rc" in staging_names
            ):
                break
            try:
                read_text(f"{STAGING}/suite.done")
                note("S3_poll_done_read", "suite.done readable")
                break
            except CommunicationsError:
                raise
            except Exception:  # noqa: BLE001
                pass
            time.sleep(0.5)
        else:
            recovered = False
            try:
                staging_names = _entry_names(list_dir(STAGING))
                note("S3_poll_final", f"names={sorted(staging_names)}")
                if (
                    "suite.done" in staging_names
                    or "suite.token" in staging_names
                    or "suite.rc" in staging_names
                ):
                    recovered = True
            except CommunicationsError:
                raise
            except Exception as exc:  # noqa: BLE001
                note("S3_poll_final_err", repr(exc))
                staging_names = set()
            if not recovered:
                for probe in ("suite.done", "suite.token", "suite.rc"):
                    try:
                        raw = read_text(f"{STAGING}/{probe}")
                        note("S3_poll_read", f"{probe}={raw[:80]!r}")
                        recovered = True
                        break
                    except CommunicationsError:
                        raise
                    except Exception as exc:  # noqa: BLE001
                        note("S3_poll_read_err", f"{probe} {exc!r}")
            if not recovered:
                raise NativeCoverageHalt(
                    "TIMEOUT", "suite.done not produced in time"
                )
            note("S3_poll_recovered", "harness finished despite poll list errors")

        # Process return code — independent of case-oracle suite_rc.
        try:
            rc_raw = read_text(f"{STAGING}/suite.rc")
            ev.process_rc = parse_process_rc(rc_raw)
            note("S3_process_rc", f"raw={rc_raw!r} parsed={ev.process_rc}")
        except Exception as exc:  # noqa: BLE001
            ev.process_rc = None
            ev.interim_failures.append(
                {
                    "kind": "framework_defect",
                    "detail": f"suite.rc read failed: {exc}",
                }
            )
            note("S3_process_rc", f"missing: {exc!r}")

        # Actual Shell $RC after harness command completion.
        shell_rc_cmd = f"Echo >{STAGING}/shell.rc $RC"
        shell_line(shell_rc_cmd)
        time.sleep(0.8)
        owned.add(f"{STAGING}/shell.rc")
        try:
            shell_rc_raw = read_text(f"{STAGING}/shell.rc")
            ev.shell_rc = parse_process_rc(shell_rc_raw)
            note("S3_shell_rc", f"raw={shell_rc_raw!r} parsed={ev.shell_rc}")
        except Exception as exc:  # noqa: BLE001
            ev.shell_rc = None
            ev.interim_failures.append(
                {
                    "kind": "framework_defect",
                    "detail": f"shell.rc read failed: {exc}",
                }
            )
            note("S3_shell_rc", f"missing: {exc!r}")

        batches: list[BatchResult] = []
        if mode in ("all", "mixed"):
            batches_to_read: tuple[str, ...] = BATCH_ORDER
        elif mode in BATCH_ORDER:
            batches_to_read = (mode,)
        else:
            batches_to_read = ()  # idle / create-invoke-terminate only

        for batch in batches_to_read:
            try:
                raw = read_text(f"{STAGING}/{batch}.out")
            except Exception as exc:  # noqa: BLE001
                ev.interim_failures.append(
                    {
                        "batch": batch,
                        "kind": "framework_defect",
                        "detail": f"read {batch}.out failed: {exc}",
                    }
                )
                raw = ""
            result = parse_batch_output(batch, raw)
            batches.append(result)
            note(f"batch_{batch}", result.detail)
            for c in result.cases:
                if not c.passed:
                    ev.interim_failures.append(
                        {
                            "case_id": c.case_id,
                            "batch": batch,
                            "kind": c.classification or "os_defect_candidate",
                            "detail": c.detail,
                        }
                    )

        # Harvest AvailMem samples written by the harness (subsystem isolation).
        mem_tags = ["suite.before", "suite.after"]
        for batch in BATCH_ORDER:
            mem_tags.append(f"{batch}.before")
            mem_tags.append(f"{batch}.after")
        mem_tags.extend(["rexxmast.before_start", "rexxmast.after_start"])
        for tag in mem_tags:
            try:
                raw = read_text(f"{STAGING}/mem.{tag}").strip().splitlines()[0]
                ev.mem_samples[tag] = int(raw.strip())
            except Exception:
                ev.mem_samples[tag] = None

        ev.batches = batches
        ev.cases = flatten_cases(batches)
        from atestframework.apolloos_native_coverage import (
            SUITE_FAIL_TOKEN,
            SUITE_PASS_TOKEN,
        )

        if mode in ("all", "mixed"):
            ok, token, suite_rc = suite_summary(batches)
        elif mode in BATCH_ORDER:
            ok = bool(batches) and all(b.passed for b in batches)
            token = SUITE_PASS_TOKEN if ok else SUITE_FAIL_TOKEN
            suite_rc = 0 if ok else 10
        else:
            # idle: no case oracles — process/shell rc gates below
            ok = True
            token = SUITE_PASS_TOKEN
            suite_rc = 0
        ev.functional_ok = ok
        # Formal PASS requires Shell $RC present and agreeing with process_rc
        # and with a successful case verdict (rc 0).
        if ok:
            if ev.shell_rc is None or ev.process_rc is None:
                ok = False
                token = SUITE_FAIL_TOKEN
                suite_rc = 10
                ev.interim_failures.append(
                    {
                        "kind": "framework_defect",
                        "detail": "formal PASS requires shell_rc and process_rc",
                    }
                )
            elif ev.shell_rc != ev.process_rc:
                ok = False
                token = "ATEST_NATIVE_SUITE_FAIL"
                suite_rc = 10
                ev.interim_failures.append(
                    {
                        "kind": "framework_defect",
                        "detail": (
                            f"shell_rc={ev.shell_rc} disagrees with "
                            f"process_rc={ev.process_rc}"
                        ),
                    }
                )
            elif ev.shell_rc != 0 or ev.process_rc != 0:
                ok = False
                token = "ATEST_NATIVE_SUITE_FAIL"
                suite_rc = 10
                ev.interim_failures.append(
                    {
                        "kind": "framework_defect",
                        "detail": (
                            f"cases passed but shell/process rc non-zero "
                            f"(shell_rc={ev.shell_rc} process_rc={ev.process_rc})"
                        ),
                    }
                )
        if (not ok) and ev.process_rc == 0 and ev.shell_rc == 0:
            ev.interim_failures.append(
                {
                    "kind": "framework_defect",
                    "detail": "rcs are 0 but case-oracle suite failed",
                }
            )
        ev.suite_passed = ok
        ev.output_token = token
        ev.suite_rc = suite_rc

        # Cleanup: only positively owned session drawers.
        if STAGING not in owned or f"{STAGING}/session.owned" not in owned:
            raise NativeCoverageHalt(
                "CLEANUP-FAIL", "staging path not session-owned; refusing delete"
            )
        if RUN_ROOT not in owned or f"{RUN_ROOT}/session.owned" not in owned:
            raise NativeCoverageHalt(
                "CLEANUP-FAIL", "RUN_ROOT not session-owned; refusing delete"
            )

        # Close Workbench drawers that may hold locks on RAM: / session paths.
        tree_pre = ui_tree()
        for w in tree_pre if isinstance(tree_pre, list) else []:
            if not isinstance(w, dict) or w.get("kind") != "window":
                continue
            title = str(w.get("title", "")).lower()
            if (
                (
                    "ram" in title
                    or "atest-apollo-cov" in title
                    or "atest-run" in title
                    or "atest_drop" in title
                )
                and click is not None
            ):
                click(
                    int(w["x"]) + 24,
                    int(w["y"]) + 8,
                    "left",
                    False,
                )
                time.sleep(0.2)
                key("lamiga+q")
                time.sleep(0.5)
                note("C0_close_wb_window", str(w.get("title")))

        def _diag_locked_children(root: str) -> None:
            try:
                now = sorted(_entry_names(list_dir(root)))
            except Exception as exc:  # noqa: BLE001
                note("C0_list_err", f"{root} {exc!r}")
                return
            for name in now:
                child = f"{root}/{name}"
                try:
                    delete(child)
                    ev.lock_diagnosis.append(
                        {"path": child, "delete": "ok_pre_shell"}
                    )
                except Exception as exc:  # noqa: BLE001
                    ev.lock_diagnosis.append(
                        {"path": child, "delete": "fail", "error": repr(exc)}
                    )
                    note("C0_lock_diag", f"{child} {exc!r}")

        _diag_locked_children(STAGING)
        _diag_locked_children(RUN_ROOT)

        # Leave RUN_ROOT / staging before Delete so Shell CurrentDir cannot
        # retain a lock on drawers intended for removal.
        shell_line("cd SYS:")
        time.sleep(0.4)
        # Delete only recorded session-owned objects (never wipe RAM:T/).
        for path in sorted(owned):
            if path in (STAGING, RUN_ROOT) or path.endswith("/session.owned"):
                continue
            if path.startswith(f"{STAGING}/") or path.startswith(f"{RUN_ROOT}/"):
                continue  # removed with owned drawer Delete ALL below
            try:
                delete(path)
                owned.discard(path)
                note("C0_delete_owned", f"{path} ok")
            except Exception as exc:  # noqa: BLE001
                note("C0_delete_owned", f"{path} {exc!r}")
                shell_line(f"C:Delete {path}")
                time.sleep(0.3)
        if RUN_ROOT in owned:
            shell_line(f"C:Delete {RUN_ROOT} ALL")
            time.sleep(0.5)
        if STAGING in owned:
            shell_line(f"C:Delete {STAGING} ALL")
            time.sleep(1.0)
        try:
            still_names = _entry_names(list_dir("RAM:"))
        except Exception:
            still_names = {drawer, run_drawer}
        if drawer in still_names:
            shell_line(f"C:Delete {STAGING} ALL FORCE")
            time.sleep(0.8)
        if run_drawer in still_names:
            shell_line(f"C:Delete {RUN_ROOT} ALL FORCE")
            time.sleep(0.8)

        # Dedicated ATEST-FW Shell: leave resident for routine testing so
        # ApolloOS NewShell→EndShell unreclaimed free memory is not paid each run.
        leave_shell = _reuse_enabled()
        if leave_shell:
            shell_line("cd SYS:")
            note(
                "R1_shell_reuse",
                f"framework Shell {FRAMEWORK_SHELL_TITLE} left resident",
            )
            time.sleep(0.5)
        else:
            shell_line("EndShell")
            time.sleep(1.5)
            if _find_shell(ui_tree()) is not None:
                shell_line("EndShell")
                time.sleep(1.5)
            if _find_shell(ui_tree()) is not None:
                raise NativeCoverageHalt("CLEANUP-FAIL", "Shell still present")
            note("R1_endshell", "shell absent")
            time.sleep(1.0)

        def _force_absent(root: str, ram_name: str) -> bool:
            try:
                early = _entry_names(list_dir("RAM:"))
            except Exception:
                early = {ram_name}
            if ram_name not in early:
                owned.discard(root)
                return True
            rm_owned_tree(root)
            for attempt in range(5):
                try:
                    delete(root)
                    owned.discard(root)
                    return True
                except Exception as exc:
                    note(
                        "C1_delete_drawer",
                        f"{root} attempt={attempt} {exc!r}",
                    )
                    ev.lock_diagnosis.append(
                        {
                            "path": root,
                            "delete": "fail_post_endshell",
                            "attempt": attempt,
                            "error": repr(exc),
                        }
                    )
                    time.sleep(0.8)
                    rm_owned_tree(root)
            return False

        staging_absent = _force_absent(STAGING, drawer)
        run_root_absent = _force_absent(RUN_ROOT, run_drawer)
        # Quarantine rename is NOT cleanup and must not accumulate.
        ev.owned_paths = sorted(owned)

        final = _entry_names(list_dir("RAM:"))
        note("C2_list", f"names={sorted(final)}")
        staging_absent = drawer not in final
        run_root_absent = run_drawer not in final
        ev.staging_absent_after = staging_absent
        ev.run_root_absent_after = run_root_absent
        fw_present = _find_framework_shell(ui_tree()) is not None
        shell_gone = _find_shell(ui_tree()) is None
        # normal_cleanup_ok: session drawers only — never conflated with Shell residency.
        ev.normal_cleanup_ok = bool(staging_absent and run_root_absent)
        if leave_shell:
            ev.shell_residency = {
                "intentional": True,
                "title": FRAMEWORK_SHELL_TITLE,
                "present": fw_present or not shell_gone,
                "class": "framework_owned_reusable",
                "counted_as_normal_cleanup": False,
            }
            # Cleanup verified on drawers; residency recorded separately.
            ev.cleanup_verified = bool(staging_absent and run_root_absent)
            note(
                "R1_shell_residency",
                json.dumps(ev.shell_residency, sort_keys=True),
            )
        else:
            ev.shell_residency = {
                "intentional": False,
                "title": None,
                "present": not shell_gone,
                "class": "ended",
                "counted_as_normal_cleanup": False,
            }
            ev.cleanup_verified = staging_absent and run_root_absent and shell_gone
        locked_paths = []
        if not staging_absent:
            locked_paths.append(STAGING)
        if not run_root_absent:
            locked_paths.append(RUN_ROOT)
        ev.reboot_assisted_required = bool(locked_paths)

        if not locked_paths:
            ev.staging_lock = {
                "present": False,
                "cleanup_class": "normal_cleanup",
                "reboot_assisted": False,
                "verified": bool(ev.cleanup_verified),
                "staging_absent": True,
                "run_root_absent": True,
            }
            ev.outcome = "PASS" if ok else "SUITE_FAIL"
            ev.reason = (
                "all batches passed; staging and RUN_ROOT absent"
                if ok
                else "one or more batches failed; see cases[]"
            )
        else:
            ev.staging_lock = {
                "present": True,
                "cleanup_class": "reboot_assisted_recovery_required",
                "reboot_assisted": True,
                "path": locked_paths[0],
                "locked_paths": locked_paths,
                "staging_absent": staging_absent,
                "run_root_absent": run_root_absent,
                "verified": False,
                "note": (
                    "suite result independent of lock residual; "
                    "quarantine rename is not cleanup; "
                    "RUN_ROOT lock is the same class as staging lock"
                ),
                "lock_diagnosis": list(ev.lock_diagnosis),
            }
            ev.outcome = "PASS" if ok else "SUITE_FAIL"
            which = "+".join(locked_paths)
            ev.reason = (
                ("all batches passed" if ok else "one or more batches failed")
                + f"; lock residual on {which} — reboot-clear required"
            )
            note("C2_session_lock", which)
        return ev

    except NativeCoverageHalt as halt:
        ev.outcome = halt.outcome
        ev.reason = halt.reason
        ok, token, suite_rc = suite_summary(ev.batches)
        ev.suite_passed = False
        ev.output_token = token
        ev.suite_rc = suite_rc if ev.batches else 10
        if ev.cleanup_verified is None:
            ev.cleanup_verified = False
        return ev


def default_harness_path() -> Path:
    # .../src/atestframework/adapt/amigent/this.py → repo root is parents[4]
    return (
        Path(__file__).resolve().parents[4]
        / "native"
        / "apolloos-coverage"
        / "out"
        / HARNESS_NAME
    )
