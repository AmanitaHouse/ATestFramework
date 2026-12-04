"""Shared Area A failure-marker contract for MCP session hold and adapters.

Both the protocol-layer terminal-hold decision and the AmiGent adapter
classifier must examine the **complete** provider error text before any
diagnostic truncation. This module owns the marker grammar so those layers
cannot drift.
"""

from __future__ import annotations

import re

MARKER_UNCERTAIN = "AMIGENT_TESTING_ERR=uncertain_completion"
MARKER_NOT_ATTEMPTED = "AMIGENT_TESTING_ERR=not_attempted"
MARKER_HELD = "AMIGENT_TESTING_ERR=held"
MARKER_UNSUPPORTED = "AMIGENT_TESTING_ERR=unsupported"

KNOWN_MARKER_VALUES = frozenset({
    "uncertain_completion",
    "not_attempted",
    "held",
    "unsupported",
})

TERMINAL_MARKER_VALUES = frozenset({
    "uncertain_completion",
    "not_attempted",
    "held",
})

# Well-formed: ERR=<token> bounded by end or a safe separator (not '!' etc.).
WELL_FORMED_MARKER_RE = re.compile(
    r"AMIGENT_TESTING_ERR=([A-Za-z0-9_]+)(?=$|[\s,;:.)\]])"
)

READ_ONLY_REFUSAL_RE = re.compile(
    r"^AMIGENT_READ_ONLY:\s+\S+ is not offered by this server\s*$"
)


def extract_marker_tokens(text: str) -> tuple[list[str], list[str], bool]:
    """Return (known_values, unknown_values, malformed_present)."""
    text = text or ""
    known: list[str] = []
    unknown: list[str] = []
    malformed = False
    for match in WELL_FORMED_MARKER_RE.finditer(text):
        value = match.group(1)
        if value in KNOWN_MARKER_VALUES:
            known.append(value)
        else:
            unknown.append(value)
    # Every AMIGENT_TESTING_ERR occurrence must be a well-formed marker.
    for m in re.finditer(r"AMIGENT_TESTING_ERR", text):
        if WELL_FORMED_MARKER_RE.match(text, m.start()):
            continue
        malformed = True
    return known, unknown, malformed


def extract_marker(text: str) -> str | None:
    known, unknown, malformed = extract_marker_tokens(text)
    if malformed or unknown or len(set(known)) != 1:
        return None
    return f"AMIGENT_TESTING_ERR={known[0]}"


def tool_error_requires_terminal_hold(text: str) -> bool:
    """Return True when a tool-error must auto-hold the session.

    Semantics match ``classify_provider_failure(..., error_kind=TOOL_ERROR).refuse_further_ordinary_ops``
    for the marker grammar: communications-loss / held / conflicting /
    malformed / ambiguous require a terminal hold. Ordinary READ_ONLY refusals
    and well-formed ``unsupported`` markers do not.
    """
    text = text or ""
    known, unknown, malformed = extract_marker_tokens(text)
    if malformed or unknown:
        return True
    distinct = sorted(set(known))
    if len(distinct) > 1:
        return True
    if len(distinct) == 1:
        if distinct[0] in TERMINAL_MARKER_VALUES:
            return True
        if distinct[0] == "unsupported":
            return False
    if READ_ONLY_REFUSAL_RE.match(text.strip()):
        return False
    # Ambiguous / unrecognised tool error → conservative terminal hold.
    return True


__all__ = [
    "KNOWN_MARKER_VALUES",
    "MARKER_HELD",
    "MARKER_NOT_ATTEMPTED",
    "MARKER_UNCERTAIN",
    "MARKER_UNSUPPORTED",
    "READ_ONLY_REFUSAL_RE",
    "TERMINAL_MARKER_VALUES",
    "WELL_FORMED_MARKER_RE",
    "extract_marker",
    "extract_marker_tokens",
    "tool_error_requires_terminal_hold",
]
