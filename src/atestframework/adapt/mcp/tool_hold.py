"""Decide whether an MCP tool-error text requires a terminal session hold.

Kept inside ``adapt.mcp`` so the protocol layer does not import the AmiGent
adapter package. Mirrors Area A refuse-further semantics without inventing
ordinary refusals into holds.
"""

from __future__ import annotations

import re

_WELL_FORMED = re.compile(
    r"AMIGENT_TESTING_ERR=([A-Za-z0-9_]+)(?=$|[\s,;:.)\]])"
)
_KNOWN = frozenset({
    "uncertain_completion",
    "not_attempted",
    "held",
    "unsupported",
})
_TERMINAL_VALUES = frozenset({
    "uncertain_completion",
    "not_attempted",
    "held",
})
_READ_ONLY = re.compile(
    r"^AMIGENT_READ_ONLY:\s+\S+ is not offered by this server\s*$"
)


def tool_error_requires_terminal_hold(text: str) -> bool:
    """Return True when the tool-error must auto-hold the session.

    Communications-loss markers, held notices, conflicting/malformed markers and
    otherwise ambiguous tool errors require a terminal hold. Ordinary READ_ONLY
    refusals and well-formed ``unsupported`` markers do not.
    """
    text = text or ""
    known: list[str] = []
    unknown: list[str] = []
    malformed = False
    for match in _WELL_FORMED.finditer(text):
        value = match.group(1)
        if value in _KNOWN:
            known.append(value)
        else:
            unknown.append(value)
    for m in re.finditer(r"AMIGENT_TESTING_ERR", text):
        if not _WELL_FORMED.match(text, m.start()):
            malformed = True
    if malformed or unknown:
        return True
    distinct = sorted(set(known))
    if len(distinct) > 1:
        return True
    if len(distinct) == 1:
        if distinct[0] in _TERMINAL_VALUES:
            return True
        if distinct[0] == "unsupported":
            return False
    if _READ_ONLY.match(text.strip()):
        return False
    # Ambiguous / unrecognised tool error → conservative terminal hold.
    return True
