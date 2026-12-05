"""Independent ApolloOS native coverage oracle catalogue and parser."""

from atestframework.apolloos_native_coverage import (
    BATCH_ORDER,
    BATCH_PASS_TOKEN,
    EXPECTED_CASES,
    SUITE_PASS_TOKEN,
    expected_case_count,
    parse_batch_output,
    suite_summary,
)


def test_catalogue_covers_requested_domains() -> None:
    assert set(BATCH_ORDER) == {
        "exec",
        "dos",
        "intuition",
        "graphics",
        "workbench",
    }
    assert expected_case_count() == 29
    assert "exec_task_lifecycle" in EXPECTED_CASES["exec"]
    assert "dos_ioerr_missing" in EXPECTED_CASES["dos"]
    assert "intui_window_close" in EXPECTED_CASES["intuition"]
    assert "gfx_blit_copy" in EXPECTED_CASES["graphics"]
    assert "wb_drawer_icon_present" in EXPECTED_CASES["workbench"]


def test_parse_batch_pass() -> None:
    lines = [f"CASE {cid} PASS" for cid in EXPECTED_CASES["exec"]]
    lines.append(
        f"BATCH exec cases={len(EXPECTED_CASES['exec'])} "
        f"passes={len(EXPECTED_CASES['exec'])} fails=0 {BATCH_PASS_TOKEN}"
    )
    result = parse_batch_output("exec", "\n".join(lines))
    assert result.passed
    assert all(c.passed for c in result.cases)


def test_parse_batch_missing_is_framework_defect() -> None:
    result = parse_batch_output("dos", "CASE dos_fh_write_read PASS\n")
    assert not result.passed
    missing = [c for c in result.cases if c.classification == "framework_defect"]
    assert missing


def test_suite_summary_requires_all_batches() -> None:
    ok_lines = [f"CASE {cid} PASS" for cid in EXPECTED_CASES["exec"]]
    ok_lines.append(
        f"BATCH exec cases={len(EXPECTED_CASES['exec'])} "
        f"passes={len(EXPECTED_CASES['exec'])} fails=0 {BATCH_PASS_TOKEN}"
    )
    one = parse_batch_output("exec", "\n".join(ok_lines))
    ok, token, rc = suite_summary([one])
    assert not ok
    assert token != SUITE_PASS_TOKEN
    assert rc == 10
