"""ApolloOS AmigaDOS regression suite — independent AmigaDOS oracles.

Expected results are taken from AmigaOS / AmigaDOS documentation
(return-code classes, IF/EXISTS/FAILAT, case-insensitive names), not from
prior ApolloOS observations. Classic / general EXEC is not used.

Return-code classes (AmigaOS Manual — Using Scripts):
  0–4 OK, 5–9 WARN, 10–19 ERROR, 20+ FAILURE.
Default script FAILAT is 10 (ERROR aborts unless raised).

Echo keyword pitfall: FIRST/LEN/NOLINE are Echo options — never use them as
bare Echo strings (AmigaDOS Echo command reference).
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

# Documented AmigaDOS return-code severity classes.
RC_OK = 0
RC_WARN = 5
RC_ERROR = 10
RC_FAILURE = 20


def severity_label(rc: int) -> str:
    if rc <= 4:
        return "OK"
    if rc <= 9:
        return "WARN"
    if rc <= 19:
        return "ERROR"
    return "FAILURE"


@dataclass(frozen=True)
class CaseResult:
    case_id: str
    passed: bool
    detail: str
    rc: int | None = None
    evidence: dict[str, Any] | None = None
    classification: str | None = None  # os_defect | framework_defect | pass | skip


@dataclass(frozen=True)
class RegressionCase:
    case_id: str
    title: str
    batch: str
    script: str
    verify: Callable[..., CaseResult]
    preseed: Callable[..., None] | None = None
    done_names: tuple[str, ...] = ()


def _rc_name(case_id: str) -> str:
    return f"{case_id}.rc"


def _rc_path(case_id: str) -> str:
    return f"{STAGING}/{_rc_name(case_id)}"


def _names(listing: Any) -> set[str]:
    out: set[str] = set()
    if isinstance(listing, list):
        for item in listing:
            if isinstance(item, dict) and "name" in item:
                out.add(str(item["name"]))
            else:
                out.add(str(item))
    return out


def _read_rc(read_text, case_id: str) -> int:
    return int(normalise_amiga_dos_stdout(read_text(_rc_path(case_id))).strip())


def _rc_class_tail(case_id: str, *, failat: int = 25) -> str:
    """Map prior command RC into written 0/5/10/20 with FAILAT raised so IF ERROR works."""
    path = _rc_path(case_id)
    return (
        f"FAILAT {failat}\n"
        "IF FAIL\n"
        f"Echo >{path} {RC_FAILURE}\n"
        "ELSE\n"
        "IF ERROR\n"
        f"Echo >{path} {RC_ERROR}\n"
        "ELSE\n"
        "IF WARN\n"
        f"Echo >{path} {RC_WARN}\n"
        "ELSE\n"
        f"Echo >{path} {RC_OK}\n"
        "ENDIF\n"
        "ENDIF\n"
        "ENDIF\n"
    )


def _ok_tail(case_id: str) -> str:
    path = _rc_path(case_id)
    return (
        "IF WARN\n"
        f"Echo >{path} {RC_ERROR}\n"
        "ELSE\n"
        f"Echo >{path} {RC_OK}\n"
        "ENDIF\n"
    )


def _done(case_id: str) -> tuple[str, ...]:
    return (_rc_name(case_id),)


# ---------------------------------------------------------------------------
# Batch 0 — baseline
# ---------------------------------------------------------------------------


def case_echo_output_rc() -> RegressionCase:
    cid = "echo_output_rc"
    script = f"{ORACLE_COMMAND_ABSOLUTE} >{STAGING}/stdout\n" + _ok_tail(cid)

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        raw = read_text(f"{STAGING}/stdout")
        rc = _read_rc(read_text, cid)
        ok, detail = evaluate_oracle_capture(raw, rc)
        return CaseResult(
            cid,
            ok,
            detail,
            rc=rc,
            evidence={"stdout": normalise_amiga_dos_stdout(raw), "rc": rc},
            classification="pass" if ok else "os_defect",
        )

    return RegressionCase(
        cid,
        "C:Echo output and return-code (locked oracle)",
        "baseline",
        script,
        verify,
        done_names=_done(cid),
    )


def case_file_create_read_copy() -> RegressionCase:
    cid = "file_create_read_copy"
    body = "ATEST_FILE_BODY"
    script = (
        f"C:Echo {body} >{STAGING}/a.txt\n"
        "IF WARN\n"
        f"Echo >{_rc_path(cid)} {RC_ERROR}\n"
        "ELSE\n"
        f"C:Copy {STAGING}/a.txt {STAGING}/b.txt\n"
        + _ok_tail(cid)
        + "ENDIF\n"
    )

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        rc = _read_rc(read_text, cid)
        a = normalise_amiga_dos_stdout(read_text(f"{STAGING}/a.txt"))
        b = normalise_amiga_dos_stdout(read_text(f"{STAGING}/b.txt"))
        if rc != 0 or a != body or b != body:
            return CaseResult(
                cid,
                False,
                f"rc={rc} a={a!r} b={b!r}",
                rc=rc,
                classification="os_defect",
            )
        return CaseResult(
            cid,
            True,
            "create/read/copy matched",
            rc=rc,
            evidence={"a": a, "b": b, "rc": rc},
            classification="pass",
        )

    return RegressionCase(
        cid,
        "RAM file create, read and copy",
        "baseline",
        script,
        verify,
        done_names=_done(cid),
    )


def case_file_rename_delete() -> RegressionCase:
    cid = "file_rename_delete"
    script = (
        f"C:Echo ATEST_RENAME >{STAGING}/old.txt\n"
        "IF WARN\n"
        f"Echo >{_rc_path(cid)} {RC_ERROR}\n"
        "ELSE\n"
        f"C:Rename {STAGING}/old.txt {STAGING}/new.txt\n"
        "IF WARN\n"
        f"Echo >{_rc_path(cid)} {RC_ERROR}\n"
        "ELSE\n"
        f"C:Delete {STAGING}/new.txt\n"
        + _ok_tail(cid)
        + "ENDIF\nENDIF\n"
    )

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        rc = _read_rc(read_text, cid)
        names = _names(list_dir(STAGING))
        ok = rc == 0 and "old.txt" not in names and "new.txt" not in names
        return CaseResult(
            cid,
            ok,
            "rename then delete left neither name" if ok else f"rc={rc} names={sorted(names)}",
            rc=rc,
            evidence={"names": sorted(names), "rc": rc},
            classification="pass" if ok else "os_defect",
        )

    return RegressionCase(
        cid,
        "File rename and deletion",
        "baseline",
        script,
        verify,
        done_names=_done(cid),
    )


def case_dir_create_enumerate() -> RegressionCase:
    cid = "dir_create_enumerate"
    script = (
        f"C:MakeDir {STAGING}/sub\n"
        "IF WARN\n"
        f"Echo >{_rc_path(cid)} {RC_ERROR}\n"
        "ELSE\n"
        f"C:Echo ATEST_DIR_FILE >{STAGING}/sub/f.txt\n"
        + _ok_tail(cid)
        + "ENDIF\n"
    )

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        rc = _read_rc(read_text, cid)
        names = _names(list_dir(f"{STAGING}/sub"))
        body = normalise_amiga_dos_stdout(read_text(f"{STAGING}/sub/f.txt"))
        ok = rc == 0 and "f.txt" in names and body == "ATEST_DIR_FILE"
        return CaseResult(
            cid,
            ok,
            "directory created and enumerated" if ok else f"rc={rc} names={sorted(names)} body={body!r}",
            rc=rc,
            evidence={"names": sorted(names), "body": body, "rc": rc},
            classification="pass" if ok else "os_defect",
        )

    return RegressionCase(
        cid,
        "Directory creation and enumeration",
        "baseline",
        script,
        verify,
        done_names=_done(cid),
    )


def case_missing_object_error() -> RegressionCase:
    # Independent AmigaDOS:
    # - Delete of a missing object → non-zero (commonly WARN=5 or ERROR=10).
    # - Copy of a missing source → non-zero (ERROR/FAILURE class).
    # rc 10 severity label is ERROR (not WARN).
    cid = "missing_object_error"
    script = (
        "FAILAT 25\n"
        f"C:Delete {STAGING}/no-such-file\n"
        "IF WARN\n"
        f"Echo >{STAGING}/miss_del NONZERO\n"
        "ELSE\n"
        f"Echo >{STAGING}/miss_del ZERO\n"
        "ENDIF\n"
        f"C:Copy {STAGING}/no-such-src {STAGING}/no-such-dst\n"
        "IF WARN\n"
        f"Echo >{STAGING}/miss_copy NONZERO\n"
        f"Echo >{_rc_path(cid)} {RC_ERROR}\n"
        "ELSE\n"
        f"Echo >{STAGING}/miss_copy ZERO\n"
        f"Echo >{_rc_path(cid)} {RC_OK}\n"
        "ENDIF\n"
    )

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        rc = _read_rc(read_text, cid)
        try:
            del_flag = normalise_amiga_dos_stdout(read_text(f"{STAGING}/miss_del"))
        except Exception:
            del_flag = ""
        try:
            copy_flag = normalise_amiga_dos_stdout(read_text(f"{STAGING}/miss_copy"))
        except Exception:
            copy_flag = ""
        delete_ok = del_flag == "NONZERO"
        copy_ok = copy_flag == "NONZERO"
        # Record ERROR-class label for the conventional missing-object rc 10.
        evid = {
            "rc": rc,
            "severity_rc10": severity_label(RC_ERROR),
            "delete_flag": del_flag,
            "copy_flag": copy_flag,
        }
        if delete_ok and copy_ok:
            return CaseResult(
                cid,
                True,
                f"Delete+Copy missing both non-zero; copy-mapped rc={rc} "
                f"({severity_label(rc)}); rc10 label={severity_label(RC_ERROR)}",
                rc=rc,
                evidence=evid,
                classification="pass",
            )
        parts = []
        if not delete_ok:
            parts.append(f"Delete missing returned OK (flag={del_flag!r})")
        if not copy_ok:
            parts.append(f"Copy missing source returned OK (flag={copy_flag!r})")
        return CaseResult(
            cid,
            False,
            "; ".join(parts),
            rc=rc,
            evidence=evid,
            classification="os_defect",
        )

    return RegressionCase(
        cid,
        "Missing object Delete+Copy must be non-zero (rc10=ERROR)",
        "baseline",
        script,
        verify,
        done_names=_done(cid),
    )


# ---------------------------------------------------------------------------
# Batch 1 — filesystem edge cases
# ---------------------------------------------------------------------------


def case_empty_file() -> RegressionCase:
    # Independent: a zero-length file is readable as empty. Host seeds bytes to
    # avoid relying on Copy NIL: (NIL: empty-stream copy is optional).
    cid = "empty_file"

    def preseed(*, write_file, **_kw) -> None:
        write_file(f"{STAGING}/empty.bin", b"")

    script = (
        f"C:Copy {STAGING}/empty.bin {STAGING}/empty_out.bin\n"
        + _ok_tail(cid)
    )

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        rc = _read_rc(read_text, cid)
        raw = read_text(f"{STAGING}/empty_out.bin")
        body = raw if isinstance(raw, str) else raw.decode("iso-8859-1", errors="replace")
        length = len(body.encode("iso-8859-1", errors="replace"))
        ok = rc == 0 and length == 0
        return CaseResult(
            cid,
            ok,
            f"empty copy len={length} rc={rc}" if ok else f"want empty; len={length} rc={rc}",
            rc=rc,
            evidence={"len": length, "rc": rc},
            classification="pass" if ok else "os_defect",
        )

    return RegressionCase(
        cid,
        "Empty file copy round-trip (zero length)",
        "fs_edge",
        script,
        verify,
        preseed=preseed,
        done_names=_done(cid),
    )


def case_binary_roundtrip() -> RegressionCase:
    cid = "binary_roundtrip"
    payload = bytes([0x00, 0x01, 0x7F, 0x80, 0xFF, 0x0A, 0x0D, 0x1A])

    def preseed(*, write_file, **_kw) -> None:
        write_file(f"{STAGING}/bin_in.dat", payload)

    script = (
        f"C:Copy {STAGING}/bin_in.dat {STAGING}/bin_out.dat\n"
        + _ok_tail(cid)
    )

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        rc = _read_rc(read_text, cid)
        out = read_text(f"{STAGING}/bin_out.dat")
        out_b = out.encode("iso-8859-1", errors="strict")
        ok = rc == 0 and out_b == payload
        return CaseResult(
            cid,
            ok,
            "binary copy matched" if ok else f"rc={rc} len={len(out_b)}",
            rc=rc,
            evidence={"rc": rc, "len": len(out_b)},
            classification="pass" if ok else "os_defect",
        )

    return RegressionCase(
        cid,
        "Binary file copy round-trip",
        "fs_edge",
        script,
        verify,
        preseed=preseed,
        done_names=_done(cid),
    )


def case_nested_directories() -> RegressionCase:
    cid = "nested_directories"
    script = (
        f"C:MakeDir {STAGING}/n1\n"
        "IF WARN\n"
        f"Echo >{_rc_path(cid)} {RC_ERROR}\n"
        "ELSE\n"
        f"C:MakeDir {STAGING}/n1/n2\n"
        "IF WARN\n"
        f"Echo >{_rc_path(cid)} {RC_ERROR}\n"
        "ELSE\n"
        f"C:Echo NESTED >{STAGING}/n1/n2/leaf.txt\n"
        + _ok_tail(cid)
        + "ENDIF\nENDIF\n"
    )

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        rc = _read_rc(read_text, cid)
        names = _names(list_dir(f"{STAGING}/n1/n2"))
        body = normalise_amiga_dos_stdout(read_text(f"{STAGING}/n1/n2/leaf.txt"))
        ok = rc == 0 and "leaf.txt" in names and body == "NESTED"
        return CaseResult(
            cid,
            ok,
            "nested path ok" if ok else f"rc={rc} names={sorted(names)} body={body!r}",
            rc=rc,
            evidence={"names": sorted(names), "body": body, "rc": rc},
            classification="pass" if ok else "os_defect",
        )

    return RegressionCase(
        cid,
        "Nested directory create + leaf file",
        "fs_edge",
        script,
        verify,
        done_names=_done(cid),
    )


def case_spaces_in_filenames() -> RegressionCase:
    cid = "spaces_in_filenames"
    script = (
        f'C:Echo SPACED >"{STAGING}/my file.txt"\n'
        "IF WARN\n"
        f"Echo >{_rc_path(cid)} {RC_ERROR}\n"
        "ELSE\n"
        f'C:Copy "{STAGING}/my file.txt" "{STAGING}/my copy.txt"\n'
        + _ok_tail(cid)
        + "ENDIF\n"
    )

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        rc = _read_rc(read_text, cid)
        names = _names(list_dir(STAGING))
        has_src = "my file.txt" in names
        has_dst = "my copy.txt" in names
        body = ""
        if has_dst:
            body = normalise_amiga_dos_stdout(read_text(f"{STAGING}/my copy.txt"))
        ok = rc == 0 and has_src and has_dst and body == "SPACED"
        return CaseResult(
            cid,
            ok,
            "spaced names ok" if ok else f"rc={rc} names={sorted(names)} body={body!r}",
            rc=rc,
            evidence={"names": sorted(names), "body": body, "rc": rc},
            classification="pass" if ok else "os_defect",
        )

    return RegressionCase(
        cid,
        "Filenames containing spaces (quoted)",
        "fs_edge",
        script,
        verify,
        done_names=_done(cid),
    )


def case_case_insensitive_lookup() -> RegressionCase:
    cid = "case_insensitive_lookup"
    script = (
        f"C:Echo CASEOK >{STAGING}/MixedName\n"
        "IF WARN\n"
        f"Echo >{_rc_path(cid)} {RC_ERROR}\n"
        "ELSE\n"
        f"C:Copy {STAGING}/MIXEDNAME {STAGING}/from_upper\n"
        + _ok_tail(cid)
        + "ENDIF\n"
    )

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        rc = _read_rc(read_text, cid)
        body = normalise_amiga_dos_stdout(read_text(f"{STAGING}/from_upper"))
        ok = rc == 0 and body == "CASEOK"
        return CaseResult(
            cid,
            ok,
            "case-insensitive lookup ok" if ok else f"rc={rc} body={body!r}",
            rc=rc,
            evidence={"body": body, "rc": rc},
            classification="pass" if ok else "os_defect",
        )

    return RegressionCase(
        cid,
        "Case-insensitive filename lookup",
        "fs_edge",
        script,
        verify,
        done_names=_done(cid),
    )


def case_overwrite_existing() -> RegressionCase:
    # Independent: Copy onto an existing file replaces contents (Copy reference).
    # Avoid Echo FIRST/SECOND — FIRST is an Echo keyword.
    cid = "overwrite_existing"
    script = (
        f"C:Echo ATEST_V1 >{STAGING}/ow.txt\n"
        "IF WARN\n"
        f"Echo >{_rc_path(cid)} {RC_ERROR}\n"
        "ELSE\n"
        f"C:Echo ATEST_V2 >{STAGING}/ow_src.txt\n"
        "IF WARN\n"
        f"Echo >{_rc_path(cid)} {RC_ERROR}\n"
        "ELSE\n"
        f"C:Copy {STAGING}/ow_src.txt {STAGING}/ow.txt\n"
        + _ok_tail(cid)
        + "ENDIF\nENDIF\n"
    )

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        rc = _read_rc(read_text, cid)
        body = normalise_amiga_dos_stdout(read_text(f"{STAGING}/ow.txt"))
        ok = rc == 0 and body == "ATEST_V2"
        return CaseResult(
            cid,
            ok,
            "overwrite ok" if ok else f"rc={rc} body={body!r} want ATEST_V2",
            rc=rc,
            evidence={"body": body, "rc": rc},
            classification="pass" if ok else "os_defect",
        )

    return RegressionCase(
        cid,
        "Overwrite existing file via Copy",
        "fs_edge",
        script,
        verify,
        done_names=_done(cid),
    )


# ---------------------------------------------------------------------------
# Batch 2 — Shell semantics
# ---------------------------------------------------------------------------


def case_redirect_stdout() -> RegressionCase:
    cid = "redirect_stdout"
    script = f"C:Echo REDIR_OK >{STAGING}/redir.txt\n" + _ok_tail(cid)

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        rc = _read_rc(read_text, cid)
        body = normalise_amiga_dos_stdout(read_text(f"{STAGING}/redir.txt"))
        ok = rc == 0 and body == "REDIR_OK"
        return CaseResult(
            cid,
            ok,
            "redirect ok" if ok else f"rc={rc} body={body!r}",
            rc=rc,
            evidence={"body": body, "rc": rc},
            classification="pass" if ok else "os_defect",
        )

    return RegressionCase(
        cid,
        "Stdout redirection to file",
        "shell",
        script,
        verify,
        done_names=_done(cid),
    )


def case_command_resolution_absolute() -> RegressionCase:
    cid = "command_resolution_absolute"
    script = f"C:Echo ABS_OK >{STAGING}/abs.txt\n" + _ok_tail(cid)

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        rc = _read_rc(read_text, cid)
        body = normalise_amiga_dos_stdout(read_text(f"{STAGING}/abs.txt"))
        ok = rc == 0 and body == "ABS_OK"
        return CaseResult(
            cid,
            ok,
            "absolute C:Echo ok" if ok else f"rc={rc} body={body!r}",
            rc=rc,
            evidence={"body": body, "rc": rc},
            classification="pass" if ok else "os_defect",
        )

    return RegressionCase(
        cid,
        "Absolute command resolution (C:Echo)",
        "shell",
        script,
        verify,
        done_names=_done(cid),
    )


def case_echo_multiple_args() -> RegressionCase:
    cid = "echo_multiple_args"
    script = f"C:Echo ONE TWO THREE >{STAGING}/args.txt\n" + _ok_tail(cid)

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        rc = _read_rc(read_text, cid)
        body = normalise_amiga_dos_stdout(read_text(f"{STAGING}/args.txt"))
        ok = rc == 0 and body == "ONE TWO THREE"
        return CaseResult(
            cid,
            ok,
            "multi-arg echo ok" if ok else f"rc={rc} body={body!r}",
            rc=rc,
            evidence={"body": body, "rc": rc},
            classification="pass" if ok else "os_defect",
        )

    return RegressionCase(
        cid,
        "Echo multiple arguments",
        "shell",
        script,
        verify,
        done_names=_done(cid),
    )


def case_quoted_argument() -> RegressionCase:
    cid = "quoted_argument"
    script = f'C:Echo "QUOTED ARG" >{STAGING}/quote.txt\n' + _ok_tail(cid)

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        rc = _read_rc(read_text, cid)
        body = normalise_amiga_dos_stdout(read_text(f"{STAGING}/quote.txt"))
        ok = rc == 0 and body == "QUOTED ARG"
        return CaseResult(
            cid,
            ok,
            "quoted arg ok" if ok else f"rc={rc} body={body!r}",
            rc=rc,
            evidence={"body": body, "rc": rc},
            classification="pass" if ok else "os_defect",
        )

    return RegressionCase(
        cid,
        "Quoted Shell argument (double quotes)",
        "shell",
        script,
        verify,
        done_names=_done(cid),
    )


def case_local_variable() -> RegressionCase:
    cid = "local_variable"
    script = (
        "Set ATESTVAR LOCALOK\n"
        f"C:Echo $ATESTVAR >{STAGING}/var.txt\n"
        + _ok_tail(cid)
    )

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        rc = _read_rc(read_text, cid)
        body = normalise_amiga_dos_stdout(read_text(f"{STAGING}/var.txt"))
        ok = rc == 0 and body == "LOCALOK"
        return CaseResult(
            cid,
            ok,
            "local var expand ok" if ok else f"rc={rc} body={body!r}",
            rc=rc,
            evidence={"body": body, "rc": rc},
            classification="pass" if ok else "os_defect",
        )

    return RegressionCase(
        cid,
        "Shell local variable Set + $expansion",
        "shell",
        script,
        verify,
        done_names=_done(cid),
    )


# ---------------------------------------------------------------------------
# Batch 3 — script behaviour
# ---------------------------------------------------------------------------


def case_if_exists_true() -> RegressionCase:
    cid = "if_exists_true"
    script = (
        f"C:Echo PRESENT >{STAGING}/exists_t\n"
        f"IF EXISTS {STAGING}/exists_t\n"
        f"Echo >{STAGING}/flag EXISTS_YES\n"
        f"Echo >{_rc_path(cid)} {RC_OK}\n"
        "ELSE\n"
        f"Echo >{STAGING}/flag EXISTS_NO\n"
        f"Echo >{_rc_path(cid)} {RC_ERROR}\n"
        "ENDIF\n"
    )

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        rc = _read_rc(read_text, cid)
        flag = normalise_amiga_dos_stdout(read_text(f"{STAGING}/flag"))
        ok = rc == 0 and flag == "EXISTS_YES"
        return CaseResult(
            cid,
            ok,
            "IF EXISTS true ok" if ok else f"rc={rc} flag={flag!r}",
            rc=rc,
            evidence={"flag": flag, "rc": rc},
            classification="pass" if ok else "os_defect",
        )

    return RegressionCase(
        cid,
        "IF EXISTS when file present",
        "script",
        script,
        verify,
        done_names=_done(cid),
    )


def case_if_exists_false() -> RegressionCase:
    cid = "if_exists_false"
    script = (
        f"IF EXISTS {STAGING}/no_such_exists\n"
        f"Echo >{STAGING}/flag EXISTS_YES\n"
        f"Echo >{_rc_path(cid)} {RC_ERROR}\n"
        "ELSE\n"
        f"Echo >{STAGING}/flag EXISTS_NO\n"
        f"Echo >{_rc_path(cid)} {RC_OK}\n"
        "ENDIF\n"
    )

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        rc = _read_rc(read_text, cid)
        flag = normalise_amiga_dos_stdout(read_text(f"{STAGING}/flag"))
        ok = rc == 0 and flag == "EXISTS_NO"
        return CaseResult(
            cid,
            ok,
            "IF EXISTS false ok" if ok else f"rc={rc} flag={flag!r}",
            rc=rc,
            evidence={"flag": flag, "rc": rc},
            classification="pass" if ok else "os_defect",
        )

    return RegressionCase(
        cid,
        "IF EXISTS when file absent",
        "script",
        script,
        verify,
        done_names=_done(cid),
    )


def case_failat_continues_after_error() -> RegressionCase:
    cid = "failat_continues_after_error"
    script = (
        "FAILAT 21\n"
        f"C:Copy {STAGING}/missing_src {STAGING}/missing_dst\n"
        f"C:Echo AFTER_FAIL >{STAGING}/after.txt\n"
        f"Echo >{_rc_path(cid)} {RC_OK}\n"
    )

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        rc = _read_rc(read_text, cid)
        body = normalise_amiga_dos_stdout(read_text(f"{STAGING}/after.txt"))
        ok = rc == 0 and body == "AFTER_FAIL"
        return CaseResult(
            cid,
            ok,
            "FAILAT continued" if ok else f"rc={rc} body={body!r}",
            rc=rc,
            evidence={"body": body, "rc": rc},
            classification="pass" if ok else "os_defect",
        )

    return RegressionCase(
        cid,
        "FAILAT allows continuation after failing Copy",
        "script",
        script,
        verify,
        done_names=_done(cid),
    )


def case_quit_return_code() -> RegressionCase:
    cid = "quit_return_code"
    script = (
        f"C:Echo QUITMARK >{STAGING}/quitmark\n"
        "QUIT 10\n"
    )

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        mark = normalise_amiga_dos_stdout(read_text(f"{STAGING}/quitmark"))
        ok = mark == "QUITMARK"
        return CaseResult(
            cid,
            ok,
            "Quit after marker ok" if ok else f"mark={mark!r}",
            rc=None,
            evidence={"mark": mark, "severity_quit": severity_label(10)},
            classification="pass" if ok else "os_defect",
        )

    return RegressionCase(
        cid,
        "QUIT ends script after prior commands (Quit 10 = ERROR class)",
        "script",
        script,
        verify,
        done_names=("quitmark",),
    )


def case_if_else_branch() -> RegressionCase:
    cid = "if_else_branch"
    script = (
        f"C:Echo X >{STAGING}/branch_in\n"
        f"IF EXISTS {STAGING}/branch_in\n"
        f"Echo >{STAGING}/branch THEN_BRANCH\n"
        "ELSE\n"
        f"Echo >{STAGING}/branch ELSE_BRANCH\n"
        "ENDIF\n"
        f"Echo >{_rc_path(cid)} {RC_OK}\n"
    )

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        rc = _read_rc(read_text, cid)
        branch = normalise_amiga_dos_stdout(read_text(f"{STAGING}/branch"))
        ok = rc == 0 and branch == "THEN_BRANCH"
        return CaseResult(
            cid,
            ok,
            "IF/ELSE then-branch ok" if ok else f"rc={rc} branch={branch!r}",
            rc=rc,
            evidence={"branch": branch, "rc": rc},
            classification="pass" if ok else "os_defect",
        )

    return RegressionCase(
        cid,
        "IF/ELSE then-branch selection",
        "script",
        script,
        verify,
        done_names=_done(cid),
    )


# ---------------------------------------------------------------------------
# Batch 4 — resource lifecycle
# ---------------------------------------------------------------------------


def case_repeated_execution() -> RegressionCase:
    cid = "repeated_execution"
    script = (
        f"C:Echo ATEST_V1 >{STAGING}/rep.txt\n"
        "IF WARN\n"
        f"Echo >{_rc_path(cid)} {RC_ERROR}\n"
        "ELSE\n"
        f"C:Delete {STAGING}/rep.txt\n"
        "IF WARN\n"
        f"Echo >{_rc_path(cid)} {RC_ERROR}\n"
        "ELSE\n"
        f"C:Echo ATEST_V2 >{STAGING}/rep.txt\n"
        + _ok_tail(cid)
        + "ENDIF\nENDIF\n"
    )

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        rc = _read_rc(read_text, cid)
        body = normalise_amiga_dos_stdout(read_text(f"{STAGING}/rep.txt"))
        ok = rc == 0 and body == "ATEST_V2"
        return CaseResult(
            cid,
            ok,
            "repeat create/delete/create ok" if ok else f"rc={rc} body={body!r}",
            rc=rc,
            evidence={"body": body, "rc": rc},
            classification="pass" if ok else "os_defect",
        )

    return RegressionCase(
        cid,
        "Repeated create/delete/create in one script",
        "lifecycle",
        script,
        verify,
        done_names=_done(cid),
    )


def case_directory_lock_release() -> RegressionCase:
    cid = "directory_lock_release"
    script = (
        f"C:MakeDir {STAGING}/lockdir\n"
        "IF WARN\n"
        f"Echo >{_rc_path(cid)} {RC_ERROR}\n"
        "ELSE\n"
        f"C:Echo L >{STAGING}/lockdir/x\n"
        "IF WARN\n"
        f"Echo >{_rc_path(cid)} {RC_ERROR}\n"
        "ELSE\n"
        f"C:Delete {STAGING}/lockdir/x\n"
        "IF WARN\n"
        f"Echo >{_rc_path(cid)} {RC_ERROR}\n"
        "ELSE\n"
        f"C:Delete {STAGING}/lockdir\n"
        + _ok_tail(cid)
        + "ENDIF\nENDIF\nENDIF\n"
    )

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        rc = _read_rc(read_text, cid)
        names = _names(list_dir(STAGING))
        ok = rc == 0 and "lockdir" not in names
        return CaseResult(
            cid,
            ok,
            "drawer deleted after contents cleared" if ok else f"rc={rc} names={sorted(names)}",
            rc=rc,
            evidence={"names": sorted(names), "rc": rc},
            classification="pass" if ok else "os_defect",
        )

    return RegressionCase(
        cid,
        "Directory lock released before Delete drawer",
        "lifecycle",
        script,
        verify,
        done_names=_done(cid),
    )


def case_process_script_completion() -> RegressionCase:
    cid = "process_script_completion"
    script = f"C:Echo DONE >{STAGING}/done.txt\n" + _ok_tail(cid)

    def verify(*, read_text, list_dir, **_kw) -> CaseResult:
        rc = _read_rc(read_text, cid)
        body = normalise_amiga_dos_stdout(read_text(f"{STAGING}/done.txt"))
        ok = rc == 0 and body == "DONE"
        return CaseResult(
            cid,
            ok,
            "script completed with marker" if ok else f"rc={rc} body={body!r}",
            rc=rc,
            evidence={"body": body, "rc": rc},
            classification="pass" if ok else "os_defect",
        )

    return RegressionCase(
        cid,
        "Script process reaches completion marker",
        "lifecycle",
        script,
        verify,
        done_names=_done(cid),
    )


def case_memory_recovery() -> RegressionCase:
    cid = "memory_recovery"
    payload = b"M" * 4096

    def preseed(*, write_file, **_kw) -> None:
        write_file(f"{STAGING}/mem_big.bin", payload)

    script = (
        f"C:Delete {STAGING}/mem_big.bin\n"
        "IF WARN\n"
        f"Echo >{_rc_path(cid)} {RC_ERROR}\n"
        "ELSE\n"
        f"C:Echo RECLAIMED >{STAGING}/mem_mark.txt\n"
        + _ok_tail(cid)
        + "ENDIF\n"
    )

    def verify(*, read_text, list_dir, write_file=None, **_kw) -> CaseResult:
        rc = _read_rc(read_text, cid)
        body = normalise_amiga_dos_stdout(read_text(f"{STAGING}/mem_mark.txt"))
        if rc != 0 or body != "RECLAIMED":
            return CaseResult(
                cid,
                False,
                f"rc={rc} body={body!r}",
                rc=rc,
                classification="os_defect",
            )
        if write_file is None:
            return CaseResult(
                cid,
                False,
                "framework: write_file not provided for reclaim check",
                rc=rc,
                classification="framework_defect",
            )
        try:
            write_file(f"{STAGING}/mem_reclaim.bin", payload)
            out = read_text(f"{STAGING}/mem_reclaim.bin")
            out_b = out.encode("iso-8859-1", errors="strict")
        except Exception as exc:  # noqa: BLE001
            return CaseResult(
                cid,
                False,
                f"reclaim rewrite failed: {exc}",
                rc=rc,
                classification="os_defect",
            )
        ok = out_b == payload
        return CaseResult(
            cid,
            ok,
            "RAM reclaim ok" if ok else f"reclaim len={len(out_b)}",
            rc=rc,
            evidence={"rc": rc, "reclaim_len": len(out_b)},
            classification="pass" if ok else "os_defect",
        )

    return RegressionCase(
        cid,
        "RAM: space reusable after Delete (memory recovery)",
        "lifecycle",
        script,
        verify,
        preseed=preseed,
        done_names=_done(cid),
    )


CASES: tuple[RegressionCase, ...] = (
    case_echo_output_rc(),
    case_file_create_read_copy(),
    case_file_rename_delete(),
    case_dir_create_enumerate(),
    case_missing_object_error(),
    case_empty_file(),
    case_binary_roundtrip(),
    case_nested_directories(),
    case_spaces_in_filenames(),
    case_case_insensitive_lookup(),
    case_overwrite_existing(),
    case_redirect_stdout(),
    case_command_resolution_absolute(),
    case_echo_multiple_args(),
    case_quoted_argument(),
    case_local_variable(),
    case_if_exists_true(),
    case_if_exists_false(),
    case_failat_continues_after_error(),
    case_quit_return_code(),
    case_if_else_branch(),
    case_repeated_execution(),
    case_directory_lock_release(),
    case_process_script_completion(),
    case_memory_recovery(),
)

SUITE_PASS_TOKEN = "ATEST_DOS_SUITE_PASS"
SUITE_FAIL_TOKEN = "ATEST_DOS_SUITE_FAIL"


def suite_summary(results: list[CaseResult]) -> tuple[bool, str, int]:
    if not results:
        return False, SUITE_FAIL_TOKEN, RC_ERROR
    if all(r.passed for r in results):
        return True, SUITE_PASS_TOKEN, ORACLE_RC
    return False, SUITE_FAIL_TOKEN, RC_ERROR
