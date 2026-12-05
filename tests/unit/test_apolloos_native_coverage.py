"""Independent ApolloOS native coverage oracle catalogue and parser."""

from atestframework.apolloos_native_coverage import (
    BATCH_ORDER,
    BATCH_PASS_TOKEN,
    EXPECTED_CASES,
    SUITE_PASS_TOKEN,
    expected_case_count,
    parse_batch_output,
    parse_process_rc,
    suite_summary,
)


def test_catalogue_covers_requested_domains() -> None:
    # Campaign catalogue: prior 48 + timer/asyncio/arexx/apps.
    assert expected_case_count() >= 48
    assert set(BATCH_ORDER) >= {
        "exec",
        "dos",
        "intuition",
        "graphics",
        "workbench",
        "timer",
        "asyncio",
        "arexx",
        "apps",
    }
    assert "exec_concurrent_workers" in EXPECTED_CASES["exec"]
    assert "timer_open_device" in EXPECTED_CASES["timer"]
    assert "async_sendio_waitio" in EXPECTED_CASES["asyncio"]
    assert "arexx_open_rexxsyslib" in EXPECTED_CASES["arexx"]
    assert "arexx_script_exec" in EXPECTED_CASES["arexx"]
    assert "arexx_script_result" in EXPECTED_CASES["arexx"]
    assert "app_systemtags_echo" in EXPECTED_CASES["apps"]
    assert "app_mixed_window_dos" in EXPECTED_CASES["apps"]
    assert "wb_appwindow_os_drop" in EXPECTED_CASES["workbench"]
    assert "dos_system_echo_rc" in EXPECTED_CASES["dos"]
    assert "intui_screen_wb_lock" in EXPECTED_CASES["intuition"]
    assert "gfx_scroll_raster" in EXPECTED_CASES["graphics"]
    assert "gfx_win_host_draw" in EXPECTED_CASES["graphics"]
    assert "gfx_win_bitmap_attrs" in EXPECTED_CASES["graphics"]
    assert "gfx_rtg_api_presence" in EXPECTED_CASES["graphics"]
    assert "gfx_win_cgx_readrgb" in EXPECTED_CASES["graphics"]
    assert "gfx_cgx_map_classify" in EXPECTED_CASES["graphics"]
    assert "gfx_cgx_write_oob" in EXPECTED_CASES["graphics"]
    assert "dos_namefromlock" in EXPECTED_CASES["dos"]
    assert "dos_seek_past_eof" in EXPECTED_CASES["dos"]
    assert "exec_signal_free" in EXPECTED_CASES["exec"]
    assert "exec_msg_two_workers" in EXPECTED_CASES["exec"]
    assert "timer_microhz_doio" in EXPECTED_CASES["timer"]
    assert "async_checkio_pending" in EXPECTED_CASES["asyncio"]
    assert "async_abort_peer_overlap" in EXPECTED_CASES["asyncio"]
    assert "timer_iocmd_nocmd" in EXPECTED_CASES["timer"]
    assert "arexx_ipc_putget_reply" in EXPECTED_CASES["arexx"]
    assert "arexx_host_cmd_exchange" in EXPECTED_CASES["arexx"]
    assert "arexx_host_cmd_result" in EXPECTED_CASES["arexx"]
    assert "arexx_host_cmd_error" in EXPECTED_CASES["arexx"]
    assert "exec_sem_contention" in EXPECTED_CASES["exec"]
    assert "exec_sem_attempt_held" in EXPECTED_CASES["exec"]
    assert "gfx_win_repeat_transfer" in EXPECTED_CASES["graphics"]
    assert "app_mixed_dos_async_window" in EXPECTED_CASES["apps"]
    assert "app_async_cancel" in EXPECTED_CASES["apps"]
    assert "app_cancel_reclaim" in EXPECTED_CASES["apps"]
    assert expected_case_count() >= 118


def test_inconclusive_is_not_os_defect() -> None:
    lines = [f"CASE {cid} PASS" for cid in EXPECTED_CASES["graphics"][:-1]]
    lines.append(
        f"CASE {EXPECTED_CASES['graphics'][-1]} INCONCLUSIVE RTG_precondition"
    )
    lines.append(
        f"BATCH graphics cases={len(EXPECTED_CASES['graphics'])} "
        f"passes={len(EXPECTED_CASES['graphics']) - 1} fails=0 {BATCH_PASS_TOKEN}"
    )
    result = parse_batch_output("graphics", "\n".join(lines))
    assert result.passed
    assert EXPECTED_CASES["graphics"][-1] in result.inconclusive
    assert not result.os_defect_candidates


def _pass_batch(batch: str) -> str:
    lines = [f"CASE {cid} PASS" for cid in EXPECTED_CASES[batch]]
    lines.append(
        f"BATCH {batch} cases={len(EXPECTED_CASES[batch])} "
        f"passes={len(EXPECTED_CASES[batch])} fails=0 {BATCH_PASS_TOKEN}"
    )
    return "\n".join(lines)


def test_parse_batch_pass() -> None:
    result = parse_batch_output("exec", _pass_batch("exec"))
    assert result.passed
    assert all(c.passed for c in result.cases)
    assert not result.os_defect_candidates
    assert not result.framework_defects


def test_parse_batch_missing_is_framework_defect() -> None:
    result = parse_batch_output("dos", "CASE dos_fh_write_read PASS\n")
    assert not result.passed
    missing = [c for c in result.cases if c.classification == "framework_defect"]
    assert missing


def test_parse_rejects_duplicate_and_unexpected() -> None:
    lines = [f"CASE {cid} PASS" for cid in EXPECTED_CASES["exec"]]
    lines.append(f"CASE {EXPECTED_CASES['exec'][0]} PASS")
    lines.append("CASE not_in_catalogue PASS")
    lines.append(
        f"BATCH exec cases=0 passes=0 fails=0 {BATCH_PASS_TOKEN}"
    )
    result = parse_batch_output("exec", "\n".join(lines))
    assert not result.passed
    assert "duplicates=" in result.detail or EXPECTED_CASES["exec"][0] in result.detail
    assert any(c.case_id == "not_in_catalogue" for c in result.cases)
    assert any(c.classification == "framework_defect" for c in result.cases)


def test_parse_rejects_malformed() -> None:
    result = parse_batch_output(
        "dos",
        "CASE only_two_fields\nCASE dos_fh_write_read YEAH\nBATCH dos x\n",
    )
    assert not result.passed
    assert "malformed=" in result.detail


def test_fail_is_candidate_unless_confirmed() -> None:
    lines = [f"CASE {cid} PASS" for cid in EXPECTED_CASES["dos"][:-1]]
    lines.append(f"CASE {EXPECTED_CASES['dos'][-1]} FAIL reason")
    lines.append(f"BATCH dos cases=1 passes=0 fails=1 ATEST_NATIVE_BATCH_FAIL")
    result = parse_batch_output("dos", "\n".join(lines))
    assert not result.passed
    assert EXPECTED_CASES["dos"][-1] in result.os_defect_candidates
    assert not result.os_defect_confirmed

    lines2 = [f"CASE {cid} PASS" for cid in EXPECTED_CASES["dos"][:-1]]
    lines2.append(f"CASE {EXPECTED_CASES['dos'][-1]} FAIL CONFIRMED contract")
    lines2.append(f"BATCH dos cases=1 passes=0 fails=1 ATEST_NATIVE_BATCH_FAIL")
    result2 = parse_batch_output("dos", "\n".join(lines2))
    assert EXPECTED_CASES["dos"][-1] in result2.os_defect_confirmed


def test_process_rc_independent_parse() -> None:
    assert parse_process_rc("0\n") == 0
    assert parse_process_rc("10\r\n") == 10
    assert parse_process_rc("nope") is None


def test_suite_summary_requires_all_batches() -> None:
    one = parse_batch_output("exec", _pass_batch("exec"))
    ok, token, rc = suite_summary([one])
    assert not ok
    assert token != SUITE_PASS_TOKEN
    assert rc == 10
