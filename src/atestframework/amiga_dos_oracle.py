"""AmigaDOS Echo and bounded disposable Avail behavioural oracle helpers.

See docs/discovery/phase3-amiga-dos-echo-oracle.md and ADR-0014.

The locked behavioural command text for ``observe_amiga_dos_command`` remains
``C:Echo ATEST_ORACLE_OK`` (standalone contract). For genuine AmigaOS 3.1
disposable lifecycle testing (where ``Echo`` is a Kickstart ROM Shell resident
and ``C:Avail`` is a documented Commodore disk utility in ``SYS:C``),
``observe_application_lifecycle`` additionally admits the resident Shell command
``Echo ATEST_ORACLE_OK`` (AmigaOS 3.1, where clean ``SYS:C`` has no Echo file)
and the single zero-argument read-only utility ``C:Avail`` under a bounded
capture ceiling and deterministic memory-table conservation oracle. Omitting
the lifecycle command still means ``C:Echo`` and is not rewritten.

Classic / general ``amiga_exec`` remains blocked; this module does not admit it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

ORACLE_STDOUT = "ATEST_ORACLE_OK"
ORACLE_COMMAND = "Echo ATEST_ORACLE_OK"
# Absolute executable form of the locked Echo oracle (C:Echo + same argument).
ORACLE_COMMAND_ABSOLUTE = "C:Echo ATEST_ORACLE_OK"
ORACLE_RC = 0
# Bounded-capture ceiling for this Echo oracle (standalone contract).
ORACLE_CAPTURE_CEILING_BYTES = 32

# Narrowly justified, zero-argument read-only AmigaOS 3.1 utility (ADR-0014).
AVAIL_COMMAND_ABSOLUTE = "C:Avail"
AVAIL_CAPTURE_CEILING_BYTES = 512

# Sealed multi-application lifecycle utilities (MULTI_APPLICATION_LIFECYCLE_VALIDATION).
# Exact command text only — no argument expansion or unrestricted EXEC.
DISPOSABLE_LIFECYCLE_SESSION_PATH = "RAM:atest/lifecycle-disposable/"
SORT_UNSORTED_PATH = DISPOSABLE_LIFECYCLE_SESSION_PATH + "unsorted.txt"
SORT_SORTED_PATH = DISPOSABLE_LIFECYCLE_SESSION_PATH + "sorted.txt"
COPY_SOURCE_PATH = DISPOSABLE_LIFECYCLE_SESSION_PATH + "source.bin"
COPY_DEST_PATH = DISPOSABLE_LIFECYCLE_SESSION_PATH + "dest.bin"
SORT_COMMAND_ABSOLUTE = (
    f"C:Sort FROM {SORT_UNSORTED_PATH} TO {SORT_SORTED_PATH}"
)
COPY_COMMAND_ABSOLUTE = (
    f"C:Copy FROM {COPY_SOURCE_PATH} TO {COPY_DEST_PATH}"
)
# One Olha 0.4.4 extract. The payload is the independent expected content.
# The archive and the upstream binary are prepared separately and are not
# this oracle.
OLHA_BINARY_PATH = DISPOSABLE_LIFECYCLE_SESSION_PATH + "olha"
OLHA_ARCHIVE_PATH = DISPOSABLE_LIFECYCLE_SESSION_PATH + "sample.lha"
OLHA_EXTRACTED_PATH = DISPOSABLE_LIFECYCLE_SESSION_PATH + "payload.bin"
OLHA_EXTRACT_ROOT = DISPOSABLE_LIFECYCLE_SESSION_PATH.rstrip("/")
OLHA_COMMAND_ABSOLUTE = (
    f"{OLHA_BINARY_PATH} e -w{OLHA_EXTRACT_ROOT} {OLHA_ARCHIVE_PATH}"
)
OLHA_EXPECTED_BYTES = b"olha-0.4.4\n" + bytes(range(256))
# Independent host oracles (byte-identical destination checks).
SORT_FIXTURE_BYTES = b"delta\nalpha\ncharlie\nbravo\n"
SORT_EXPECTED_BYTES = b"alpha\nbravo\ncharlie\ndelta\n"
COPY_FIXTURE_BYTES = bytes(range(32))  # 0x00..0x1f; Latin-1 round-trip safe
FILE_UTILITY_CAPTURE_CEILING_BYTES = 64
FILE_UTILITY_COMMANDS = frozenset(
    {
        SORT_COMMAND_ABSOLUTE,
        COPY_COMMAND_ABSOLUTE,
        OLHA_COMMAND_ABSOLUTE,
    }
)
# Exact prepare-write paths admitted for MULTI_APPLICATION_LIFECYCLE_VALIDATION
# and the single Olha extract.
ADMITTED_PREPARE_WRITE_PATHS = frozenset(
    {
        SORT_UNSORTED_PATH,
        COPY_SOURCE_PATH,
        OLHA_BINARY_PATH,
        OLHA_ARCHIVE_PATH,
    }
)
FILE_UTILITY_DESTINATION_BY_COMMAND = {
    SORT_COMMAND_ABSOLUTE: SORT_SORTED_PATH,
    COPY_COMMAND_ABSOLUTE: COPY_DEST_PATH,
    OLHA_COMMAND_ABSOLUTE: OLHA_EXTRACTED_PATH,
}
FILE_UTILITY_EXPECTED_BYTES_BY_COMMAND = {
    SORT_COMMAND_ABSOLUTE: SORT_EXPECTED_BYTES,
    COPY_COMMAND_ABSOLUTE: COPY_FIXTURE_BYTES,
    OLHA_COMMAND_ABSOLUTE: OLHA_EXPECTED_BYTES,
}
FILE_UTILITY_SOURCE_BY_COMMAND = {
    SORT_COMMAND_ABSOLUTE: SORT_UNSORTED_PATH,
    COPY_COMMAND_ABSOLUTE: COPY_SOURCE_PATH,
}
FILE_UTILITY_FIXTURE_BYTES_BY_COMMAND = {
    SORT_COMMAND_ABSOLUTE: SORT_FIXTURE_BYTES,
    COPY_COMMAND_ABSOLUTE: COPY_FIXTURE_BYTES,
}
# Trusted admitted test identities for Sort/Copy (not self-declared counts).
FILE_UTILITY_TEST_IDS = frozenset(
    {
        "amigaos31.multi.sort_lifecycle",
        "amigaos31.multi.copy_lifecycle",
    }
)
FILE_UTILITY_COMMAND_BY_TEST_ID = {
    "amigaos31.multi.sort_lifecycle": SORT_COMMAND_ABSOLUTE,
    "amigaos31.multi.copy_lifecycle": COPY_COMMAND_ABSOLUTE,
}
# Trusted admitted test identities for the resident Echo lifecycle. Output text
# alone never selects this workload.
ECHO_LIFECYCLE_TEST_IDS = frozenset(
    {
        "amigaos31.echo_disposable_lifecycle",
        "amigaos31.indep.echo_lifecycle",
    }
)
FILE_UTILITY_PREPARE_WRITE_BY_TEST_ID = {
    "amigaos31.multi.sort_lifecycle": frozenset({SORT_UNSORTED_PATH}),
    "amigaos31.multi.copy_lifecycle": frozenset({COPY_SOURCE_PATH}),
}
FILE_UTILITY_PREPARE_WRITE_BY_COMMAND = {
    SORT_COMMAND_ABSOLUTE: frozenset({SORT_UNSORTED_PATH}),
    COPY_COMMAND_ABSOLUTE: frozenset({COPY_SOURCE_PATH}),
}

# Commodore AmigaOS 3.1 disposable lifecycle route for the common Echo contract.
# Clean SYS:C has no disk-resident Echo; the Shell command is internal. This is
# the unqualified resident form already named ``ORACLE_COMMAND``. It is not a
# substitute binary and it does not replace the formal ``C:Echo`` observation.
DISPOSABLE_ECHO_ROUTE_COMMAND = ORACLE_COMMAND
ECHO_COMMAND_BY_TEST_ID = {
    test_id: DISPOSABLE_ECHO_ROUTE_COMMAND for test_id in ECHO_LIFECYCLE_TEST_IDS
}
COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE = "COMMON_ECHO_DISPOSABLE_LIVE_VALIDATION"
ADMITTED_ECHO_APPLICATION_TEST_ID = "amigaos31.indep.echo_lifecycle"
ECHO_OBJECTIVE_BY_TEST_ID = {
    "amigaos31.echo_disposable_lifecycle": (
        "COMMON_ECHO_DISPOSABLE_LIFECYCLE_INTEGRATION"
    ),
    ADMITTED_ECHO_APPLICATION_TEST_ID: COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE,
}

ADMITTED_DISPOSABLE_LIFECYCLE_COMMANDS = frozenset(
    {
        ORACLE_COMMAND_ABSOLUTE,
        DISPOSABLE_ECHO_ROUTE_COMMAND,
        AVAIL_COMMAND_ABSOLUTE,
        *FILE_UTILITY_COMMANDS,
    }
)

# Execution environment qualification only: the exact operator-authorised
# resident cross-check, never a lifecycle workload.
RESIDENT_COMMAND_ABSOLUTE = "C:Resident"
RESIDENT_CAPTURE_CEILING_BYTES = 4096
ADMITTED_QUALIFICATION_SHELL_COMMANDS = frozenset({RESIDENT_COMMAND_ABSOLUTE})


def require_admitted_qualification_shell_command(command: str) -> str:
    if command not in ADMITTED_QUALIFICATION_SHELL_COMMANDS:
        raise ValueError(
            f"qualification Shell command {command!r} refused; allowlist "
            f"{sorted(ADMITTED_QUALIFICATION_SHELL_COMMANDS)}"
        )
    return command

# Provider / transcript markers that must not satisfy the oracle body.
_PROVIDER_MARKERS = ("AMIGENT_", "ERROR_", "AMIGENT_TESTING", "DIGEST_")


@dataclass(frozen=True)
class AvailPoolRow:
    pool: str
    available: int
    in_use: int
    maximum: int
    largest: int


@dataclass(frozen=True)
class AvailMemoryReport:
    chip: AvailPoolRow
    fast: AvailPoolRow
    total: AvailPoolRow

    def to_dict(self) -> dict[str, dict[str, int]]:
        return {
            name: {
                "available": row.available,
                "in_use": row.in_use,
                "maximum": row.maximum,
                "largest": row.largest,
            }
            for name, row in (
                ("chip", self.chip),
                ("fast", self.fast),
                ("total", self.total),
            )
        }


def normalise_amiga_dos_stdout(raw: str | bytes) -> str:
    """Decode Latin-1 if needed; strip a single trailing CR, LF, or CRLF only."""
    if isinstance(raw, bytes):
        text = raw.decode("iso-8859-1", errors="replace")
    else:
        text = raw
    if text.endswith("\r\n"):
        return text[:-2]
    if text.endswith("\n") or text.endswith("\r"):
        return text[:-1]
    return text


def stdout_matches_oracle(raw: str | bytes) -> bool:
    """Exact equality to ATEST_ORACLE_OK after normalisation (not substring)."""
    ok, _ = evaluate_oracle_capture(raw, ORACLE_RC)
    return ok


# ASCII digits only. Eleven or more digits is excessive for this capture.
RESIDENT_ECHO_RC_MAX_DIGITS = 10


def parse_resident_echo_return_code(data: bytes | None) -> tuple[int | None, str]:
    """Parse one resident Echo ``$RC`` file. A well-formed integer is not remapped.

    Conversion is bounded ASCII decimal. Missing, empty, literal ``$RC``,
    non-ASCII, excessive, malformed and multi-line captures are refused
    without raising. ``7`` stays ``7``. This is not a severity classification.
    """
    if data is None:
        return None, "return-code capture missing"
    if not isinstance(data, (bytes, bytearray)):
        return None, "malformed return-code capture"
    raw = bytes(data)
    if raw == b"" or raw in {b"\n", b"\r", b"\r\n"}:
        return None, "empty return-code capture"
    if b"$" in raw:
        return None, "literal $RC was not expanded"
    if raw.endswith(b"\r\n"):
        body = raw[:-2]
    elif raw.endswith(b"\n") or raw.endswith(b"\r"):
        body = raw[:-1]
    else:
        return None, "ambiguous return-code capture"
    if not body:
        return None, "empty return-code capture"
    if b"\n" in body or b"\r" in body:
        return None, "ambiguous return-code capture"
    if len(body) > RESIDENT_ECHO_RC_MAX_DIGITS:
        return None, "excessive numeric return-code capture"
    if any(byte < 48 or byte > 57 for byte in body):
        return None, "malformed return-code capture"
    if len(body) > 1 and body.startswith(b"0"):
        return None, "malformed return-code capture"
    try:
        value = int(body.decode("ascii"))
    except (UnicodeError, ValueError):
        return None, "malformed return-code capture"
    if str(value).encode("ascii") != body:
        return None, "malformed return-code capture"
    return value, "numeric return code retained"


def evaluate_oracle_capture(
    raw: str | bytes, rc: int | None
) -> tuple[bool, str]:
    """Return (ok, detail) for locked Echo oracle (rc + normalised stdout)."""
    if rc is None:
        return False, "return code not recorded"
    if rc != ORACLE_RC:
        return False, f"rc {rc!r} != {ORACLE_RC}"
    if isinstance(raw, (bytes, bytearray)) and len(raw) > ORACLE_CAPTURE_CEILING_BYTES:
        return False, f"capture exceeds ceiling {ORACLE_CAPTURE_CEILING_BYTES}"
    if isinstance(raw, str) and len(raw.encode("iso-8859-1", errors="replace")) > (
        ORACLE_CAPTURE_CEILING_BYTES
    ):
        return False, f"capture exceeds ceiling {ORACLE_CAPTURE_CEILING_BYTES}"
    body = normalise_amiga_dos_stdout(raw)
    if "\n" in body or "\r" in body:
        return False, "multiple lines remain after trailing line-ending strip"
    if body == ORACLE_COMMAND or body == ORACLE_COMMAND_ABSOLUTE:
        return False, "command transcript must not satisfy oracle"
    for marker in _PROVIDER_MARKERS:
        if body == marker or body.startswith(marker):
            return False, "provider diagnostic must not satisfy oracle"
    if body != ORACLE_STDOUT:
        return False, f"stdout {body!r} != {ORACLE_STDOUT!r}"
    return True, "oracle satisfied"


def parse_amigaos_avail_output(raw: str | bytes) -> AvailMemoryReport:
    """Parse documented Commodore AmigaOS ``C:Avail`` memory table output.

    Raises ``ValueError`` if ``raw`` does not strictly conform to the five-column
    ``Type Available In-Use Maximum Largest`` table with ``chip``, ``fast``, and
    ``total`` rows satisfying pool conservation invariants.
    """
    raw_bytes = (
        bytes(raw)
        if isinstance(raw, (bytes, bytearray))
        else raw.encode("iso-8859-1", errors="replace")
    )
    if len(raw_bytes) > AVAIL_CAPTURE_CEILING_BYTES:
        raise ValueError(
            f"Avail capture ({len(raw_bytes)} bytes) exceeds ceiling "
            f"{AVAIL_CAPTURE_CEILING_BYTES}"
        )
    text = raw_bytes.decode("iso-8859-1", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) < 4:
        raise ValueError(f"Avail output has fewer than 4 non-empty lines ({len(lines)})")
    header_tokens = [tok.lower() for tok in lines[0].split()]
    expected_header = ["type", "available", "in-use", "maximum", "largest"]
    if header_tokens != expected_header:
        raise ValueError(
            f"Avail header mismatch: got {header_tokens!r}, expected {expected_header!r}"
        )

    rows: dict[str, AvailPoolRow] = {}
    for line in lines[1:]:
        parts = line.split()
        if len(parts) != 5:
            raise ValueError(f"unparsed Avail row (expected 5 columns): {line!r}")
        pool = parts[0].lower()
        if pool not in {"chip", "fast", "total"}:
            raise ValueError(f"unexpected Avail pool name {pool!r}")
        if pool in rows:
            raise ValueError(f"duplicate Avail pool row {pool!r}")
        nums: list[int] = []
        for token in parts[1:]:
            cleaned = token.replace(",", "")
            if not cleaned.isdigit():
                raise ValueError(f"non-integer Avail column {token!r} in {line!r}")
            nums.append(int(cleaned))
        avail, in_use, maximum, largest = nums
        if avail + in_use != maximum:
            raise ValueError(
                f"Avail conservation failed for {pool}: "
                f"available({avail}) + in_use({in_use}) != maximum({maximum})"
            )
        if largest > avail or avail > maximum:
            raise ValueError(
                f"Avail bounds failed for {pool}: "
                f"largest={largest}, available={avail}, maximum={maximum}"
            )
        rows[pool] = AvailPoolRow(
            pool=pool,
            available=avail,
            in_use=in_use,
            maximum=maximum,
            largest=largest,
        )

    missing = {"chip", "fast", "total"} - set(rows)
    if missing:
        raise ValueError(f"Avail output missing pool row(s): {sorted(missing)}")

    chip = rows["chip"]
    fast = rows["fast"]
    total = rows["total"]
    if chip.maximum <= 0:
        raise ValueError("Avail chip.maximum must be positive")
    if chip.maximum + fast.maximum != total.maximum:
        raise ValueError(
            f"Avail total.maximum ({total.maximum}) != "
            f"chip.maximum ({chip.maximum}) + fast.maximum ({fast.maximum})"
        )
    if total.largest != max(chip.largest, fast.largest):
        raise ValueError(
            f"Avail total.largest ({total.largest}) != "
            f"max(chip.largest={chip.largest}, fast.largest={fast.largest})"
        )
    return AvailMemoryReport(chip=chip, fast=fast, total=total)


def evaluate_avail_oracle(
    raw: str | bytes,
    rc: int | None,
    *,
    min_chip_maximum: int = 1,
    min_fast_maximum: int = 0,
    sysinfo_totals: Mapping[str, int] | None = None,
) -> tuple[bool, str, AvailMemoryReport | None]:
    """Evaluate documented AmigaOS ``C:Avail`` output and optional ``sysinfo`` cross-check."""
    if rc is None:
        return False, "return code not recorded", None
    if rc != ORACLE_RC:
        return False, f"rc {rc!r} != {ORACLE_RC}", None
    try:
        report = parse_amigaos_avail_output(raw)
    except ValueError as exc:
        return False, str(exc), None

    if report.chip.maximum < min_chip_maximum:
        return (
            False,
            f"chip.maximum {report.chip.maximum} < min_chip_maximum {min_chip_maximum}",
            report,
        )
    if report.fast.maximum < min_fast_maximum:
        return (
            False,
            f"fast.maximum {report.fast.maximum} < min_fast_maximum {min_fast_maximum}",
            report,
        )

    if sysinfo_totals is not None:
        if "chip_total" in sysinfo_totals and sysinfo_totals["chip_total"] > 0:
            if abs(report.chip.maximum - int(sysinfo_totals["chip_total"])) > 65536:
                return (
                    False,
                    f"Avail chip.maximum ({report.chip.maximum}) disagrees with "
                    f"sysinfo chip_total ({sysinfo_totals['chip_total']})",
                    report,
                )
        if "fast_total" in sysinfo_totals and sysinfo_totals["fast_total"] >= 0:
            if abs(report.fast.maximum - int(sysinfo_totals["fast_total"])) > 65536:
                return (
                    False,
                    f"Avail fast.maximum ({report.fast.maximum}) disagrees with "
                    f"sysinfo fast_total ({sysinfo_totals['fast_total']})",
                    report,
                )
    return True, "Avail memory-table oracle satisfied", report


def require_admitted_oracle_command(command: str) -> str:
    """Admit only the absolute locked Echo command; refuse anything else."""
    if command != ORACLE_COMMAND_ABSOLUTE:
        raise ValueError(
            f"only admitted oracle command is {ORACLE_COMMAND_ABSOLUTE!r}; "
            f"got {command!r}"
        )
    return command


def require_admitted_disposable_lifecycle_command(command: str) -> str:
    """Admit only the sealed disposable lifecycle command allowlist (ADR-0014)."""
    if command not in ADMITTED_DISPOSABLE_LIFECYCLE_COMMANDS:
        raise ValueError(
            f"command {command!r} is not in admitted disposable lifecycle "
            f"allowlist {sorted(ADMITTED_DISPOSABLE_LIFECYCLE_COMMANDS)}"
        )
    return command


def evaluate_file_utility_capture(
    raw: str | bytes, rc: int | None
) -> tuple[bool, str]:
    """Route success for sealed Sort/Copy: require rc 0; ignore stdout body."""
    if rc is None:
        return False, "return code not recorded"
    if rc != ORACLE_RC:
        return False, f"rc {rc!r} != {ORACLE_RC}"
    if isinstance(raw, (bytes, bytearray)) and len(raw) > FILE_UTILITY_CAPTURE_CEILING_BYTES:
        return False, f"capture exceeds ceiling {FILE_UTILITY_CAPTURE_CEILING_BYTES}"
    if isinstance(raw, str) and len(raw.encode("iso-8859-1", errors="replace")) > (
        FILE_UTILITY_CAPTURE_CEILING_BYTES
    ):
        return False, f"capture exceeds ceiling {FILE_UTILITY_CAPTURE_CEILING_BYTES}"
    return True, "file utility rc==0"


def require_admitted_prepare_write_path(
    path: str,
    *,
    allowed_paths: frozenset[str] | None = None,
) -> str:
    """Admit only exact sealed fixture paths; refuse directory-form or foreign paths.

    ``allowed_paths`` narrows the universe to the selected workload (Sort xor Copy).
    When omitted, the shared MULTI allowlist remains the outer bound.
    """
    if not isinstance(path, str) or not path:
        raise ValueError("prepare write path must be a non-empty string")
    if path.endswith("/") or "\\" in path or ".." in path or "//" in path:
        raise ValueError(f"prepare write path form refused: {path!r}")
    cleaned = path.rstrip("/")
    if cleaned != path:
        raise ValueError(f"prepare write path form refused: {path!r}")
    if cleaned not in ADMITTED_PREPARE_WRITE_PATHS:
        raise ValueError(
            f"prepare write path {cleaned!r} is not in admitted allowlist "
            f"{sorted(ADMITTED_PREPARE_WRITE_PATHS)}"
        )
    if allowed_paths is not None and cleaned not in allowed_paths:
        raise ValueError(
            f"prepare write path {cleaned!r} is not admitted for the selected "
            f"workload; allowed={sorted(allowed_paths)}"
        )
    return cleaned


def evaluate_file_utility_destination(
    command: str,
    *,
    path: str | None,
    actual: bytes | None,
    expected: bytes | None = None,
    content_digest: str | None = None,
) -> tuple[bool, str]:
    """Independent Sort/Copy destination oracle — never derives expected from actual."""
    if command not in FILE_UTILITY_COMMANDS:
        return False, f"command {command!r} is not a sealed file utility"
    expected_path = FILE_UTILITY_DESTINATION_BY_COMMAND[command]
    if path != expected_path:
        return False, f"destination path {path!r} != sealed {expected_path!r}"
    if actual is None:
        return False, "destination bytes missing"
    sealed_expected = FILE_UTILITY_EXPECTED_BYTES_BY_COMMAND[command]
    if expected is None:
        expected = sealed_expected
    elif expected != sealed_expected:
        return False, "supplied expected bytes disagree with sealed independent oracle"
    if actual != expected:
        return False, (
            f"destination content mismatch at {path}: "
            f"actual_len={len(actual)} expected_len={len(expected)}"
        )
    if content_digest is not None:
        import hashlib

        digest = hashlib.sha256(actual).hexdigest()
        if digest != content_digest:
            return False, "destination content_digest disagrees with retained bytes"
    return True, "file utility destination matches independent oracle"
