"""Map ``amiga_list`` formatted text into a provider-independent listing.

Retains the original formatted listing. Normalises entries only where the
AmiGent line format is unambiguous:

    ``{type:4} {size:>10} {date} {name}``

Date stamps are matched with explicit patterns (FakeAmiga / AmiGent wire stamp
``YYYY-MM-DD HH:MM:SS``, date-only ``YYYY-MM-DD``, classic ``DD-MMM-YY``). A
greedy date token must not consume filename components. Filenames may contain
spaces. Ambiguous lines are recorded as unparsed without inventing structure.

Does **not** infer RAM: write usability, ``T:`` assignment, cleanup safety,
operational baseline, or EXEC readiness.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Literal

from atestframework.capability.classification import CapabilityTier

# AmiGent server.py: f"{e['type']:4} {e['size']:>10} {e['date']} {e['name']}"
_PREFIX_RE = re.compile(
    r"^(?P<type>\S+)\s+(?P<size>-?\d+)\s+(?P<rest>.+)$"
)

# Longer / more specific date forms first so time is not stolen from the name.
_DATE_NAME_PATTERNS = (
    re.compile(
        r"^(?P<date>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\s+(?P<name>.+)$"
    ),
    re.compile(r"^(?P<date>\d{4}-\d{2}-\d{2})\s+(?P<name>.+)$"),
    re.compile(
        r"^(?P<date>\d{1,2}-[A-Za-z]{3}-\d{2}(?: \d{2}:\d{2}:\d{2})?)\s+(?P<name>.+)$"
    ),
)

_KNOWN_TYPES = frozenset({"DIR", "FILE", "LINK", "SOFT"})

ProvenanceSource = Literal[
    "physical_observation",
    "simulated_verification",
    "host_fixture",
]


@dataclass(frozen=True)
class DirectoryEntry:
    entry_type: str
    name: str
    size: int | None
    date: str | None
    raw_line: str
    normalised: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "entry_type": self.entry_type,
            "name": self.name,
            "size": self.size,
            "date": self.date,
            "raw_line": self.raw_line,
            "normalised": self.normalised,
        }


@dataclass(frozen=True)
class ProviderIndependentListing:
    path: str
    recursive: bool
    formatted_listing: str
    empty_directory: bool
    entries: tuple[DirectoryEntry, ...]
    unparsed_lines: tuple[str, ...]
    provenance_tier: str
    provenance_source: str
    interpretation_limits: tuple[str, ...] = field(
        default=(
            "successful_listing_only",
            "no_ram_write_usability_inference",
            "no_t_assign_from_ram_t_presence",
            "no_cleanup_safety_inference",
            "not_verified_operational_baseline",
            "not_exec_or_area_c_readiness",
            "ambiguous_lines_left_unparsed",
        )
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "recursive": self.recursive,
            "formatted_listing": self.formatted_listing,
            "empty_directory": self.empty_directory,
            "entries": [e.to_dict() for e in self.entries],
            "unparsed_lines": list(self.unparsed_lines),
            "provenance_tier": self.provenance_tier,
            "provenance_source": self.provenance_source,
            "interpretation_limits": list(self.interpretation_limits),
            "contents_sensitivity": "operational_local",
        }


class ListMappingError(ValueError):
    """Host-side listing mapping failure."""


def _parse_line(line: str) -> DirectoryEntry | None:
    """Return a normalised entry only when type/size/date/name are unambiguous."""
    prefix = _PREFIX_RE.match(line)
    if not prefix:
        return None
    entry_type = prefix.group("type")
    if entry_type not in _KNOWN_TYPES:
        return None
    try:
        size = int(prefix.group("size"))
    except ValueError:
        return None
    rest = prefix.group("rest")
    date = None
    name = None
    for pat in _DATE_NAME_PATTERNS:
        matched = pat.match(rest)
        if matched is not None:
            date = matched.group("date")
            name = matched.group("name")
            break
    if date is None or name is None or name == "":
        # Ambiguous stamp / name split — do not invent structure.
        return None
    if name != name.strip() or name.strip() == "":
        return None
    return DirectoryEntry(
        entry_type=entry_type,
        name=name,
        size=size,
        date=date,
        raw_line=line,
        normalised=True,
    )


def map_amiga_list(
    formatted_listing: str,
    *,
    path: str = "RAM:",
    recursive: bool = False,
    empty_directory: bool = False,
    provenance_tier: CapabilityTier | str = CapabilityTier.SIMULATED_VERIFICATION,
    provenance_source: str = "simulated_verification",
) -> ProviderIndependentListing:
    if not isinstance(formatted_listing, str):
        raise ListMappingError(
            f"formatted_listing must be str, got {type(formatted_listing).__name__}"
        )
    if path != "RAM:" or recursive is not False:
        raise ListMappingError(
            "map_amiga_list only accepts admitted path=RAM: recursive=False"
        )

    tier = (
        provenance_tier.value
        if isinstance(provenance_tier, CapabilityTier)
        else str(provenance_tier)
    )

    if empty_directory or formatted_listing == "":
        if formatted_listing != "":
            raise ListMappingError(
                "empty_directory flag set but formatted_listing is non-empty"
            )
        return ProviderIndependentListing(
            path=path,
            recursive=False,
            formatted_listing="",
            empty_directory=True,
            entries=(),
            unparsed_lines=(),
            provenance_tier=tier,
            provenance_source=provenance_source,
        )

    entries: list[DirectoryEntry] = []
    unparsed: list[str] = []
    for raw_line in formatted_listing.splitlines():
        if raw_line == "":
            unparsed.append(raw_line)
            continue
        parsed = _parse_line(raw_line)
        if parsed is None:
            unparsed.append(raw_line)
        else:
            entries.append(parsed)

    if not entries and unparsed:
        raise ListMappingError(
            "listing text present but no unambiguous DIR/FILE entries could be parsed"
        )

    return ProviderIndependentListing(
        path=path,
        recursive=False,
        formatted_listing=formatted_listing,
        empty_directory=False,
        entries=tuple(entries),
        unparsed_lines=tuple(unparsed),
        provenance_tier=tier,
        provenance_source=provenance_source,
    )
