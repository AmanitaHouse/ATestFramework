"""ApolloOS native behavioural coverage — independent AmigaOS API oracles.

Expectations come from AmigaOS Exec / dos.library / intuition.library /
graphics.library / icon.library / workbench.library documentation, not from
prior ApolloOS observation replay. Classic / general EXEC is not used; the
harness is invoked via the confined Shell-route.

Classifications:
  pass                 — case matched independent oracle
  framework_defect     — malformed / duplicate / unexpected / missing records
  os_defect_candidate  — harness reported FAIL against oracle (unconfirmed)
  os_defect_confirmed  — harness reported FAIL CONFIRMED (verified API contract)
  inconclusive         — invalid precondition / unsupported oracle (not OS FAIL)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

STAGING = "RAM:atest-apollo-cov"
# Session-owned marker drawer (collision/cleanup). Executable + ARexx use
# explicit RAM:T/ — never execute from RUN_ROOT (program-dir lock).
RUN_ROOT = "RAM:atest-run"
EXEC_SCRATCH = "RAM:T"
HARNESS_NAME = "atest_apolloos_cov"
SUITE_PASS_TOKEN = "ATEST_NATIVE_SUITE_PASS"
SUITE_FAIL_TOKEN = "ATEST_NATIVE_SUITE_FAIL"
BATCH_PASS_TOKEN = "ATEST_NATIVE_BATCH_PASS"
BATCH_FAIL_TOKEN = "ATEST_NATIVE_BATCH_FAIL"

# Independent case catalogue: batch → ordered case ids the harness must report.
# Baseline accepted cases retained; expansion cases appended.
EXPECTED_CASES: dict[str, tuple[str, ...]] = {
    "exec": (
        "exec_mem_alloc_free",
        "exec_mem_clear",
        "exec_msgport",
        "exec_signal_alloc",
        "exec_task_lifecycle",
        "exec_forbid_permit",
        # Expansion
        "exec_msg_putget",
        "exec_task_priority",
        "exec_mem_reclaim_stress",
        "exec_concurrent_workers",
        "exec_alloc_release_cycles",
        "exec_allocmem_fail",
        "exec_signal_free",
        "exec_msg_two_workers",
        "exec_sem_contention",
        "exec_sem_attempt_held",
    ),
    "dos": (
        "dos_fh_write_read",
        "dos_seek",
        "dos_lock_examine",
        "dos_lock_exclusive",
        "dos_ioerr_missing",
        # Expansion
        "dos_lock_contention",
        "dos_shared_concurrent",
        "dos_ioerr_object_in_use",
        # Lifecycle / IPC expansion
        "dos_rename_roundtrip",
        "dos_parent_of_lock",
        "dos_currentdir_restore",
        "dos_duplock",
        "dos_system_echo_rc",
        "dos_exnext_enumerate",
        "dos_setprotection",
        "dos_delete_file",
        "dos_create_delete_dir",
        "dos_setcomment",
        "dos_ioerr_delete_missing",
        "dos_namefromlock",
        "dos_setfiledate",
        "dos_seek_past_eof",
        "dos_read_empty",
        "dos_excl_blocks_delete",
    ),
    "intuition": (
        "intui_openlib",
        "intui_window_create",
        "intui_window_activate",
        "intui_window_resize",
        "intui_window_events",
        "intui_window_close",
        # Expansion
        "intui_gadget_add_remove",
        "intui_gadget_idcmp",
        "intui_menu_strip",
        "intui_menu_idcmp",
        "intui_idcmp_modify",
        # Window / screen lifecycle expansion
        "intui_window_depth",
        "intui_window_move",
        "intui_screen_wb_lock",
        "intui_lockpub_default",
        "intui_refresh_frame",
    ),
    "graphics": (
        "gfx_openlib",
        "gfx_bitmap_alloc",
        "gfx_pixel_roundtrip",
        "gfx_rectfill",
        "gfx_clip_region",
        "gfx_blit_copy",
        # Expansion
        "gfx_layers_clip",
        "gfx_blit_overlap",
        "gfx_multiplane",
        # Bitmap / clipping expansion
        "gfx_scroll_raster",
        "gfx_clip_exterior",
        "gfx_bltclear",
        # RTG/SAGA window oracles: host RGB is independent display oracle;
        # classic ReadPixel remains the RKRM pen contract for depth<=8.
        "gfx_win_bitmap_attrs",
        "gfx_rtg_api_presence",
        "gfx_win_direct_readback",
        "gfx_cgx_map_classify",
        "gfx_win_cgx_readrgb",
        "gfx_cgx_write_oob",
        "gfx_win_host_draw",
        "gfx_win_host_clear",
        "gfx_win_host_clip",
        "gfx_win_host_scroll",
        "gfx_win_host_scroll_neg",
        "gfx_win_host_line",
        "gfx_win_host_text",
        "gfx_win_host_blt",
        "gfx_win_refresh",
        "gfx_win_repeat_transfer",
    ),
    "workbench": (
        "wb_ram_drawer_create",
        "wb_drawer_file_io",
        "wb_icon_openlib",
        "wb_drawer_icon_roundtrip",
        "wb_drawer_enumerate",
        "wb_drawer_icon_present",
        # Expansion
        "wb_appwindow_add_remove",  # SYNTHETIC PutMsg baseline
        "wb_appwindow_os_drop",  # OS-generated Workbench drop + arg identity
        "wb_drawer_lock_interact",
        "wb_volume_lock_examine",
        "wb_file_icon_present",
    ),
    "timer": (
        "timer_msgport",
        "timer_iorequest",
        "timer_open_device",
        "timer_addrequest_vblank",
        "timer_addrequest_repeat",
        "timer_abortio",
        "timer_iocmd_nocmd",
        "timer_close_reclaim",
        "timer_opendevice_badunit",
        "timer_microhz_doio",
    ),
    "asyncio": (
        "async_setup",
        "async_open_timer",
        "async_sendio_waitio",
        "async_checkio_complete",
        "async_overlap_two_requests",
        "async_abortio",
        "async_checkio_pending",
        "async_abort_peer_overlap",
    ),
    "arexx": (
        "arexx_open_rexxsyslib",
        "arexx_find_rexx_port",
        "arexx_script_write",
        "arexx_script_exec",
        "arexx_script_result",
        "arexx_host_port_create",
        "arexx_host_port_find",
        "arexx_host_port_delete",
        "arexx_reclaim",
        "arexx_findport_absent",
        "arexx_ipc_putget_reply",
        "arexx_host_cmd_exchange",
        "arexx_host_cmd_result",
        "arexx_host_cmd_error",
    ),
    "apps": (
        "app_open_intuition",
        "app_window_ephemeral_open",
        "app_window_ephemeral_close",
        "app_systemtags_echo",
        "app_availmem_recovery",
        # Mixed-subsystem / resource recovery expansion
        "app_mixed_window_dos",
        "app_dual_window_lifecycle",
        "app_window_system_overlap",
        "app_mixed_dos_async_window",
        "app_async_cancel",
        "app_cancel_reclaim",
    ),
}

BATCH_ORDER: tuple[str, ...] = (
    "exec",
    "dos",
    "intuition",
    "graphics",
    "workbench",
    "timer",
    "asyncio",
    "arexx",
    "apps",
)

_VALID_STATUS = frozenset({"PASS", "FAIL", "INCONCLUSIVE"})


@dataclass(frozen=True)
class CaseResult:
    case_id: str
    batch: str
    passed: bool
    detail: str
    classification: str | None = None


@dataclass(frozen=True)
class BatchResult:
    batch: str
    passed: bool
    cases: tuple[CaseResult, ...]
    raw: str
    detail: str
    framework_defects: tuple[str, ...] = ()
    os_defect_candidates: tuple[str, ...] = ()
    os_defect_confirmed: tuple[str, ...] = ()
    inconclusive: tuple[str, ...] = ()


@dataclass
class ParseDiagnostics:
    malformed: list[str] = field(default_factory=list)
    duplicates: list[str] = field(default_factory=list)
    unexpected: list[str] = field(default_factory=list)


def _classify_fail(detail: str) -> str:
    tokens = detail.split()
    if tokens and tokens[0] == "CONFIRMED":
        return "os_defect_confirmed"
    return "os_defect_candidate"


def parse_batch_output(batch: str, text: str) -> BatchResult:
    """Parse harness batch output; reject duplicate/unexpected/malformed records."""
    expected = EXPECTED_CASES[batch]
    expected_set = set(expected)
    lines = [
        ln.strip()
        for ln in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    ]
    lines = [ln for ln in lines if ln]
    seen: dict[str, CaseResult] = {}
    diag = ParseDiagnostics()
    batch_tok_ok = False
    batch_tok_fail = False

    for ln in lines:
        if ln.startswith("CASE "):
            parts = ln.split(None, 3)
            if len(parts) < 3:
                diag.malformed.append(ln)
                continue
            cid = parts[1]
            status = parts[2]
            detail = parts[3] if len(parts) > 3 else ""
            if status not in _VALID_STATUS:
                diag.malformed.append(ln)
                continue
            if not cid or any(ch.isspace() for ch in cid):
                diag.malformed.append(ln)
                continue
            if cid in seen:
                diag.duplicates.append(cid)
                continue
            if cid not in expected_set:
                diag.unexpected.append(cid)
                seen[cid] = CaseResult(
                    case_id=cid,
                    batch=batch,
                    passed=False,
                    detail=detail or "unexpected case id",
                    classification="framework_defect",
                )
                continue
            if status == "PASS":
                passed = True
                classification = "pass"
                detail_out = detail or "ok"
            elif status == "INCONCLUSIVE":
                # Not an OS failure — catalogue satisfied without FAIL.
                passed = True
                classification = "inconclusive"
                detail_out = detail or "inconclusive"
            else:
                passed = False
                classification = _classify_fail(detail)
                detail_out = detail or "fail"
            seen[cid] = CaseResult(
                case_id=cid,
                batch=batch,
                passed=passed,
                detail=detail_out,
                classification=classification,
            )
        elif ln.startswith("BATCH "):
            if BATCH_PASS_TOKEN in ln:
                batch_tok_ok = True
            if BATCH_FAIL_TOKEN in ln:
                batch_tok_fail = True
        else:
            # Unknown non-empty lines are malformed harness output.
            diag.malformed.append(ln)

    cases: list[CaseResult] = []
    missing: list[str] = []
    for cid in expected:
        if cid not in seen:
            missing.append(cid)
            cases.append(
                CaseResult(
                    cid,
                    batch,
                    False,
                    "missing from harness output",
                    classification="framework_defect",
                )
            )
        else:
            cases.append(seen[cid])

    # Append unexpected (already classified) after catalogue order.
    for cid in sorted(set(seen) - expected_set):
        cases.append(seen[cid])

    framework_bits: list[str] = []
    if diag.malformed:
        framework_bits.append(f"malformed={diag.malformed}")
    if diag.duplicates:
        framework_bits.append(f"duplicates={diag.duplicates}")
    if diag.unexpected:
        framework_bits.append(f"unexpected={diag.unexpected}")
    if missing:
        framework_bits.append(f"missing={missing}")
    if not batch_tok_ok and not batch_tok_fail:
        framework_bits.append("batch token absent")
    if batch_tok_ok and batch_tok_fail:
        framework_bits.append("conflicting batch tokens")

    candidates = tuple(
        c.case_id for c in cases if c.classification == "os_defect_candidate"
    )
    confirmed = tuple(
        c.case_id for c in cases if c.classification == "os_defect_confirmed"
    )
    framework_defects = tuple(
        c.case_id for c in cases if c.classification == "framework_defect"
    )
    inconclusive = tuple(
        c.case_id for c in cases if c.classification == "inconclusive"
    )

    catalogue_ok = (
        not missing
        and not diag.malformed
        and not diag.duplicates
        and not diag.unexpected
        and (batch_tok_ok or batch_tok_fail)
        and not (batch_tok_ok and batch_tok_fail)
    )
    cases_ok = all(
        c.passed
        and c.classification in {"pass", "inconclusive"}
        for c in cases
        if c.case_id in expected_set
    )
    all_pass = catalogue_ok and cases_ok and batch_tok_ok and not confirmed and not candidates

    detail_parts = list(framework_bits)
    if candidates:
        detail_parts.append(f"os_defect_candidates={list(candidates)}")
    if confirmed:
        detail_parts.append(f"os_defect_confirmed={list(confirmed)}")
    if inconclusive:
        detail_parts.append(f"inconclusive={list(inconclusive)}")

    return BatchResult(
        batch=batch,
        passed=all_pass,
        cases=tuple(cases),
        raw=text,
        detail="; ".join(detail_parts) if detail_parts else "batch matched catalogue",
        framework_defects=framework_defects,
        os_defect_candidates=candidates,
        os_defect_confirmed=confirmed,
        inconclusive=inconclusive,
    )


def suite_summary(batches: list[BatchResult]) -> tuple[bool, str, int]:
    """Suite verdict from case oracles only (not process return code)."""
    if not batches or len(batches) != len(BATCH_ORDER):
        return False, SUITE_FAIL_TOKEN, 10
    if all(b.passed for b in batches):
        return True, SUITE_PASS_TOKEN, 0
    return False, SUITE_FAIL_TOKEN, 10


def expected_case_count() -> int:
    return sum(len(v) for v in EXPECTED_CASES.values())


def flatten_cases(batches: list[BatchResult]) -> list[CaseResult]:
    out: list[CaseResult] = []
    for b in batches:
        out.extend(b.cases)
    return out


def parse_process_rc(text: str) -> int | None:
    """Parse harness-written process return code (independent of case verdicts)."""
    body = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not body:
        return None
    line = body.split("\n", 1)[0].strip()
    try:
        return int(line)
    except ValueError:
        return None


def oracle_basis() -> dict[str, Any]:
    return {
        "exec": (
            "AmigaOS Exec; WaitPort IPC; concurrent worker Signals; "
            "repeated AllocMem/FreeMem with AvailMem recovery"
        ),
        "dos": (
            "dos.library; competing locks require ERROR_OBJECT_IN_USE; "
            "Delete under exclusive → IoErr 202"
        ),
        "intuition": (
            "IDCMP GetMsg delivery; OS-generated close-gadget IDCMP_CLOSEWINDOW "
            "and MENUPICK via host input (distinct from structural add/remove "
            "and from SYNTHETIC PutMsg)"
        ),
        "graphics": (
            "clipped interior/exterior offscreen pixels; Layers InstallClipRegion "
            "+ ClipRect; RTG/SAGA window oracles via friend-bitmap blit-back "
            "(direct window ReadPixel may be INCONCLUSIVE)"
        ),
        "workbench": (
            "SYNTHETIC AppMessage injection (tagged SYNTHETIC) distinct from "
            "OS-generated AppWindow drop (am_NumArgs>=1 + wa_Name identity, "
            "tagged OS_GENERATED)"
        ),
        "timer": "timer.device OpenDevice; TR_ADDREQUEST DoIO; CloseDevice reclaim",
        "asyncio": "SendIO/CheckIO/WaitIO/AbortIO overlapping timer requests",
        "arexx": (
            "rexxsyslib.library; RexxMast ensure; rx script SAY assertion; "
            "ephemeral host MsgPort; honest AvailMem reclaim (no inflated slack)"
        ),
        "apps": (
            "ephemeral Intuition window open/close; SystemTags Echo; AvailMem "
            "recovery (non-persistent)"
        ),
        "not": "ApolloOS observation replay; not classic amiga_exec",
        "classification": {
            "os_defect_candidate": "single-run oracle FAIL",
            "os_defect_confirmed": "FAIL CONFIRMED from harness API contract",
            "framework_defect": "malformed/duplicate/unexpected/missing records",
            "inconclusive": "invalid precondition / unsupported oracle path",
        },
    }
