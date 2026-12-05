"""Run ApolloOS native coverage harness via the proven Shell-route.

Stages ``atest_apolloos_cov`` into ``RAM:atest-apollo-cov/``, invokes once with
``all``, parses independent batch oracles, then cleans up. Classic amiga_exec
refused. Staging-lock residual is recorded separately from suite PASS/FAIL.
"""

from __future__ import annotations

import os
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
    owned_paths: list[str] = field(default_factory=list)
    staging_lock: dict[str, Any] = field(default_factory=dict)
    interim_failures: list[dict[str, Any]] = field(default_factory=list)
    cleanup_verified: bool | None = None
    staging_absent_after: bool | None = None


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
    poll_seconds: float = 90.0,
) -> NativeCoverageEvidence:
    if os.environ.get("AMIGENT_TESTING") != "1":
        raise NativeCoverageHalt("ENV", "AMIGENT_TESTING=1 required")
    if not harness_bytes:
        raise NativeCoverageHalt("ENV", "harness_bytes empty")

    ev = NativeCoverageEvidence()
    drawer = "atest-apollo-cov"
    owned: set[str] = set()

    def note(step: str, detail: str = "") -> None:
        ev.steps.append({"step": step, "detail": detail[:800]})

    def shell_line(text: str, *, verify_substr: str) -> None:
        """Type a Shell command; require positive on-screen verify before Return."""
        type_text(text)
        time.sleep(0.25)
        shown = screen_text()
        if verify_substr not in shown:
            raise NativeCoverageHalt(
                "UNCERTAIN-HALT",
                f"command text {verify_substr!r} not observed before Return",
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

    def _staging_is_ours(contents: set[str]) -> bool:
        # Empty known staging drawer is residue from a prior aborted mkdir.
        if not contents:
            return True
        markers = {
            HARNESS_NAME,
            "suite.done",
            "suite.token",
            "suite.rc",
            "shell.rc",
            "exec.out",
            "dos.out",
        }
        return bool(contents & markers)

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
            if not _staging_is_ours(leftover):
                raise NativeCoverageHalt(
                    "COLLISION",
                    f"leftover {STAGING} present but not session-owned "
                    f"(contents={sorted(leftover)})",
                )
            note("P0_clear_owned_leftover", f"markers={sorted(leftover & {HARNESS_NAME, 'suite.done', 'suite.token', 'suite.rc', 'exec.out', 'dos.out'})}")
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
        ev.owned_paths = sorted(owned)
        note("S1_mkdir_staging")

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

        shell_line("cd RAM:", verify_substr="cd RAM:")

        harness_path = f"{STAGING}/{HARNESS_NAME}"
        write_file(harness_path, harness_bytes)
        owned.add(harness_path)
        ev.owned_paths = sorted(owned)
        note("S2_stage_harness", f"bytes={len(harness_bytes)}")

        shell_line(f"C:Protect {harness_path} +e", verify_substr="Protect")
        time.sleep(0.3)

        invoke = f"{harness_path} all"
        type_text(invoke)
        time.sleep(0.3)
        shown = screen_text()
        if HARNESS_NAME not in shown:
            raise NativeCoverageHalt(
                "UNCERTAIN-HALT",
                "harness invoke text not observed before Return",
            )
        key("return")
        note("S3_invoke", invoke)

        from atestframework.adapt.errors import CommunicationsError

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
            time.sleep(1.0)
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
        type_text(shell_rc_cmd)
        time.sleep(0.25)
        shown_rc = screen_text()
        if "shell.rc" not in shown_rc and "$RC" not in shown_rc:
            raise NativeCoverageHalt(
                "UNCERTAIN-HALT",
                "Shell $RC capture command not observed before Return",
            )
        key("return")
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
        if (
            ev.shell_rc is not None
            and ev.process_rc is not None
            and ev.shell_rc != ev.process_rc
        ):
            ev.interim_failures.append(
                {
                    "kind": "framework_defect",
                    "detail": (
                        f"shell_rc={ev.shell_rc} disagrees with "
                        f"process_rc={ev.process_rc}"
                    ),
                }
            )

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

        ev.batches = batches
        ev.cases = flatten_cases(batches)
        ok, token, suite_rc = suite_summary(batches)
        # Process rc must agree with case verdict when both are present.
        if ok and ev.process_rc is not None and ev.process_rc != 0:
            ok = False
            token = token if token else "ATEST_NATIVE_SUITE_FAIL"
            suite_rc = 10
            ev.interim_failures.append(
                {
                    "kind": "framework_defect",
                    "detail": (
                        f"cases passed but process_rc={ev.process_rc} "
                        "(independent rc disagrees with case verdict)"
                    ),
                }
            )
        if (not ok) and ev.process_rc == 0:
            # Record disagreement; case verdict remains authoritative for token.
            ev.interim_failures.append(
                {
                    "kind": "framework_defect",
                    "detail": "process_rc=0 but case-oracle suite failed",
                }
            )
        ev.suite_passed = ok
        ev.output_token = token
        ev.suite_rc = suite_rc

        # Cleanup: only the positively owned staging drawer for this session.
        if STAGING not in owned:
            raise NativeCoverageHalt(
                "CLEANUP-FAIL", "staging path not session-owned; refusing delete"
            )
        shell_line("cd SYS:", verify_substr="cd SYS:")
        time.sleep(0.4)
        shell_line(f"C:Delete {STAGING} ALL", verify_substr="Delete")
        time.sleep(1.0)
        # Second pass only if owned drawer still present.
        try:
            still = drawer in _entry_names(list_dir("RAM:"))
        except Exception:
            still = True
        if still:
            shell_line(f"C:Delete {STAGING} ALL FORCE", verify_substr="Delete")
            time.sleep(0.8)

        type_text("EndShell")
        time.sleep(0.2)
        shown_end = screen_text()
        if "EndShell" not in shown_end:
            raise NativeCoverageHalt(
                "UNCERTAIN-HALT", "EndShell not observed before Return"
            )
        key("return")
        time.sleep(1.5)
        if _find_shell(ui_tree()) is not None:
            type_text("EndShell")
            time.sleep(0.2)
            if "EndShell" not in screen_text():
                raise NativeCoverageHalt(
                    "UNCERTAIN-HALT", "EndShell retry not observed before Return"
                )
            key("return")
            time.sleep(1.5)
        if _find_shell(ui_tree()) is not None:
            raise NativeCoverageHalt("CLEANUP-FAIL", "Shell still present")
        note("R1_endshell", "shell absent")
        time.sleep(1.0)

        staging_absent = False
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
                    time.sleep(0.8)
                    rm_owned_tree(STAGING)
        ev.owned_paths = sorted(owned)

        final = _entry_names(list_dir("RAM:"))
        note("C2_list", f"names={sorted(final)}")
        staging_absent = drawer not in final
        ev.staging_absent_after = staging_absent
        ev.cleanup_verified = staging_absent and _find_shell(ui_tree()) is None

        if staging_absent:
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
        else:
            ev.staging_lock = {
                "present": True,
                "cleanup_class": "reboot_assisted_recovery_required",
                "reboot_assisted": True,
                "path": STAGING,
                "verified": False,
                "note": "suite result independent of lock residual",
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
