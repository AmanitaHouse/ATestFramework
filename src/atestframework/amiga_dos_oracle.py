"""AmigaDOS Echo behavioural oracle helpers (host-side normalisation).

See docs/discovery/phase3-amiga-dos-echo-oracle.md.

The locked behavioural command text is ``Echo ATEST_ORACLE_OK``. The admitted
Shell-route / bounded-capture invoke uses the absolute executable form
``C:Echo ATEST_ORACLE_OK`` (same utility and argument; absolute path required
for lock-safe staging and matching the demonstrated ApolloOS capture path).
That is not a silent substitution of a different command or assertion.
Classic / general ``amiga_exec`` remains blocked; this module does not admit it.
"""

from __future__ import annotations

ORACLE_STDOUT = "ATEST_ORACLE_OK"
ORACLE_COMMAND = "Echo ATEST_ORACLE_OK"
# Absolute executable form of the locked oracle (C:Echo + same argument).
ORACLE_COMMAND_ABSOLUTE = "C:Echo ATEST_ORACLE_OK"
ORACLE_RC = 0
# Bounded-capture ceiling for this Echo oracle (standalone contract).
ORACLE_CAPTURE_CEILING_BYTES = 32

# Provider / transcript markers that must not satisfy the oracle body.
_PROVIDER_MARKERS = ("AMIGENT_", "ERROR_", "AMIGENT_TESTING", "DIGEST_")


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


def require_admitted_oracle_command(command: str) -> str:
    """Admit only the absolute locked Echo command; refuse anything else."""
    if command != ORACLE_COMMAND_ABSOLUTE:
        raise ValueError(
            f"only admitted oracle command is {ORACLE_COMMAND_ABSOLUTE!r}; "
            f"got {command!r}"
        )
    return command
