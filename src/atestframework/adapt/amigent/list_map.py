"""Map ``amiga_list`` formatted text into a provider-independent listing.

Retains the original formatted listing. Normalises entries only where the
AmiGent line format is unambiguous:

    ``{type:4} {size:>10} {date} {name}``

Successful empty listings are first-class. Ambiguous lines are recorded as
unparsed without inventing structure. Does **not** infer RAM: write usability,
``T:`` assignment, cleanup safety, operational baseline, or EXEC readiness.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Literal

from atestframework.capability.classification import CapabilityTie

# AmiGent server.py join format: f"{e['type']:4} {e['size']:>10} {e['date']} {e['name']}"
_ENTRY_RE = re.compile(
    r"^(?P<type>\S+)\s+(?P<size>-?\d+)\s+(?P<date>\S+(?:\s+\S+)?)\s+(?P<name>.+)$"
)

ProvenanceSource = Literal[
    "physical_observation",
    "simulated_verification",
    "host_fixture",
]


@dataclass(frozen=True)
class DirectoryEntry:
    entry_type: st
    name: st
    size: int | None
    date: str | None
    raw_line: st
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
    path: st
    recursive: bool
    formatted_listing: st
    empty_directory: bool
    entries: tuple[DirectoryEntry, ...]
    unparsed_lines: tuple[str, ...]
    provenance_tier: st
    provenance_source: st
    interpretation_limits: tuple[str, ...] = field(
        default=(
            "successful_listing_only",
            "no_ram_write_usability_inference",
            "no_t_assign_from_ram_t_presence",
            "no_cleanup_safety_inference",
            "not_verified_operational_baseline",
            "not_exec_or_area_c_readiness",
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
            # Directory name contents are operational; callers persist locally.
            "contents_sensitivity": "operational_local",
        }


class ListMappingError(ValueError):
    """Host-side listing mapping failure."""


def _parse_line(line: str) -> DirectoryEntry | None:
    match = _ENTRY_RE.match(line)
    if not match:
        return None
    entry_type = match.group("type")
    if entry_type not in {"DIR", "FILE", "LINK", "SOFT"}:
        # Type token present but not one of the known AmiGent types — leave unparsed.
        return None
    try:
        size = int(match.group("size"))
    except ValueError:
        return None
    name = match.group("name")
    if not name:
        return None
    return DirectoryEntry(
        entry_type=entry_type,
        name=name,
        size=size,
        date=match.group("date"),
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
            # Blank line inside a non-empty listing is ambiguous — keep unparsed.
            unparsed.append(raw_line)
            continue
        parsed = _parse_line(raw_line)
        if parsed is None:
            unparsed.append(raw_line)
        else:
            entries.append(parsed)

    if not entries and unparsed:
        # Non-empty text that yielded no unambiguous entries → incomplete/malformed.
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
