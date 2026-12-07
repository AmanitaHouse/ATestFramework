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

# Observation-only execute evidence: framework-owned metadata + observation.
PUBLIC_OBSERVATION_EXECUTE_FIELDS = frozenset(
    {
        "phase",
        "operation",
        "observation",
    }
)

PUBLIC_OBSERVATION_RETRIEVED_FIELDS = frozenset(
    {
        "directory_listing_observation",
        "baseline",
    }
)

PUBLIC_BASELINE_FIELDS = frozenset(
    {
        "free_bytes",
        "paths",
        "owned_paths",
        "environment",
        "fictional",
    }
)

# Markers for a projected retained (historical) baseline — formal observation
# stage 3 never calls amiga_baseline.
PUBLIC_RETAINED_BASELINE_FIELDS = frozenset(
    {
        "retained_observed_baseline",
        "historical_evidence",
        "current_run_observation",
        "retained_baseline_provenance_tier",
        "retained_baseline_provenance_source",
        "retained_baseline_run_id",
        "retained_baseline_observed_at_utc",
    }
)

OBSERVATION_KIND_DIRECTORY_LISTING = "directory_listing"

# In-memory SimulatedAdapter fixtures.
SIMULATED_PROVENANCE_TIER = "simulated"
SIMULATED_PROVENANCE_SOURCE = "simulated_adapter"

# Offline MCP fixture / SimulatedMcpExchange path (still Simulated verification).
OFFLINE_MCP_PROVENANCE_TIER = "simulated_verification"
OFFLINE_MCP_PROVENANCE_SOURCE = "offline_simulated_mcp"

# Actual pinned AmiGent ↔ isolated FakeAmiga (still Simulated verification).
ISOLATED_FAKEAMIGA_PROVENANCE_TIER = "simulated_verification"
ISOLATED_FAKEAMIGA_PROVENANCE_SOURCE = "isolated_amigent_fakeamiga"

# Restricted physical launch path exercised against loopback FakeAmiga
# (path_verification authorisation) — still Simulated verification.
PATH_VERIFICATION_PROVENANCE_TIER = "simulated_verification"
PATH_VERIFICATION_PROVENANCE_SOURCE = "restricted_physical_path_verification"

# Genuine non-fictional restricted physical observation (formal observation
# ownership only). The runner refuses this pair without a verified lease.
OBSERVED_PROVENANCE_TIER = "observed"
PHYSICAL_OBSERVATION_PROVENANCE_SOURCE = "restricted_physical_observation"

SIMULATED_OBSERVATION_PROVENANCE = frozenset(
    {
        (SIMULATED_PROVENANCE_TIER, SIMULATED_PROVENANCE_SOURCE),
        (OFFLINE_MCP_PROVENANCE_TIER, OFFLINE_MCP_PROVENANCE_SOURCE),
        (ISOLATED_FAKEAMIGA_PROVENANCE_TIER, ISOLATED_FAKEAMIGA_PROVENANCE_SOURCE),
        (PATH_VERIFICATION_PROVENANCE_TIER, PATH_VERIFICATION_PROVENANCE_SOURCE),
    }
)
OBSERVED_OBSERVATION_PROVENANCE = frozenset(
    {
        (OBSERVED_PROVENANCE_TIER, PHYSICAL_OBSERVATION_PROVENANCE_SOURCE),
    }
)
ADMITTED_OBSERVATION_PROVENANCE = (
    SIMULATED_OBSERVATION_PROVENANCE | OBSERVED_OBSERVATION_PROVENANCE
)

DEFAULT_INTERPRETATION_LIMITS = (
    "successful_listing_only",
    "no_ram_write_usability_inference",
    "no_t_assign_from_ram_t_presence",
    "no_cleanup_safety_inference",
    "not_verified_operational_baseline",
    "not_exec_or_area_c_readiness",
    "simulated_verification_only",
)

# Observed: one restricted physical listing; never an inventory-correctness oracle.
OBSERVED_INTERPRETATION_LIMITS = (
    "successful_listing_only",
    "no_ram_write_usability_inference",
    "no_t_assign_from_ram_t_presence",
    "no_cleanup_safety_inference",
    "not_verified_operational_baseline",
    "not_exec_or_area_c_readiness",
    "single_restricted_physical_observation",
)


def interpretation_limits_for(provenance_tier: str) -> tuple[str, ...]:
    if provenance_tier == OBSERVED_PROVENANCE_TIER:
        return OBSERVED_INTERPRETATION_LIMITS
    return DEFAULT_INTERPRETATION_LIMITS


def is_observed_observation(observation: Any) -> bool:
    return (
        isinstance(observation, dict)
        and observation.get("provenance_tier") == OBSERVED_PROVENANCE_TIER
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
    interpretation_limits: tuple[str, ...] | list[str] | None = None,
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
    if not isinstance(provenance_tier, str) or not isinstance(provenance_source, str):
        raise ObservationError("provenance_tier and provenance_source must be strings")
    if (provenance_tier, provenance_source) not in ADMITTED_OBSERVATION_PROVENANCE:
        raise ObservationError(
            "observation provenance pair not admitted "
            f"({provenance_tier!r}, {provenance_source!r})"
        )
    expected_limits = interpretation_limits_for(provenance_tier)
    if interpretation_limits is None:
        interpretation_limits = expected_limits
    if not isinstance(interpretation_limits, (list, tuple)):
        raise ObservationError("interpretation_limits must be a list or tuple")
    if tuple(interpretation_limits) != expected_limits:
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
        "provenance_tier": provenance_tier,
        "provenance_source": provenance_source,
        "contents_sensitivity": "operational_local",
        "raw_listing_redacted": True,
        "interpretation_limits": list(expected_limits),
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


def public_directory_listing_observation_from_listing(listing: Any) -> dict[str, Any]:
    """Derive a public observation from a mapped provider listing.

    Copies only public fields. Never retains formatted listing text, entry names,
    or raw lines. Provenance must already be an admitted pair on the listing
    (derived from the trusted exchange context).
    """
    if listing is None:
        raise ObservationError("listing is required")
    path = getattr(listing, "path", None)
    recursive = getattr(listing, "recursive", None)
    empty_directory = getattr(listing, "empty_directory", None)
    entries = getattr(listing, "entries", None)
    unparsed = getattr(listing, "unparsed_lines", None)
    provenance_tier = getattr(listing, "provenance_tier", None)
    provenance_source = getattr(listing, "provenance_source", None)
    if entries is None or unparsed is None:
        raise ObservationError("listing missing entries or unparsed_lines")
    try:
        entry_count = len(entries)
        unparsed_line_count = len(unparsed)
    except TypeError as e:
        raise ObservationError("listing entries/unparsed_lines must be sized") from e
    return public_directory_listing_observation(
        path=path,
        recursive=recursive,
        empty_directory=empty_directory,
        entry_count=entry_count,
        unparsed_line_count=unparsed_line_count,
        provenance_tier=provenance_tier,
        provenance_source=provenance_source,
    )


def build_observation_only_execute_evidence(
    observation: dict[str, Any],
) -> dict[str, Any]:
    """Stage-5 execute evidence for observation-only tests.

    Uses the validated authoritative observation plus framework-owned metadata.
    Does not retain generic adapter output strings or filesystem scratch fields.
    """
    payload = {
        "phase": "execute",
        "operation": "observe_directory_listing",
        "observation": validate_public_directory_listing_observation(observation),
    }
    unknown = set(payload) - PUBLIC_OBSERVATION_EXECUTE_FIELDS
    if unknown:
        raise ObservationError(
            f"observation execute evidence unknown fields: {sorted(unknown)}"
        )
    return payload


def _validate_retained_baseline_markers(
    retained: Any,
    *,
    fictional: Any,
    allow_observed_retained: bool,
    free_bytes: int,
    paths: list[str],
    owned_paths: list[str],
) -> dict[str, Any]:
    """Retained (historical) baseline projection markers — no current-run claim."""
    if not isinstance(retained, dict):
        raise ObservationError("retained baseline markers must be an object")
    keys = set(retained)
    if keys != PUBLIC_RETAINED_BASELINE_FIELDS:
        raise ObservationError(
            "retained baseline markers must be exactly "
            f"{sorted(PUBLIC_RETAINED_BASELINE_FIELDS)}; got {sorted(keys)}"
        )
    if retained.get("historical_evidence") is not True:
        raise ObservationError("retained baseline must declare historical_evidence=true")
    if retained.get("current_run_observation") is not False:
        raise ObservationError(
            "retained baseline must declare current_run_observation=false"
        )
    for name in ("retained_baseline_run_id", "retained_baseline_observed_at_utc"):
        value = retained.get(name)
        if not isinstance(value, str) or not value.strip():
            raise ObservationError(f"retained baseline {name} must be a non-empty string")
    if free_bytes != 0 or paths or owned_paths:
        raise ObservationError(
            "retained baseline projection must not fabricate memory or inventories"
        )
    tier = retained.get("retained_baseline_provenance_tier")
    source = retained.get("retained_baseline_provenance_source")
    if fictional is False:
        if not allow_observed_retained:
            raise ObservationError(
                "retained Observed baseline refused without verified formal "
                "observation ownership"
            )
        if retained.get("retained_observed_baseline") is not True:
            raise ObservationError(
                "non-fictional baseline requires retained_observed_baseline=true"
            )
        if (tier, source) not in OBSERVED_OBSERVATION_PROVENANCE:
            raise ObservationError(
                "retained Observed baseline provenance pair not admitted "
                f"({tier!r}, {source!r})"
            )
    elif fictional is True:
        if retained.get("retained_observed_baseline") is not False:
            raise ObservationError(
                "fictional run must not claim retained_observed_baseline=true"
            )
        if (tier, source) not in SIMULATED_OBSERVATION_PROVENANCE:
            raise ObservationError(
                "retained baseline provenance pair for fictional run must be "
                f"simulated ({tier!r}, {source!r})"
            )
    else:
        raise ObservationError("baseline fictional must be a Boolean")
    return {k: retained[k] for k in sorted(PUBLIC_RETAINED_BASELINE_FIELDS)}


def retained_baseline_markers_from_payload(payload: Any) -> dict[str, Any] | None:
    """Extract retained markers from a stage-3 public baseline payload (or None)."""
    if not isinstance(payload, dict):
        return None
    present = set(payload) & PUBLIC_RETAINED_BASELINE_FIELDS
    if not present:
        return None
    return {k: payload[k] for k in present}


def _validate_live_baseline_markers(
    live: Any, *, fictional: Any, live_admission: Any, free_bytes: int
) -> dict[str, Any]:
    from atestframework.adapt.live_baseline import (
        LiveBaselineError,
        is_genuine_live_admission,
        validate_live_markers,
    )

    if fictional is not False:
        raise ObservationError("live current-run baseline must declare fictional=false")
    try:
        markers = validate_live_markers(live)
    except LiveBaselineError as exc:
        raise ObservationError(str(exc)) from exc
    if not is_genuine_live_admission(live_admission):
        raise ObservationError(
            "live current-run baseline refused without a verified live admission"
        )
    if dict(live_admission.markers) != markers or live_admission.free_bytes != free_bytes:
        raise ObservationError("live current-run baseline does not match its admission")
    return markers


def build_public_baseline_payload(
    *,
    free_bytes: Any,
    paths: Any,
    owned_paths: Any,
    environment: Any,
    fictional: Any = True,
    retained: Any = None,
    allow_observed_retained: bool = False,
    live: Any = None,
    live_admission: Any = None,
) -> dict[str, Any]:
    """Validate and construct an explicitly permitted public baseline payload.

    ``retained`` carries markers for a projected retained (historical) baseline.
    ``fictional=False`` is admitted only with retained Observed markers when the
    runner verified formal-observation ownership, or with ``live`` current-run
    markers carrying a ``LiveBaselineAdmission`` the runner issued.
    """
    if not isinstance(free_bytes, int) or isinstance(free_bytes, bool):
        raise ObservationError("baseline free_bytes must be int")
    if not isinstance(paths, tuple) and not isinstance(paths, list):
        raise ObservationError("baseline paths must be a list or tuple")
    if not isinstance(owned_paths, tuple) and not isinstance(owned_paths, list):
        raise ObservationError("baseline owned_paths must be a list or tuple")
    # Fail closed on element types — no list() coercion of a non-iterable string.
    path_items = []
    for p in paths:
        if not isinstance(p, str):
            raise ObservationError("baseline paths entries must be strings")
        path_items.append(p)
    owned_items = []
    for p in owned_paths:
        if not isinstance(p, str):
            raise ObservationError("baseline owned_paths entries must be strings")
        owned_items.append(p)
    if not isinstance(environment, str) or not environment.strip():
        raise ObservationError("baseline environment must be a non-empty string")
    markers: dict[str, Any] = {}
    if live is not None:
        if retained is not None:
            raise ObservationError("live and retained baseline markers are exclusive")
        markers = _validate_live_baseline_markers(
            live, fictional=fictional, live_admission=live_admission, free_bytes=free_bytes
        )
    elif retained is None:
        if fictional is not True:
            raise ObservationError("baseline fictional must be true for simulated runs")
    else:
        markers = _validate_retained_baseline_markers(
            retained,
            fictional=fictional,
            allow_observed_retained=allow_observed_retained,
            free_bytes=free_bytes,
            paths=path_items,
            owned_paths=owned_items,
        )
    payload = {
        "free_bytes": free_bytes,
        "paths": path_items,
        "owned_paths": owned_items,
        "environment": environment,
        "fictional": fictional,
        **markers,
    }
    from atestframework.adapt.live_baseline import PUBLIC_LIVE_BASELINE_FIELDS

    unknown = (
        set(payload)
        - PUBLIC_BASELINE_FIELDS
        - PUBLIC_RETAINED_BASELINE_FIELDS
        - PUBLIC_LIVE_BASELINE_FIELDS
    )
    if unknown:
        raise ObservationError(f"baseline payload unknown fields: {sorted(unknown)}")
    return payload


def build_observation_retrieved_evidence(
    *,
    observation: dict[str, Any],
    baseline: dict[str, Any] | None,
    include_observation: bool,
    include_baseline: bool,
    allow_observed_retained: bool = False,
    live_admission: Any = None,
) -> dict[str, Any]:
    """Stage-7 retrieved evidence for observation-only tests.

    Observation comes only from the authoritative snapshot. Baseline must be an
    explicitly permitted payload (typically rebuilt from the stage-3 snapshot).
    """
    payload: dict[str, Any] = {}
    if include_observation:
        payload["directory_listing_observation"] = (
            validate_public_directory_listing_observation(observation)
        )
    if include_baseline:
        if baseline is None:
            raise ObservationError("baseline evidence required but baseline missing")
        # Re-validate permitted baseline shape; do not accept arbitrary dicts.
        from atestframework.adapt.live_baseline import PUBLIC_LIVE_BASELINE_FIELDS

        live = (
            {k: baseline[k] for k in PUBLIC_LIVE_BASELINE_FIELDS if k in baseline}
            if isinstance(baseline, dict)
            else {}
        )
        payload["baseline"] = build_public_baseline_payload(
            free_bytes=baseline.get("free_bytes") if isinstance(baseline, dict) else None,
            paths=baseline.get("paths") if isinstance(baseline, dict) else None,
            owned_paths=baseline.get("owned_paths") if isinstance(baseline, dict) else None,
            environment=baseline.get("environment") if isinstance(baseline, dict) else None,
            fictional=baseline.get("fictional") if isinstance(baseline, dict) else None,
            retained=retained_baseline_markers_from_payload(baseline),
            allow_observed_retained=allow_observed_retained,
            live=live or None,
            live_admission=live_admission,
        )
    unknown = set(payload) - PUBLIC_OBSERVATION_RETRIEVED_FIELDS
    if unknown:
        raise ObservationError(
            f"observation retrieved evidence unknown fields: {sorted(unknown)}"
        )
    return payload
