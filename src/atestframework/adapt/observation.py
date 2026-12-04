"""Provider-independent structured observations for formal lifecycle tests.

Public summaries deliberately omit directory entry names and raw listing bodies.
Validation is fail-closed and does not coerce malformed values.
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

# Explicit public execute payload keys (no shallow scrubbing of unknown keys).
PUBLIC_EXECUTE_FIELDS = frozenset(
    {
        "phase",
        "output",
        "paths",
        "owned_paths",
        "allocations",
        "scratch_used_bytes",
        "free_bytes",
        "observation",
    }
)

OBSERVATION_KIND_DIRECTORY_LISTING = "directory_listing"

SIMULATED_PROVENANCE_TIER = "simulated"
SIMULATED_PROVENANCE_SOURCE = "simulated_adapter"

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
    """Malformed, missing, or unbound structured observation (integrity)."""


def public_directory_listing_observation(
    *,
    path: str,
    recursive: bool,
    empty_directory: bool,
    entry_count: int,
    unparsed_line_count: int = 0,
    provenance_tier: str = SIMULATED_PROVENANCE_TIER,
    provenance_source: str = SIMULATED_PROVENANCE_SOURCE,
    interpretation_limits: tuple[str, ...] | list[str] = DEFAULT_INTERPRETATION_LIMITS,
) -> dict[str, Any]:
    """Build a public directory-listing observation (no entry names / raw body)."""
    if not isinstance(path, str) or not path.strip():
        raise ObservationError("path must be a non-empty string")
    if not isinstance(recursive, bool):
        raise ObservationError("recursive must be bool")
    if recursive is not False:
        raise ObservationError(
            "recursive listings are not admitted in this observation slice"
        )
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
    if not isinstance(provenance_tier, str) or provenance_tier != SIMULATED_PROVENANCE_TIER:
        raise ObservationError(
            f"provenance_tier must be {SIMULATED_PROVENANCE_TIER!r} for simulated "
            "observations"
        )
    if (
        not isinstance(provenance_source, str)
        or provenance_source != SIMULATED_PROVENANCE_SOURCE
    ):
        raise ObservationError(
            f"provenance_source must be {SIMULATED_PROVENANCE_SOURCE!r} for "
            "simulated observations"
        )
    if not isinstance(interpretation_limits, (list, tuple)):
        raise ObservationError("interpretation_limits must be a list or tuple")
    if tuple(interpretation_limits) != DEFAULT_INTERPRETATION_LIMITS:
        raise ObservationError("interpretation_limits metadata mismatch")
    if any(not isinstance(x, str) for x in interpretation_limits):
        raise ObservationError("interpretation_limits entries must be strings")
    return {
        "observation_kind": OBSERVATION_KIND_DIRECTORY_LISTING,
        "path": path,
        "recursive": False,
        "empty_directory": empty_directory,
        "entry_count": entry_count,
        "unparsed_line_count": unparsed_line_count,
        "provenance_tier": SIMULATED_PROVENANCE_TIER,
        "provenance_source": SIMULATED_PROVENANCE_SOURCE,
        "contents_sensitivity": "operational_local",
        "raw_listing_redacted": True,
        "interpretation_limits": list(DEFAULT_INTERPRETATION_LIMITS),
    }


def validate_public_directory_listing_observation(value: Any) -> dict[str, Any]:
    """Fail closed if *value* is not a well-formed public directory listing.

    Does not coerce types: malformed values raise ``ObservationError``.
    """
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
    # Pass values through without coercion (constructor enforces types).
    return public_directory_listing_observation(
        path=value["path"],
        recursive=value["recursive"],
        empty_directory=value["empty_directory"],
        entry_count=value["entry_count"],
        unparsed_line_count=value["unparsed_line_count"],
        provenance_tier=value["provenance_tier"],
        provenance_source=value["provenance_source"],
        interpretation_limits=value["interpretation_limits"],
    )


def bind_observation_to_request(
    observation: dict[str, Any],
    *,
    requested_path: str,
    requested_recursive: bool,
) -> dict[str, Any]:
    """Require observation path/recursion to match the requested execute operation."""
    validated = validate_public_directory_listing_observation(observation)
    if not isinstance(requested_path, str) or not requested_path.strip():
        raise ObservationError("requested path must be a non-empty string")
    if not isinstance(requested_recursive, bool):
        raise ObservationError("requested recursive must be bool")
    if requested_recursive is not False:
        raise ObservationError(
            "recursive listings are not admitted in this observation slice"
        )
    if validated["path"] != requested_path:
        raise ObservationError(
            "observation path does not match requested observe_directory_listing path"
        )
    if validated["recursive"] is not False:
        raise ObservationError("observation recursive must be false")
    if validated["recursive"] != requested_recursive:
        raise ObservationError(
            "observation recursive does not match requested operation"
        )
    return dict(validated)


def observation_supports_exact_count_assertions(observation: dict[str, Any]) -> bool:
    """Exact count/emptiness assertions require a fully parsed listing."""
    validated = validate_public_directory_listing_observation(observation)
    return validated["unparsed_line_count"] == 0


def build_public_execute_payload(
    *,
    phase: str,
    output: str,
    paths: list[str],
    owned_paths: list[str],
    allocations: dict[str, int],
    scratch_used_bytes: int,
    free_bytes: int,
    observation: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Construct an explicit public execute payload (no raw-key scrubbing)."""
    if phase != "execute":
        raise ObservationError("public execute payload phase must be 'execute'")
    if not isinstance(output, str):
        raise ObservationError("execute output must be str")
    if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
        raise ObservationError("execute paths must be a list of strings")
    if not isinstance(owned_paths, list) or not all(
        isinstance(p, str) for p in owned_paths
    ):
        raise ObservationError("execute owned_paths must be a list of strings")
    if not isinstance(allocations, dict) or any(
        not isinstance(k, str) or not isinstance(v, int) or isinstance(v, bool)
        for k, v in allocations.items()
    ):
        raise ObservationError("execute allocations must map str→int")
    if not isinstance(scratch_used_bytes, int) or isinstance(scratch_used_bytes, bool):
        raise ObservationError("scratch_used_bytes must be int")
    if not isinstance(free_bytes, int) or isinstance(free_bytes, bool):
        raise ObservationError("free_bytes must be int")
    payload: dict[str, Any] = {
        "phase": "execute",
        "output": output,
        "paths": list(paths),
        "owned_paths": list(owned_paths),
        "allocations": dict(allocations),
        "scratch_used_bytes": scratch_used_bytes,
        "free_bytes": free_bytes,
    }
    if observation is not None:
        payload["observation"] = validate_public_directory_listing_observation(
            observation
        )
    unknown = set(payload) - PUBLIC_EXECUTE_FIELDS
    if unknown:
        raise ObservationError(f"public execute payload unknown fields: {sorted(unknown)}")
    return payload


def public_execute_payload_from_raw(
    raw: Any,
    *,
    observation: dict[str, Any] | None,
) -> dict[str, Any]:
    """Build a public execute payload from adapter output + authoritative observation."""
    if not isinstance(raw, dict):
        raise ObservationError("execute result must be an object")
    for key in (
        "output",
        "paths",
        "owned_paths",
        "allocations",
        "scratch_used_bytes",
        "free_bytes",
    ):
        if key not in raw:
            raise ObservationError(f"execute result missing {key!r}")
    return build_public_execute_payload(
        phase="execute",
        output=raw["output"],
        paths=list(raw["paths"]),
        owned_paths=list(raw["owned_paths"]),
        allocations=dict(raw["allocations"]),
        scratch_used_bytes=raw["scratch_used_bytes"],
        free_bytes=raw["free_bytes"],
        observation=observation,
    )
