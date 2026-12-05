"""Small ApolloOS AmigaDOS regression suite — independent oracles.

Each case uses bounded RAM: staging, absolute C: commands where applicable,
and host-side expected results independent of AmiGent diagnostics.
Classic / general EXEC is not used.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from atestframework.amiga_dos_oracle import (
    ORACLE_COMMAND_ABSOLUTE,
    ORACLE_RC,
    ORACLE_STDOUT,
    evaluate_oracle_capture,
    normalise_amiga_dos_stdout,
)

STAGING = "RAM:atest-apollo-regress"
SHELL_CWD = "RAM:"


@dataclass(frozen=True)
class CaseResult:
    case_id: str
    passed: bool
    detail: str
    rc: int | None = None
    evidence: dict[str, Any] | None = None


@dataclass(frozen=True)
class RegressionCase:
    case_id: str
    title: str
    script: str
    # Host checks after script completes (channel list/read). May raise or return detail.
    verify: Callable[..., CaseResult]


def _script_rc_tail() -> str:
    return (
        "IF WARN\n"
        f"Echo >{STAGING}/rc 10\n"
        "ELSE\n"
        f"Echo >{STAGING}/rc 0\n"
        "ENDIF\n"
    )


def case_echo_output_rc() -> RegressionCase:
    script = (
        f"{ORACLE_COMMAND_ABSOLUTE} >{STAGING}/stdout\n"
        + _script_rc_tail()
    )

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        raw = read_text(f"{STAGING}/stdout")
        rc = int(normalise_amiga_dos_stdout(read_text(f"{STAGING}/rc")).strip())
        ok, detail = evaluate_oracle_capture(raw, rc)
        return CaseResult(
            "echo_output_rc",
            ok,
            detail,
            rc=rc,
            evidence={"stdout": normalise_amiga_dos_stdout(raw), "rc": rc},
        )

    return RegressionCase(
        "echo_output_rc",
        "C:Echo output and return-code (locked oracle)",
        script,
        verify,
    )


def case_file_create_read_copy() -> RegressionCase:
    body = "ATEST_FILE_BODY"
    script = (
        f"C:Echo {body} >{STAGING}/a.txt\n"
        "IF WARN\n"
        f"Echo >{STAGING}/rc 10\n"
        "ELSE\n"
        f"C:Copy {STAGING}/a.txt {STAGING}/b.txt\n"
        "IF WARN\n"
        f"Echo >{STAGING}/rc 10\n"
        "ELSE\n"
        f"Echo >{STAGING}/rc 0\n"
        "ENDIF\n"
        "ENDIF\n"
    )

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        rc = int(normalise_amiga_dos_stdout(read_text(f"{STAGING}/rc")).strip())
        a = normalise_amiga_dos_stdout(read_text(f"{STAGING}/a.txt"))
        b = normalise_amiga_dos_stdout(read_text(f"{STAGING}/b.txt"))
        if rc != 0:
            return CaseResult("file_create_read_copy", False, f"rc={rc}", rc=rc)
        if a != body:
            return CaseResult(
                "file_create_read_copy", False, f"a.txt={a!r} want {body!r}", rc=rc
            )
        if b != body:
            return CaseResult(
                "file_create_read_copy", False, f"b.txt={b!r} want {body!r}", rc=rc
            )
        return CaseResult(
            "file_create_read_copy",
            True,
            "create/read/copy matched",
            rc=rc,
            evidence={"a": a, "b": b, "rc": rc},
        )

    return RegressionCase(
        "file_create_read_copy",
        "RAM file create, read and copy",
        script,
        verify,
    )


def case_file_rename_delete() -> RegressionCase:
    script = (
        f"C:Echo ATEST_RENAME >{STAGING}/old.txt\n"
        "IF WARN\n"
        f"Echo >{STAGING}/rc 10\n"
        "ELSE\n"
        f"C:Rename {STAGING}/old.txt {STAGING}/new.txt\n"
        "IF WARN\n"
        f"Echo >{STAGING}/rc 10\n"
        "ELSE\n"
        f"C:Delete {STAGING}/new.txt\n"
        "IF WARN\n"
        f"Echo >{STAGING}/rc 10\n"
        "ELSE\n"
        f"Echo >{STAGING}/rc 0\n"
        "ENDIF\n"
        "ENDIF\n"
        "ENDIF\n"
    )

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        rc = int(normalise_amiga_dos_stdout(read_text(f"{STAGING}/rc")).strip())
        names = set()
        listing = list_dir(STAGING)
        if isinstance(listing, list):
            for item in listing:
                if isinstance(item, dict) and "name" in item:
                    names.add(str(item["name"]))
                else:
                    names.add(str(item))
        if rc != 0:
            return CaseResult("file_rename_delete", False, f"rc={rc}", rc=rc)
        if "old.txt" in names:
            return CaseResult(
                "file_rename_delete", False, "old.txt still present after rename", rc=rc
            )
        if "new.txt" in names:
            return CaseResult(
                "file_rename_delete", False, "new.txt still present after delete", rc=rc
            )
        return CaseResult(
            "file_rename_delete",
            True,
            "rename then delete left neither name",
            rc=rc,
            evidence={"names": sorted(names), "rc": rc},
        )

    return RegressionCase(
        "file_rename_delete",
        "File rename and deletion",
        script,
        verify,
    )


def case_dir_create_enumerate() -> RegressionCase:
    script = (
        f"C:MakeDir {STAGING}/sub\n"
        "IF WARN\n"
        f"Echo >{STAGING}/rc 10\n"
        "ELSE\n"
        f"C:Echo ATEST_DIR_FILE >{STAGING}/sub/f.txt\n"
        "IF WARN\n"
        f"Echo >{STAGING}/rc 10\n"
        "ELSE\n"
        f"Echo >{STAGING}/rc 0\n"
        "ENDIF\n"
        "ENDIF\n"
    )

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        rc = int(normalise_amiga_dos_stdout(read_text(f"{STAGING}/rc")).strip())
        names = set()
        listing = list_dir(f"{STAGING}/sub")
        if isinstance(listing, list):
            for item in listing:
                if isinstance(item, dict) and "name" in item:
                    names.add(str(item["name"]))
                else:
                    names.add(str(item))
        body = normalise_amiga_dos_stdout(read_text(f"{STAGING}/sub/f.txt"))
        if rc != 0:
            return CaseResult("dir_create_enumerate", False, f"rc={rc}", rc=rc)
        if "f.txt" not in names:
            return CaseResult(
                "dir_create_enumerate",
                False,
                f"f.txt missing from enumeration {sorted(names)}",
                rc=rc,
            )
        if body != "ATEST_DIR_FILE":
            return CaseResult(
                "dir_create_enumerate", False, f"f.txt body={body!r}", rc=rc
            )
        return CaseResult(
            "dir_create_enumerate",
            True,
            "directory created and enumerated",
            rc=rc,
            evidence={"names": sorted(names), "body": body, "rc": rc},
        )

    return RegressionCase(
        "dir_create_enumerate",
        "Directory creation and enumeration",
        script,
        verify,
    )


def case_missing_object_error() -> RegressionCase:
    # C:Delete of a missing object is expected to set WARN/ERROR (non-interactive).
    # Avoid C:Type here: missing files can open requesters / hang Shell scripts.
    script = (
        f"C:Delete {STAGING}/no-such-file\n"
        "IF WARN\n"
        f"Echo >{STAGING}/rc 10\n"
        "ELSE\n"
        "IF ERROR\n"
        f"Echo >{STAGING}/rc 20\n"
        "ELSE\n"
        f"Echo >{STAGING}/rc 0\n"
        "ENDIF\n"
        "ENDIF\n"
    )

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        rc = int(normalise_amiga_dos_stdout(read_text(f"{STAGING}/rc")).strip())
        # Negative assertion: success class must NOT occur.
        if rc == 0:
            return CaseResult(
                "missing_object_error",
                False,
                "expected non-zero rc for missing object; got 0",
                rc=rc,
            )
        if rc not in {10, 20}:
            return CaseResult(
                "missing_object_error",
                False,
                f"unexpected rc class {rc}",
                rc=rc,
            )
        return CaseResult(
            "missing_object_error",
            True,
            f"missing object yielded non-zero rc={rc}",
            rc=rc,
            evidence={"rc": rc},
        )

    return RegressionCase(
        "missing_object_error",
        "Expected error for missing object (Delete)",
        script,
        verify,
    )


CASES: tuple[RegressionCase, ...] = (
    case_echo_output_rc(),
    case_file_create_read_copy(),
    case_file_rename_delete(),
    case_dir_create_enumerate(),
    case_missing_object_error(),
)

SUITE_PASS_TOKEN = "ATEST_DOS_SUITE_PASS"
SUITE_FAIL_TOKEN = "ATEST_DOS_SUITE_FAIL"


def suite_summary(results: list[CaseResult]) -> tuple[bool, str, int]:
    """Return (all_passed, output_token, suite_rc)."""
    if not results:
        return False, SUITE_FAIL_TOKEN, 10
    if all(r.passed for r in results):
        return True, SUITE_PASS_TOKEN, ORACLE_RC
    return False, SUITE_FAIL_TOKEN, 10
