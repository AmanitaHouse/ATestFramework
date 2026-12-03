"""Compatibility assessment for restricted / testing AmiGent profiles.

``readOnlyHint`` annotations never establish operational safety. Testing-
compatible communications behaviour and restricted runtime configuration must
be established through an explicit compatibility contract; otherwise
prerequisites are recorded rather than inventing assurance.
"""

from __future__ import annotations

from atestframework.adapt.mcp.exchange import McpExchange, McpInitializeResult, McpToolDescriptor
from atestframework.capability.classification import (
    CapabilityClaim,
    CapabilityKind,
    CapabilityTier,
)
from atestframework.capability.contracts import (
    CompatibilityAssessment,
    CompatibilityPrerequisite,
)

from .admission import ADMITTED_PROVIDER_TOOLS

REQUIRED_TOOL = "amiga_baseline"

# Schema keys we expect for a compatible amiga_baseline tool descriptor.
# Unexpected/incompatible schemas fail closed for discovery admission.
_EXPECTED_SCHEMA_TYPE = "object"


def assess_restricted_compatibility(
    exchange: McpExchange,
    *,
    claim_tier: CapabilityTier = CapabilityTier.SIMULATED_VERIFICATION,
) -> CompatibilityAssessment:
    """Assess whether the exchange presents a restricted/testing-compatible profile.

    For offline simulation, ``claim_tier`` must remain ``SIMULATED_VERIFICATION``.
    This function never upgrades simulated results to Exposed or Observed.
    """
    if claim_tier is CapabilityTier.OBSERVED:
        raise ValueError("compatibility assessment cannot claim Observed from metadata alone")

    claims: list[CapabilityClaim] = []
    prerequisites: list[CompatibilityPrerequisite] = []
    refusals: list[str] = []

    init = exchange.initialize()
    claims.append(
        CapabilityClaim(
            kind=CapabilityKind.RUNTIME_IDENTITY,
            identifier=f"{init.server_name}@{init.server_version}",
            tier=claim_tier,
            present=True,
            detail=f"protocol={init.protocol_version}",
            metadata=init.to_dict(),
        )
    )

    testing_ok, testing_prereq = _assess_testing_mode(init, claim_tier)
    if testing_prereq:
        prerequisites.append(testing_prereq)
    claims.append(
        CapabilityClaim(
            kind=CapabilityKind.TESTING_COMMS_MARKERS,
            identifier="AMIGENT_TESTING_comms_contract",
            tier=claim_tier,
            present=testing_ok,
            detail=(
                "Stable AMIGENT_TESTING_ERR markers and no automatic "
                "reconnect/repeat/fallback/follow-up after communications loss"
            ),
        )
    )

    profile_ok, profile_prereq = _assess_restricted_profile(init, claim_tier)
    if profile_prereq:
        prerequisites.append(profile_prereq)
    claims.append(
        CapabilityClaim(
            kind=CapabilityKind.RESTRICTED_RUNTIME_PROFILE,
            identifier="restricted_read_only_testing_profile",
            tier=claim_tier,
            present=profile_ok,
            detail="Restricted runtime configuration for testing-compatible discovery",
        )
    )

    tools = exchange.list_tools()
    tool_names = {t.name for t in tools}
    claims.append(
        CapabilityClaim(
            kind=CapabilityKind.TOOL_ENUMERATION,
            identifier="mcp_tools_list",
            tier=claim_tier,
            present=True,
            detail=f"{len(tools)} tools enumerated",
            metadata={"tools": sorted(tool_names)},
        )
    )

    baseline_tool = next((t for t in tools if t.name == REQUIRED_TOOL), None)
    tools_ok = baseline_tool is not None
    schema_ok = True
    if baseline_tool is None:
        refusals.append(f"required tool {REQUIRED_TOOL!r} missing")
        # Older runtime without Area A/B
        if not tool_names.intersection(ADMITTED_PROVIDER_TOOLS):
            refusals.append(
                "runtime appears to lack Area B baseline capability "
                "(amiga_baseline not exposed)"
            )
    else:
        schema_ok, schema_reason = _schema_compatible(baseline_tool)
        if not schema_ok:
            refusals.append(schema_reason)
            tools_ok = False

    claims.append(
        CapabilityClaim(
            kind=CapabilityKind.RESTRICTED_BASELINE,
            identifier=REQUIRED_TOOL,
            tier=claim_tier,
            present=tools_ok and schema_ok,
            detail=(
                baseline_tool.description
                if baseline_tool is not None
                else "amiga_baseline not enumerated"
            ),
            metadata=(
                baseline_tool.to_dict() if baseline_tool is not None else {}
            ),
        )
    )

    # Explicitly record that readOnlyHint is insufficient.
    hint_seen = bool(
        baseline_tool
        and baseline_tool.annotations.get("readOnlyHint") is True
    )
    prerequisites.append(
        CompatibilityPrerequisite(
            identifier="readOnlyHint_not_safety",
            description=(
                "MCP readOnlyHint annotation does not establish operational "
                f"safety (hint_present={hint_seen})"
            ),
            established=True,  # the *rule* is established; safety is not
            how_to_establish=(
                "Rely on restricted profile + testing communications contract, "
                "not annotations alone"
            ),
        )
    )

    if not testing_ok:
        refusals.append(
            "testing-compatible communications behaviour not established from metadata"
        )
    if not profile_ok:
        refusals.append(
            "restricted runtime profile not established from metadata"
        )

    compatible = (
        tools_ok
        and schema_ok
        and testing_ok
        and profile_ok
        and not any(not p.established for p in prerequisites if p.identifier != "readOnlyHint_not_safety")
    )
    # Prerequisites that are *unmet requirements* block compatibility.
    unmet = [p for p in prerequisites if not p.established]
    if unmet:
        compatible = False
        for p in unmet:
            refusals.append(f"prerequisite unmet: {p.identifier}: {p.description}")

    return CompatibilityAssessment(
        compatible=compatible,
        claims=claims,
        prerequisites=prerequisites,
        refusal_reasons=refusals,
        read_only_hint_sufficient=False,
        testing_comms_behaviour_established=testing_ok,
        restricted_profile_established=profile_ok,
        required_tools_present=tools_ok and schema_ok,
    )


def _assess_testing_mode(
    init: McpInitializeResult, claim_tier: CapabilityTier
) -> tuple[bool, CompatibilityPrerequisite | None]:
    del claim_tier
    if init.testing_mode is True:
        return True, None
    if init.testing_mode is False:
        return False, CompatibilityPrerequisite(
            identifier="AMIGENT_TESTING",
            description="Server reported testing_mode=false",
            established=False,
            how_to_establish=(
                "Run AmiGent with AMIGENT_TESTING enabled on a runtime that "
                f"includes Area A ({'df51a3167c099ed63eb00e669c626e7b7d70fd5d'})"
            ),
        )
    return False, CompatibilityPrerequisite(
        identifier="AMIGENT_TESTING",
        description=(
            "testing_mode not reported in initialize metadata; cannot assume "
            "Area A communications-loss behaviour"
        ),
        established=False,
        how_to_establish=(
            "Require initialize metadata (or equivalent isolated runtime "
            "verification) confirming AMIGENT_TESTING before target-communicating ops"
        ),
    )


def _assess_restricted_profile(
    init: McpInitializeResult, claim_tier: CapabilityTier
) -> tuple[bool, CompatibilityPrerequisite | None]:
    del claim_tier
    if init.read_only_mode is True:
        return True, None
    if init.read_only_mode is False:
        return False, CompatibilityPrerequisite(
            identifier="AMIGENT_READ_ONLY",
            description="Server reported read_only_mode=false",
            established=False,
            how_to_establish=(
                "Use a restricted/read-only AmiGent profile that exposes "
                "amiga_baseline without general mutation tools"
            ),
        )
    return False, CompatibilityPrerequisite(
        identifier="AMIGENT_READ_ONLY",
        description=(
            "read_only_mode not reported in initialize metadata; cannot assume "
            "restricted tool surface"
        ),
        established=False,
        how_to_establish=(
            "Require initialize metadata confirming AMIGENT_READ_ONLY (or an "
            "equivalent assessed restricted profile) before baseline discovery"
        ),
    )


def _schema_compatible(tool: McpToolDescriptor) -> tuple[bool, str]:
    schema = tool.input_schema or {}
    if not isinstance(schema, dict):
        return False, f"{tool.name}: input schema is not an object"
    schema_type = schema.get("type")
    if schema_type is not None and schema_type != _EXPECTED_SCHEMA_TYPE:
        return False, (
            f"{tool.name}: incompatible input schema type {schema_type!r} "
            f"(expected {_EXPECTED_SCHEMA_TYPE!r})"
        )
    # Reject schemas that require unexpected mandatory target-mutating fields.
    required = schema.get("required")
    if isinstance(required, list):
        forbidden = {"command", "path", "data", "exec", "bytes"}
        bad = sorted(forbidden.intersection(str(x) for x in required))
        if bad:
            return False, (
                f"{tool.name}: unexpected required fields {bad} incompatible "
                "with restricted baseline inspection"
            )
    return True, ""
