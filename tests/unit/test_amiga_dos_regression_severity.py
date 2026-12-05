"""Independent AmigaDOS return-code severity labels (rc 10 = ERROR)."""

from atestframework.amiga_dos_regression import (
    RC_ERROR,
    RC_FAILURE,
    RC_OK,
    RC_WARN,
    severity_label,
)


def test_severity_label_classes() -> None:
    assert severity_label(RC_OK) == "OK"
    assert severity_label(4) == "OK"
    assert severity_label(RC_WARN) == "WARN"
    assert severity_label(9) == "WARN"
    assert severity_label(RC_ERROR) == "ERROR"
    assert severity_label(10) == "ERROR"
    assert severity_label(19) == "ERROR"
    assert severity_label(RC_FAILURE) == "FAILURE"
    assert severity_label(20) == "FAILURE"


def test_suite_case_count_and_batches() -> None:
    from atestframework.amiga_dos_regression import CASES

    batches = {c.batch for c in CASES}
    assert batches == {"baseline", "fs_edge", "shell", "script", "lifecycle"}
    assert len(CASES) >= 22
    assert any(c.case_id == "missing_object_error" for c in CASES)
