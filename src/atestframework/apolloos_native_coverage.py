"""ApolloOS native behavioural coverage — independent AmigaOS API oracles.

Expectations come from AmigaOS Exec / dos.library / intuition.library /
graphics.library / icon.library documentation, not from prior ApolloOS
observation replay. Classic / general EXEC is not used; the harness is
invoked via the confined Shell-route.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

STAGING = "RAM:atest-apollo-cov"
HARNESS_NAME = "atest_apolloos_cov"
SUITE_PASS_TOKEN = "ATEST_NATIVE_SUITE_PASS"
SUITE_FAIL_TOKEN = "ATEST_NATIVE_SUITE_FAIL"
BATCH_PASS_TOKEN = "ATEST_NATIVE_BATCH_PASS"

# Independent case catalogue: batch → ordered case ids the harness must report.
EXPECTED_CASES: dict[str, tuple[str, ...]] = {
    "exec": (
        "exec_mem_alloc_free",
        "exec_mem_clear",
        "exec_msgport",
        "exec_signal_alloc",
        "exec_task_lifecycle",
        "exec_forbid_permit",
    ),
    "dos": (
        "dos_fh_write_read",
        "dos_seek",
        "dos_lock_examine",
        "dos_lock_exclusive",
        "dos_ioerr_missing",
    ),
    "intuition": (
        "intui_openlib",
        "intui_window_create",
        "intui_window_activate",
        "intui_window_resize",
        "intui_window_events",
        "intui_window_close",
    ),
    "graphics": (
        "gfx_openlib",
        "gfx_bitmap_alloc",
        "gfx_pixel_roundtrip",
        "gfx_rectfill",
        "gfx_clip_region",
        "gfx_blit_copy",
    ),
    "workbench": (
        "wb_ram_drawer_create",
        "wb_drawer_file_io",
        "wb_icon_openlib",
        "wb_drawer_icon_roundtrip",
        "wb_drawer_enumerate",
        "wb_drawer_icon_present",
    ),
}

BATCH_ORDER: tuple[str, ...] = (
    "exec",
    "dos",
    "intuition",
    "graphics",
    "workbench",
)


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


def parse_batch_output(batch: str, text: str) -> BatchResult:
    """Parse harness batch output against the independent case catalogue."""
    expected = EXPECTED_CASES[batch]
    lines = [ln.strip() for ln in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    lines = [ln for ln in lines if ln]
    seen: dict[str, CaseResult] = {}
    batch_tok_ok = False
    for ln in lines:
        if ln.startswith("CASE "):
            parts = ln.split(None, 3)
            # CASE id PASS | CASE id FAIL [detail]
            if len(parts) < 3:
                continue
            cid = parts[1]
            status = parts[2]
            detail = parts[3] if len(parts) > 3 else ""
            passed = status == "PASS"
            seen[cid] = CaseResult(
                case_id=cid,
                batch=batch,
                passed=passed,
                detail=detail or ("ok" if passed else "fail"),
                classification="pass" if passed else "os_defect",
            )
        elif ln.startswith("BATCH ") and BATCH_PASS_TOKEN in ln:
            batch_tok_ok = True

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

    extras = sorted(set(seen) - set(expected))
    detail_parts: list[str] = []
    if missing:
        detail_parts.append(f"missing={missing}")
    if extras:
        detail_parts.append(f"extras={extras}")
    if not batch_tok_ok:
        detail_parts.append("batch token absent")

    all_pass = (
        bool(cases)
        and all(c.passed for c in cases)
        and not missing
        and batch_tok_ok
    )
    return BatchResult(
        batch=batch,
        passed=all_pass,
        cases=tuple(cases),
        raw=text,
        detail="; ".join(detail_parts) if detail_parts else "batch matched catalogue",
    )


def suite_summary(batches: list[BatchResult]) -> tuple[bool, str, int]:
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


def oracle_basis() -> dict[str, Any]:
    return {
        "exec": "AmigaOS Exec AllocMem/FreeMem, CreateMsgPort, AllocSignal, CreateTask, Forbid/Permit",
        "dos": "dos.library Open/Read/Write/Seek/Lock/Examine/IoErr (ERROR_OBJECT_NOT_FOUND=205)",
        "intuition": "intuition.library OpenWindowTags, ActivateWindow, SizeWindow, IDCMP, CloseWindow",
        "graphics": "graphics.library AllocBitMap, WritePixel/ReadPixel, RectFill, BltBitMap",
        "workbench": "RAM: drawer CreateDir, file I/O, icon.library PutDiskObject/GetDiskObject",
        "not": "ApolloOS observation replay; not classic amiga_exec",
    }
