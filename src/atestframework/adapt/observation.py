"""Provider-independent structured observations for formal lifecycle tests.

Public summaries deliberately omit directory entry names and raw listing bodies.
"""

from __future__ import annotations

from typing import Any

PUBLIC_DIRECTORY_LISTING_FIELDS = frozenset(
    {
        "observation_kind",
        "path",
        "recursive",
        "empty_directory",
        "entry_count",
        "unparsed_line_count",
        "provenance_tier",
        "provenance_source",
        "contents_sensitivity",
        "raw_listing_redacted",
        "interpretation_limits",
    }
)

OBSERVATION_KIND_DIRECTORY_LISTING = "directory_listing"

DEFAULT_INTERPRETATION_LIMITS = (
    "successful_listing_only",
    "no_ram_write_usability_inference",
    "no_t_assign_from_ram_t_presence",
    "no_cleanup_safety_inference",
    "not_verified_operational_baseline",
    "not_exec_or_area_c_readiness",
    "simulated_verification_only",
)


class ObservationError(ValueError):
    """Malformed or missing structured observation."""


def public_directory_listing_observation(
    *,
    path: str,
    recursive: bool,
    empty_directory: bool,
    entry_count: int,
    unparsed_line_count: int = 0,
    provenance_tier: str = "simulated",
    provenance_source: str = "simulated_adapter",
) -> dict[str, Any]:
    """Build a public directory-listing observation (no entry names / raw body)."""
    if not isinstance(path, str) or not path.strip():
        raise ObservationError("path must be a non-empty string")
    if not isinstance(recursive, bool):
        raise ObservationError("recursive must be bool")
    if not isinstance(empty_directory, bool):
        raise ObservationError("empty_directory must be bool")
    if not isinstance(entry_count, int) or isinstance(entry_count, bool) or entry_count < 0:
        raise ObservationError("entry_count must be a non-negative int")
    if (
        not isinstance(unparsed_line_count, int)
        or isinstance(unparsed_line_count, bool)
        or unparsed_line_count < 0
    ):
        raise ObservationError("unparsed_line_count must be a non-negative int")
    if empty_directory and entry_count != 0:
        raise ObservationError("empty_directory requires entry_count == 0")
    if not empty_directory and entry_count == 0:
        raise ObservationError("non-empty listing requires entry_count > 0")
    return {
        "observation_kind": OBSERVATION_KIND_DIRECTORY_LISTING,
        "path": path,
        "recursive": recursive,
        "empty_directory": empty_directory,
        "entry_count": entry_count,
        "unparsed_line_count": unparsed_line_count,
        "provenance_tier": provenance_tier,
        "provenance_source": provenance_source,
        "contents_sensitivity": "operational_local",
        "raw_listing_redacted": True,
        "interpretation_limits": list(DEFAULT_INTERPRETATION_LIMITS),
    }


def validate_public_directory_listing_observation(value: Any) -> dict[str, Any]:
    """Fail closed if *value* is not a well-formed public directory listing."""
    if not isinstance(value, dict):
        raise ObservationError("observation must be an object")
    unknown = set(value) - PUBLIC_DIRECTORY_LISTING_FIELDS
    if unknown:
        raise ObservationError(
            f"observation contains non-public or unknown fields: {sorted(unknown)}"
        )
    missing = PUBLIC_DIRECTORY_LISTING_FIELDS - set(value)
    if missing:
        raise ObservationError(f"observation missing required fields: {sorted(missing)}")
    if value.get("observation_kind") != OBSERVATION_KIND_DIRECTORY_LISTING:
        raise ObservationError("observation_kind must be directory_listing")
    if value.get("raw_listing_redacted") is not True:
        raise ObservationError("raw_listing_redacted must be true")
    if value.get("contents_sensitivity") != "operational_local":
        raise ObservationError("contents_sensitivity must be operational_local")
    # Re-run constructor checks for typed fields.
    return public_directory_listing_observation(
        path=str(value["path"]),
        recursive=value["recursive"],
        empty_directory=value["empty_directory"],
        entry_count=value["entry_count"],
        unparsed_line_count=value["unparsed_line_count"],
        provenance_tier=str(value["provenance_tier"]),
        provenance_source=str(value["provenance_source"]),
    )
