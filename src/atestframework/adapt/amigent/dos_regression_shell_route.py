"""Run the AmigaDOS regression suite on the proven Echo Shell-route pattern.

One Shell session: cwd RAM:, absolute C:Execute per case script, verify, then
EndShell and delete owned staging. Classic amiga_exec refused.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from atestframework.amiga_dos_regression import (
    CASES,
    STAGING,
    CaseResult,
    suite_summary,
)


@dataclass
class DosRegressionEvidence:
    steps: list[dict[str, Any]] = field(default_factory=list)
    cases: list[CaseResult] = field(default_factory=list)
    outcome: str = "NOT_STARTED"
    reason: str = ""
    suite_passed: bool = False
    output_token: str = ""
    suite_rc: int | None = None


class DosRegressionHalt(Exception):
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


def run_dos_regression_suite(
    *,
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
    poll_seconds: float = 45.0,
) -> DosRegressionEvidence:
    if os.environ.get("AMIGENT_TESTING") != "1":
        raise DosRegressionHalt("ENV", "AMIGENT_TESTING=1 required")

    ev = DosRegressionEvidence()

    def note(step: str, detail: str = "") -> None:
        ev.steps.append({"step": step, "detail": detail[:800]})

    def shell_line(text: str, *, verify_substr: str | None = None) -> None:
        type_text(text)
        time.sleep(0.2)
        shown = screen_text()
        if verify_substr and verify_substr not in shown:
            # Soft: some redraws omit; still Return once
            note("type_verify_soft_miss", f"{verify_substr!r} not in screen")
        key("return")
        time.sleep(0.5)

    try:
        names = _entry_names(list_dir("RAM:"))
        note("P0_list_ram", f"names={sorted(names)}")
        def _rm_tree_early(path: str) -> None:
            try:
                names_local = _entry_names(list_dir(path))
            except Exception:
                return
            for n in sorted(names_local):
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
                    _rm_tree_early(child)
                for _ in range(4):
                    try:
                        delete(child)
                        break
                    except Exception:
                        time.sleep(0.5)

        if "atest-apollo-regress" in names:
            note("P0_clear_leftover_staging")
            try:
                _rm_tree_early(STAGING)
                for _ in range(5):
                    try:
                        delete(STAGING)
                        break
                    except Exception:
                        time.sleep(0.6)
                        _rm_tree_early(STAGING)
            except Exception as exc:
                raise DosRegressionHalt(
                    "COLLISION", f"could not clear leftover staging: {exc}"
                ) from exc
            names = _entry_names(list_dir("RAM:"))
            if "atest-apollo-regress" in names:
                raise DosRegressionHalt(
                    "COLLISION", "leftover RAM:atest-apollo-regress remains"
                )

        mkdir(STAGING)
        note("S1_mkdir_staging")

        # Dismiss leftover Output / Execute windows from prior attempts.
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

        # Open Shell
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
                    raise DosRegressionHalt("UNCERTAIN-HALT", "Execute menu missing")
                move(*_centre(menu))
                time.sleep(0.05)
                button("right", True)
                time.sleep(0.15)
                move(*_centre(item))
                time.sleep(0.15)
                button("right", False)
                time.sleep(0.6)
            else:
                raise DosRegressionHalt("UNCERTAIN-HALT", "no Shell open path")
            # Clear any residual Execute field text, then absolute NewShell.
            for _ in range(24):
                key("backspace")
            time.sleep(0.1)
            type_text("C:NewShell")
            note("U0_type_C_NewShell")
            time.sleep(0.3)
            shown = screen_text()
            if "C:NewShell" not in shown and "NewShell" not in shown:
                raise DosRegressionHalt(
                    "UNCERTAIN-HALT", "C:NewShell not observed in Execute before Return"
                )
            key("return")
            time.sleep(1.8)
            shell = _find_shell(ui_tree())
            if shell is None:
                raise DosRegressionHalt("UNCERTAIN-HALT", "C:NewShell failed")
            note("U0_shell", str(shell.get("title")))

        if click is not None and shell:
            click(
                int(shell["x"]) + max(40, int(shell["w"]) // 2),
                int(shell["y"]) + 8,
                "left",
                False,
            )
            time.sleep(0.3)

        shell_line("cd RAM:", verify_substr="cd RAM:")
        text_cd = screen_text()
        # Only treat a prompt line that ends with the staging drawer as cwd.
        for line in text_cd.splitlines():
            stripped = line.strip()
            if stripped.endswith("atest-apollo-regress:>") or stripped.endswith(
                "atest-apollo-regress>"
            ):
                raise DosRegressionHalt("STOP", "Shell cwd inside staging")

        for case in CASES:
            if case.preseed is not None:
                try:
                    case.preseed(write_file=write_file, mkdir=mkdir, delete=delete)
                    note(f"{case.case_id}_preseed", "ok")
                except Exception as exc:  # noqa: BLE001
                    ev.cases.append(
                        CaseResult(
                            case.case_id,
                            False,
                            f"preseed error: {exc}",
                            classification="framework_defect",
                        )
                    )
                    note(f"{case.case_id}_preseed", repr(exc))
                    continue

            wait_names = set(case.done_names) or {f"{case.case_id}.rc"}
            for prior in list(wait_names):
                try:
                    delete(f"{STAGING}/{prior}")
                except Exception:
                    pass

            script_path = f"{STAGING}/{case.case_id}.script"
            write_file(script_path, case.script.encode("iso-8859-1"))
            note(f"{case.case_id}_put_script", script_path)

            invoke = f"C:Execute {script_path}"
            type_text(invoke)
            time.sleep(0.25)
            shown = screen_text()
            if "C:Execute" not in shown and script_path not in shown:
                raise DosRegressionHalt(
                    "UNCERTAIN-HALT",
                    f"{case.case_id}: execute text not observed before Return",
                )
            key("return")
            note(f"{case.case_id}_execute", invoke)

            deadline = time.monotonic() + poll_seconds
            while time.monotonic() < deadline:
                try:
                    staging_names = _entry_names(list_dir(STAGING))
                except Exception as exc:  # noqa: BLE001
                    note(f"{case.case_id}_list_err", repr(exc))
                    staging_names = set()
                if staging_names & wait_names:
                    break
                time.sleep(0.4)
            else:
                raise DosRegressionHalt(
                    "TIMEOUT",
                    f"{case.case_id}: completion marker not produced in time",
                )

            result = None
            for attempt in range(3):
                try:
                    result = case.verify(
                        read_text=read_text,
                        list_dir=list_dir,
                        write_file=write_file,
                        delete=delete,
                    )
                    break
                except Exception as exc:  # noqa: BLE001
                    note(f"{case.case_id}_verify_retry", f"{attempt}:{exc!r}")
                    time.sleep(1.0)
                    if attempt == 2:
                        result = CaseResult(
                            case.case_id,
                            False,
                            f"verify error: {exc}",
                            classification="framework_defect",
                        )
            assert result is not None
            if result.classification is None:
                result = CaseResult(
                    result.case_id,
                    result.passed,
                    result.detail,
                    rc=result.rc,
                    evidence=result.evidence,
                    classification="pass" if result.passed else "os_defect",
                )
            ev.cases.append(result)
            note(f"{case.case_id}_result", f"passed={result.passed} {result.detail}")

            for name in list(wait_names) + [
                "stdout",
                "flag",
                "branch",
                "quitmark",
                "after.txt",
                "done.txt",
                "mem_reclaim.bin",
                "mem_big.bin",
                "mem_mark.txt",
            ]:
                try:
                    delete(f"{STAGING}/{name}")
                except Exception:
                    pass

        # Drop cwd away from RAM: drawer, delete staging from Shell, then EndShell.
        shell_line("cd SYS:", verify_substr="cd SYS:")
        time.sleep(0.4)
        shell_line(f"C:Delete {STAGING} ALL", verify_substr="Delete")
        time.sleep(1.0)
        shell_line(f"C:Delete {STAGING} ALL FORCE", verify_substr="Delete")
        time.sleep(0.8)

        type_text("EndShell")
        key("return")
        time.sleep(1.5)
        if _find_shell(ui_tree()) is not None:
            type_text("EndShell")
            key("return")
            time.sleep(1.5)
        if _find_shell(ui_tree()) is not None:
            raise DosRegressionHalt("CLEANUP-FAIL", "Shell still present")
        note("R1_endshell", "shell absent")
        time.sleep(1.0)

        def _rm_tree(path: str) -> None:
            try:
                names = _entry_names(list_dir(path))
            except Exception as exc:
                note("C1_list", f"{path} {exc!r}")
                return
            for n in sorted(names):
                child = f"{path}/{n}"
                try:
                    child_names = _entry_names(list_dir(child))
                except Exception:
                    child_names = set()
                    for attempt in range(4):
                        try:
                            delete(child)
                            break
                        except Exception as exc:
                            note("C1_delete_file", f"{child} attempt={attempt} {exc!r}")
                            time.sleep(0.6)
                    continue
                if child_names:
                    _rm_tree(child)
                for attempt in range(4):
                    try:
                        delete(child)
                        break
                    except Exception as exc:
                        note("C1_delete_node", f"{child} attempt={attempt} {exc!r}")
                        time.sleep(0.6)

        staging_absent = False
        try:
            final_early = _entry_names(list_dir("RAM:"))
        except Exception:
            final_early = {"atest-apollo-regress"}
        if "atest-apollo-regress" not in final_early:
            staging_absent = True
        else:
            _rm_tree(STAGING)
            for attempt in range(5):
                try:
                    delete(STAGING)
                    staging_absent = True
                    break
                except Exception as exc:
                    note("C1_delete_staging", f"attempt={attempt} {exc!r}")
                    time.sleep(0.8)
                    _rm_tree(STAGING)

        final = _entry_names(list_dir("RAM:"))
        note("C2_list", f"names={sorted(final)}")
        staging_absent = "atest-apollo-regress" not in final

        ok, token, suite_rc = suite_summary(ev.cases)
        ev.suite_passed = ok
        ev.output_token = token
        ev.suite_rc = suite_rc
        # Cases finished: return PASS/SUITE_FAIL even if RAM drawer remains locked.
        # Caller (physical runner) reboot-clears volatile staging under ADR-0012.
        if staging_absent:
            ev.outcome = "PASS" if ok else "SUITE_FAIL"
            ev.reason = (
                "all cases passed; staging absent"
                if ok
                else "one or more cases failed; see cases[]"
            )
        else:
            ev.outcome = "PASS" if ok else "SUITE_FAIL"
            ev.reason = (
                ("all cases passed" if ok else "one or more cases failed")
                + "; staging lock residual — reboot-clear required"
            )
            note("C2_staging_lock", "reboot-clear required")
        return ev

    except DosRegressionHalt as halt:
        ev.outcome = halt.outcome
        ev.reason = halt.reason
        ok, token, suite_rc = suite_summary(ev.cases)
        ev.suite_passed = False
        ev.output_token = token
        ev.suite_rc = suite_rc if ev.cases else 10
        return ev
