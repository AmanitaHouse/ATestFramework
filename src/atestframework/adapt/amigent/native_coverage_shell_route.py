"""Run ApolloOS native coverage harness via the proven Shell-route.

Stages ``atest_apolloos_cov`` into ``RAM:atest-apollo-cov/``, invokes once with
``all``, parses independent batch oracles, then cleans up. Classic amiga_exec
refused. Staging-lock residual is recorded separately from suite PASS/FAIL.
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
    HARNESS_NAME,
    STAGING,
    BatchResult,
    CaseResult,
    flatten_cases,
    parse_batch_output,
    parse_process_rc,
    suite_summary,
)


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
    host_actions: list[dict[str, Any]] = field(default_factory=list)
    mem_samples: dict[str, int | None] = field(default_factory=dict)
    lock_diagnosis: list[dict[str, Any]] = field(default_factory=list)
    free_bytes_after_cleanup: int | None = None
    functional_ok: bool | None = None
    normal_cleanup_ok: bool | None = None
    reboot_assisted_required: bool | None = None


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


def _find_shell(tree: Any) -> dict | None:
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
    session_ledger: Path | None = None,
    free_bytes_before: int | None = None,
    poll_seconds: float = 90.0,
) -> NativeCoverageEvidence:
    if os.environ.get("AMIGENT_TESTING") != "1":
        raise NativeCoverageHalt("ENV", "AMIGENT_TESTING=1 required")
    if not harness_bytes:
        raise NativeCoverageHalt("ENV", "harness_bytes empty")

    ev = NativeCoverageEvidence()
    ev.free_bytes_before = free_bytes_before
    drawer = "atest-apollo-cov"
    owned: set[str] = set()
    session_id = secrets.token_hex(8)
    ev.session_id = session_id
    host_done: set[str] = set()

    def note(step: str, detail: str = "") -> None:
        ev.steps.append({"step": step, "detail": detail[:800]})

    def focus_active_shell() -> dict:
        shell = _find_shell(ui_tree())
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
        shell2 = _find_shell(ui_tree())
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

    def _staging_owned_by_ledger(contents: set[str]) -> tuple[bool, str]:
        """Ownership from session.owned record + host ledger — not filenames alone.

        Empty leftover drawers are **not** treated as owned: absence of
        ``session.owned`` is a collision (prep must clear empties explicitly).
        """
        if "session.owned" not in contents:
            if not contents:
                return False, "empty leftover without session.owned"
            return False, "missing session.owned record"
        try:
            sid = read_text(f"{STAGING}/session.owned").strip().splitlines()[0].strip()
        except Exception as exc:  # noqa: BLE001
            return False, f"session.owned unreadable: {exc}"
        if not sid:
            return False, "empty session.owned"
        if sid not in _ledger_load(session_ledger):
            return False, f"session_id {sid!r} not in ledger"
        return True, sid

    try:
        names = _entry_names(list_dir("RAM:"))
        note("P0_list_ram", f"names={sorted(names)}")
        if drawer in names:
            try:
                leftover = _entry_names(list_dir(STAGING))
            except Exception as exc:  # noqa: BLE001
                raise NativeCoverageHalt(
                    "COLLISION", f"leftover {STAGING} unreadable: {exc}"
                ) from exc
            ours, why = _staging_owned_by_ledger(leftover)
            if not ours:
                raise NativeCoverageHalt(
                    "COLLISION",
                    f"leftover {STAGING} not session-owned ({why}); "
                    f"contents={sorted(leftover)}",
                )
            note("P0_clear_owned_leftover", why)
            owned.add(STAGING)
            try:
                rm_owned_tree(STAGING)
                for _ in range(5):
                    try:
                        delete(STAGING)
                        break
                    except Exception:
                        time.sleep(0.6)
                        rm_owned_tree(STAGING)
            except Exception as exc:
                raise NativeCoverageHalt(
                    "COLLISION", f"could not clear owned leftover staging: {exc}"
                ) from exc
            owned.discard(STAGING)
            names = _entry_names(list_dir("RAM:"))
            if drawer in names:
                raise NativeCoverageHalt(
                    "COLLISION", f"owned leftover {STAGING} remains"
                )

        mkdir(STAGING)
        owned.add(STAGING)
        write_file(f"{STAGING}/session.owned", f"{session_id}\n")
        owned.add(f"{STAGING}/session.owned")
        _ledger_add(session_ledger, session_id)
        ev.owned_paths = sorted(owned)
        note("S1_mkdir_staging", f"session_id={session_id}")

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

        shell = _find_shell(ui_tree())
        note("U0_ui", f"shell={shell}")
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
            type_text("C:NewShell")
            note("U0_type_C_NewShell")
            time.sleep(0.3)
            shown = screen_text()
            if "C:NewShell" not in shown and "NewShell" not in shown:
                raise NativeCoverageHalt(
                    "UNCERTAIN-HALT", "C:NewShell not observed before Return"
                )
            key("return")
            time.sleep(1.8)
            shell = _find_shell(ui_tree())
            if shell is None:
                raise NativeCoverageHalt("UNCERTAIN-HALT", "C:NewShell failed")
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

        invoke = f"{harness_path} all"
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

        def _activate_window_title_contains(needle: str) -> dict | None:
            tree = ui_tree()
            for w in tree if isinstance(tree, list) else []:
                if (
                    isinstance(w, dict)
                    and w.get("kind") == "window"
                    and needle.lower() in str(w.get("title", "")).lower()
                ):
                    if click is not None:
                        click(
                            int(w["x"]) + max(20, int(w["w"]) // 2),
                            int(w["y"]) + 8,
                            "left",
                            False,
                        )
                        time.sleep(0.3)
                    return w
            return None

        def _open_ram_drawer() -> None:
            """Ensure a RAM: drawer window is open so WB icons are visible."""
            tree = ui_tree()
            for w in tree if isinstance(tree, list) else []:
                if (
                    isinstance(w, dict)
                    and w.get("kind") == "window"
                    and "ram" in str(w.get("title", "")).lower()
                ):
                    if click is not None:
                        click(
                            int(w["x"]) + 24,
                            int(w["y"]) + 10,
                            "left",
                            False,
                        )
                        time.sleep(0.3)
                    return
            # Double-click RAM disk icon on Workbench.
            icon = _find_named_ui(tree, "RAM")
            if icon is not None and click is not None:
                cx, cy = _centre(icon)
                click(cx, cy, "left", False)
                time.sleep(0.15)
                click(cx, cy, "left", False)
                time.sleep(0.8)

        def service_host_requests(staging_names: set[str]) -> None:
            """Perform OS input requested by the harness (genuine IDCMP/WB events)."""
            if (
                "host_req.gadget" in staging_names
                and "host_req.gadget" not in host_done
                and click is not None
            ):
                body = read_text(f"{STAGING}/host_req.gadget")
                parts = body.strip().split()
                if len(parts) >= 3 and parts[0] in {"click", "press"}:
                    x, y = int(parts[1]), int(parts[2])
                    _activate_window_title_contains("ATEST Intuition")
                    if move is not None and button is not None:
                        # Explicit press/release with dwell — RELVERIFY needs release.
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
                    except Exception as exc:  # noqa: BLE001
                        note("host_menu_select_err", repr(exc))
                if (
                    not selected
                    and path
                    and win is not None
                    and move is not None
                    and button is not None
                ):
                    # Fallback: open window menu strip via right-button hold.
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
                if selected:
                    host_done.add("host_req.menu")
                    _write_host_ack("host_ack.menu")
                    ev.host_actions.append(
                        {
                            "action": "menu_select",
                            "path": path,
                            "event_class": "OS_GENERATED",
                        }
                    )
                    note("host_menu_select", path)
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
                    dest = (left + width // 2, top + height // 2)
                    app_win = _activate_window_title_contains("ATEST AppWin OS")
                    if app_win is not None:
                        dest = (
                            int(app_win["x"]) + max(30, int(app_win["w"]) // 2),
                            int(app_win["y"]) + max(30, int(app_win["h"]) // 2),
                        )
                    _open_ram_drawer()
                    time.sleep(0.5)
                    icon = _find_named_ui(ui_tree(), icon_name)
                    sx = sy = None
                    if icon is not None:
                        sx, sy = _centre(icon)
                    elif icon_xy is not None:
                        ram_win = None
                        tree_icons = ui_tree()
                        for w in tree_icons if isinstance(tree_icons, list) else []:
                            if (
                                isinstance(w, dict)
                                and w.get("kind") == "window"
                                and "ram" in str(w.get("title", "")).lower()
                            ):
                                ram_win = w
                                break
                        if ram_win is not None:
                            sx = int(ram_win["x"]) + 4 + icon_xy[0]
                            sy = int(ram_win["y"]) + 12 + icon_xy[1]
                            note(
                                "host_appwin_icon_xy",
                                f"ram_win fallback {sx},{sy}",
                            )
                    if sx is not None and sy is not None:
                        # Confirm drop file exists on RAM: before WB drag.
                        try:
                            ram_names = _entry_names(list_dir("RAM:"))
                            note("host_appwin_ram", str(sorted(ram_names)))
                        except Exception as exc:  # noqa: BLE001
                            note("host_appwin_ram_err", repr(exc))
                            ram_names = set()
                        # Select, then drag with RAWMOUSE walk (relative default)
                        # and a second attempt with relative=False jump.
                        # Sweep likely icon slots inside the RAM drawer interior.
                        origins = [
                            (sx, sy),
                            (sx + 16, sy + 8),
                            (sx - 8, sy + 20),
                        ]
                        ram_win = None
                        tree_sweep = ui_tree()
                        for w in tree_sweep if isinstance(tree_sweep, list) else []:
                            if (
                                isinstance(w, dict)
                                and w.get("kind") == "window"
                                and "ram" in str(w.get("title", "")).lower()
                            ):
                                ram_win = w
                                break
                        if ram_win is not None:
                            rx, ry = int(ram_win["x"]) + 20, int(ram_win["y"]) + 28
                            for dx in (0, 40, 80, 120):
                                for dy in (0, 40, 80):
                                    origins.append((rx + dx, ry + dy))
                        if move is not None and button is not None:
                            for ox, oy in origins:
                                move(ox, oy)
                                time.sleep(0.08)
                                button("left", True)
                                time.sleep(0.25)
                                # Walk toward AppWindow in steps.
                                steps = 12
                                for si in range(1, steps + 1):
                                    ix = ox + (dest[0] - ox) * si // steps
                                    iy = oy + (dest[1] - oy) * si // steps
                                    move(ix, iy)
                                    time.sleep(0.03)
                                move(dest[0], dest[1])
                                time.sleep(0.15)
                                button("left", False)
                                time.sleep(0.35)
                        else:
                            for ox, oy in origins:
                                if click is not None:
                                    click(ox, oy, "left", False)
                                    time.sleep(0.25)
                                drag(ox, oy, dest[0], dest[1], "left")
                                time.sleep(0.4)
                        host_done.add("host_req.appwin")
                        _write_host_ack("host_ack.appwin")
                        ev.host_actions.append(
                            {
                                "action": "appwin_drop",
                                "from": [sx, sy],
                                "to": list(dest),
                                "icon": icon_name,
                                "ram_has_icon": icon_name in ram_names,
                                "event_class": "OS_GENERATED",
                            }
                        )
                        note("host_appwin_drop", f"{icon_name}->{dest}")
                    else:
                        note(
                            "host_appwin_drop_miss",
                            f"icon {icon_name!r} not in ui_tree and no RAM win",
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
        for batch in BATCH_ORDER:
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
        ok, token, suite_rc = suite_summary(batches)
        ev.functional_ok = ok
        # Formal PASS requires Shell $RC present and agreeing with process_rc
        # and with a successful case verdict (rc 0).
        if ok:
            if ev.shell_rc is None or ev.process_rc is None:
                ok = False
                token = "ATEST_NATIVE_SUITE_FAIL"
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

        # Cleanup: only the positively owned staging drawer for this session.
        if STAGING not in owned or f"{STAGING}/session.owned" not in owned:
            raise NativeCoverageHalt(
                "CLEANUP-FAIL", "staging path not session-owned; refusing delete"
            )

        # Close Workbench drawers that may hold locks on RAM: / staging
        # (OpenWorkbenchObject RAM:, or any atest-apollo-cov window).
        tree_pre = ui_tree()
        for w in tree_pre if isinstance(tree_pre, list) else []:
            if not isinstance(w, dict) or w.get("kind") != "window":
                continue
            title = str(w.get("title", "")).lower()
            if (
                ("ram" in title or "atest-apollo-cov" in title or "atest_drop" in title)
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

        # Diagnose which staging entries refuse delete (lock investigation).
        try:
            staging_now = sorted(_entry_names(list_dir(STAGING)))
        except Exception as exc:  # noqa: BLE001
            staging_now = []
            note("C0_list_staging_err", repr(exc))
        for name in staging_now:
            child = f"{STAGING}/{name}"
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

        shell_line("cd SYS:")
        time.sleep(0.4)
        shell_line(f"C:Delete {STAGING} ALL")
        time.sleep(1.0)
        try:
            still = drawer in _entry_names(list_dir("RAM:"))
        except Exception:
            still = True
        if still:
            shell_line(f"C:Delete {STAGING} ALL FORCE")
            time.sleep(0.8)

        shell_line("EndShell")
        time.sleep(1.5)
        if _find_shell(ui_tree()) is not None:
            shell_line("EndShell")
            time.sleep(1.5)
        if _find_shell(ui_tree()) is not None:
            raise NativeCoverageHalt("CLEANUP-FAIL", "Shell still present")
        note("R1_endshell", "shell absent")
        # Memory after verified Shell termination (process release).
        time.sleep(1.0)

        staging_absent = False
        quarantine_path: str | None = None
        try:
            final_early = _entry_names(list_dir("RAM:"))
        except Exception:
            final_early = {drawer}
        if drawer not in final_early:
            staging_absent = True
            owned.discard(STAGING)
        else:
            rm_owned_tree(STAGING)
            for attempt in range(5):
                try:
                    delete(STAGING)
                    staging_absent = True
                    owned.discard(STAGING)
                    break
                except Exception as exc:
                    note("C1_delete_staging", f"attempt={attempt} {exc!r}")
                    ev.lock_diagnosis.append(
                        {
                            "path": STAGING,
                            "delete": "fail_post_endshell",
                            "attempt": attempt,
                            "error": repr(exc),
                        }
                    )
                    time.sleep(0.8)
                    rm_owned_tree(STAGING)
            # Empty locked drawer: rename quarantine lets warm campaigns
            # continue without reboot (delete fails; rename succeeds).
            if not staging_absent and rename is not None:
                qname = f"{drawer}.locked.{session_id}"
                qpath = f"RAM:{qname}"
                try:
                    rename(STAGING, qpath)
                    quarantine_path = qpath
                    staging_absent = True
                    owned.discard(STAGING)
                    note("C1_quarantine_rename", qpath)
                    ev.lock_diagnosis.append(
                        {
                            "path": STAGING,
                            "delete": "fail",
                            "quarantine_rename": qpath,
                            "ok": True,
                        }
                    )
                except Exception as exc:  # noqa: BLE001
                    note("C1_quarantine_rename_fail", repr(exc))
                    ev.lock_diagnosis.append(
                        {
                            "path": STAGING,
                            "quarantine_rename": qpath,
                            "ok": False,
                            "error": repr(exc),
                        }
                    )
        ev.owned_paths = sorted(owned)

        final = _entry_names(list_dir("RAM:"))
        note("C2_list", f"names={sorted(final)}")
        staging_absent = drawer not in final
        ev.staging_absent_after = staging_absent
        ev.cleanup_verified = staging_absent and _find_shell(ui_tree()) is None
        # Normal cleanup = true delete. Quarantine rename is not normal cleanup
        # and is not reboot-assisted if the live staging name is cleared.
        deleted_clean = staging_absent and quarantine_path is None
        ev.normal_cleanup_ok = bool(deleted_clean)
        ev.reboot_assisted_required = not staging_absent

        if deleted_clean:
            ev.staging_lock = {
                "present": False,
                "cleanup_class": "normal_cleanup",
                "reboot_assisted": False,
                "verified": bool(ev.cleanup_verified),
            }
            ev.outcome = "PASS" if ok else "SUITE_FAIL"
            ev.reason = (
                "all batches passed; staging absent"
                if ok
                else "one or more batches failed; see cases[]"
            )
        elif staging_absent and quarantine_path is not None:
            ev.staging_lock = {
                "present": True,
                "cleanup_class": "quarantine_rename",
                "reboot_assisted": False,
                "path": quarantine_path,
                "verified": bool(ev.cleanup_verified),
                "note": (
                    "empty staging remained in-use after Delete; renamed aside "
                    "so warm runs can continue without reboot; residual lock "
                    "still held on quarantine path"
                ),
                "lock_diagnosis": list(ev.lock_diagnosis),
            }
            ev.outcome = "PASS" if ok else "SUITE_FAIL"
            ev.reason = (
                ("all batches passed" if ok else "one or more batches failed")
                + f"; staging lock quarantined to {quarantine_path}"
            )
            note("C2_staging_quarantine", quarantine_path)
        else:
            ev.staging_lock = {
                "present": True,
                "cleanup_class": "reboot_assisted_recovery_required",
                "reboot_assisted": True,
                "path": STAGING,
                "verified": False,
                "note": "suite result independent of lock residual",
                "lock_diagnosis": list(ev.lock_diagnosis),
            }
            ev.outcome = "PASS" if ok else "SUITE_FAIL"
            ev.reason = (
                ("all batches passed" if ok else "one or more batches failed")
                + "; staging lock residual — reboot-clear required"
            )
            note("C2_staging_lock", "reboot-clear required")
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
