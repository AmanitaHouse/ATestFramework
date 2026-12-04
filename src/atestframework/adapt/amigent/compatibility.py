"""Compatibility assessment for restricted / testing AmiGent profiles.

``readOnlyHint`` never establishes operational safety. Simulated
``testing_mode`` / ``read_only_mode`` are fictional fixture inputs, not verified
AmiGent initialise fields. Independently established runtime assertions are
required before admitting target-communicating operations on non-simulated
exchanges. ``serverInfo.version`` is never treated as AmiGent package identity.
"""

from __future__ import annotations

from dataclasses import dataclass

from atestframework.adapt.mcp.captured import CapturedFixtureExchange
from atestframework.adapt.mcp.exchange import McpExchange, McpToolDescriptor
from atestframework.adapt.mcp.protocol import VERIFIED_PROTOCOL_VERSION
from atestframework.adapt.mcp.simulated import (
    COMBINED_RESTRICTED_TESTING_TOOLS,
    SimulatedMcpExchange,
)
from atestframework.adapt.mcp.isolated_amigent import (
    is_authorised_isolated_amigent_exchange,
)
from atestframework.adapt.mcp.stdio import is_authorised_fixture_exchange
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
_EXPECTED_SCHEMA_TYPE = "object"
_ALLOWED_OPTIONAL_PROPS = frozenset({"machine"})


def _is_restricted_physical_exchange(exchange: McpExchange) -> bool:
    # Lazy import avoids circular import via amigent ↔ mcp.physical_launch.
    from atestframework.adapt.mcp.physical_launch import (
        is_authorised_restricted_physical_exchange,
    )

    return is_authorised_restricted_physical_exchange(exchange)


def _is_supported_exchange(exchange: McpExchange) -> bool:
    if isinstance(exchange, SimulatedMcpExchange):
        return True
    if isinstance(exchange, CapturedFixtureExchange):
        return True
    if is_authorised_fixture_exchange(exchange):
        return True
    if is_authorised_isolated_amigent_exchange(exchange):
        return True
    return _is_restricted_physical_exchange(exchange)


@dataclass(frozen=True)
class RuntimeCompatibilityAssertions:
    """Independently established runtime properties (not MCP initialise fields)."""

    testing_comms_behaviour: bool
    restricted_profile: bool
    runtime_identity_note: str = ""
    claim_tier: CapabilityTier = CapabilityTier.SIMULATED_VERIFICATION
    evidence: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {
            "testing_comms_behaviour": self.testing_comms_behaviour,
            "restricted_profile": self.restricted_profile,
            "runtime_identity_note": self.runtime_identity_note,
            "claim_tier": self.claim_tier.value,
            "evidence": list(self.evidence),
            "note": (
                "Independently established; not fields of the MCP initialise response"
            ),
        }


def later_runtime_verification_prerequisites() -> list[CompatibilityPrerequisite]:
    """Prerequisites for later isolated runtime verification (not this increment)."""
    return [
        CompatibilityPrerequisite(
            identifier="AMIGENT_REQUIRE_TLS",
            description=(
                "REQUIRE_TLS / pinned-TLS behaviour must be independently verified "
                "on the chosen runtime before physical Stage 2"
            ),
            established=False,
            how_to_establish=(
                "Isolated runtime metadata and configuration verification outside "
                "Increment 2"
            ),
        ),
        CompatibilityPrerequisite(
            identifier="update_check_behaviour",
            description=(
                "Update-check / outbound update behaviour must be assessed and "
                "disabled or accepted under operator policy before physical discovery"
            ),
            established=False,
            how_to_establish=(
                "Runtime configuration review; keep live verification outside "
                "this increment"
            ),
        ),
    ]


def assess_restricted_compatibility(
    exchange: McpExchange,
    *,
    claim_tier: CapabilityTier = CapabilityTier.SIMULATED_VERIFICATION,
    runtime_assertions: RuntimeCompatibilityAssertions | None = None,
) -> CompatibilityAssessment:
    """Assess restricted/testing compatibility.

    Simulated exchanges may use fictional testing/read_only assertions on the
    initialise result. Non-simulated exchanges require independently established
    ``runtime_assertions`` — those properties are never invented into MCP metadata.
    """
    if not _is_supported_exchange(exchange):
        raise TypeError(
            "compatibility assessment refuses exchange outside the supported "
            "path (simulated, captured fixture, open_fixture_stdio_exchange, "
            "open_isolated_amigent_stdio_exchange, or "
            "open_restricted_physical_stdio_exchange); forged authorisation or "
            "arbitrary subprocess exchanges are not admitted"
        )
    is_simulated = isinstance(exchange, SimulatedMcpExchange)
    is_fixture = isinstance(exchange, CapturedFixtureExchange) or (
        is_authorised_fixture_exchange(exchange)
    )
    is_isolated = is_authorised_isolated_amigent_exchange(exchange)
    is_physical = _is_restricted_physical_exchange(exchange)
    if (
        not is_simulated
        and not is_fixture
        and not is_isolated
        and not is_physical
        and runtime_assertions is None
    ):
        raise TypeError(
            "non-simulated MCP exchange requires independently established "
            "RuntimeCompatibilityAssertions before initialize/list_tools/call_tool"
        )
    if is_isolated and runtime_assertions is None:
        raise TypeError(
            "isolated AmiGent exchange requires independently established "
            "RuntimeCompatibilityAssertions (MCP metadata alone does not prove "
            "testing/read-only configuration)"
        )
    if is_physical and runtime_assertions is None:
        raise TypeError(
            "restricted physical exchange requires independently established "
            "RuntimeCompatibilityAssertions"
        )
    # Fixture-derived claims remain simulated_verification regardless of caller tier.
    # Isolated path: MCP interface enumeration may use Exposed when assertions say
    # so; Observed is refused (FakeAmiga is not physical). Baseline/behavioural
    # evidence is forced to Simulated in the discovery adapter (R49).
    # Physical path-verification is Simulated; real physical uses caller tier
    # but Observed is never invented here from FakeAmiga evidence.
    if is_simulated or is_fixture:
        claim_tier = CapabilityTier.SIMULATED_VERIFICATION
    elif is_isolated:
        requested = (
            runtime_assertions.claim_tier
            if runtime_assertions is not None
            else CapabilityTier.SIMULATED_VERIFICATION
        )
        if requested is CapabilityTier.OBSERVED:
            claim_tier = CapabilityTier.SIMULATED_VERIFICATION
        else:
            claim_tier = requested
    elif is_physical:
        if getattr(exchange, "path_verification", False):
            claim_tier = CapabilityTier.SIMULATED_VERIFICATION
        else:
            requested = (
                runtime_assertions.claim_tier
                if runtime_assertions is not None
                else CapabilityTier.SIMULATED_VERIFICATION
            )
            claim_tier = requested
    elif runtime_assertions is not None:
        claim_tier = runtime_assertions.claim_tier

    claims: list[CapabilityClaim] = []
    prerequisites: list[CompatibilityPrerequisite] = []
    refusals: list[str] = []

    init = exchange.initialize()
    mcp_metadata = init.actual_mcp_metadata()
    # Never treat serverInfo.version as AmiGent package identity.
    mcp_metadata = {
        **mcp_metadata,
        "server_version_note": (
            "MCP serverInfo.version is not AmiGent package identity"
        ),
    }
    simulated_assertions = {
        "testing_mode": init.testing_mode,
        "read_only_mode": init.read_only_mode,
        "note": (
            "Fictional SimulatedMcpExchange compatibility inputs — not verified "
            "fields of the pinned AmiGent initialise response"
            if is_simulated
            else "Not applicable; initialise does not carry testing/read_only fields"
        ),
    }
    independent_assertions = (
        runtime_assertions.to_dict() if runtime_assertions is not None else {}
    )

    if init.protocol_version and init.protocol_version != VERIFIED_PROTOCOL_VERSION:
        prerequisites.append(
            CompatibilityPrerequisite(
                identifier="mcp_protocol_version",
                description=(
                    f"negotiated protocol {init.protocol_version!r} differs from "
                    f"verified reference {VERIFIED_PROTOCOL_VERSION!r}"
                ),
                established=False,
                how_to_establish="Re-verify protocol compatibility for this runtime",
            )
        )

    claims.append(
        CapabilityClaim(
            kind=CapabilityKind.RUNTIME_IDENTITY,
            identifier=f"{init.server_name}@{init.server_version}",
            tier=claim_tier,
            present=True,
            detail=(
                f"protocol={init.protocol_version}; serverInfo.version is not "
                "package identity"
                + (
                    f"; {runtime_assertions.runtime_identity_note}"
                    if runtime_assertions and runtime_assertions.runtime_identity_note
                    else ""
                )
            ),
            metadata=mcp_metadata,
        )
    )

    if runtime_assertions is not None:
        testing_ok = runtime_assertions.testing_comms_behaviour is True
        profile_ok = runtime_assertions.restricted_profile is True
        if not testing_ok:
            prerequisites.append(
                CompatibilityPrerequisite(
                    identifier="AMIGENT_TESTING",
                    description="Independent assertion: testing_comms_behaviour=false",
                    established=False,
                    how_to_establish="Establish AMIGENT_TESTING behaviour independently",
                )
            )
        if not profile_ok:
            prerequisites.append(
                CompatibilityPrerequisite(
                    identifier="AMIGENT_READ_ONLY",
                    description="Independent assertion: restricted_profile=false",
                    established=False,
                    how_to_establish="Establish restricted profile independently",
                )
            )
    else:
        testing_ok = init.testing_mode is True
        if init.testing_mode is True:
            pass
        elif init.testing_mode is False:
            prerequisites.append(
                CompatibilityPrerequisite(
                    identifier="AMIGENT_TESTING",
                    description="Simulated assertion testing_mode=false",
                    established=False,
                    how_to_establish=(
                        "For offline fixtures set simulated testing_mode=True; for a "
                        "real runtime, independently verify AMIGENT_TESTING later"
                    ),
                )
            )
        else:
            prerequisites.append(
                CompatibilityPrerequisite(
                    identifier="AMIGENT_TESTING",
                    description=(
                        "Simulated testing_mode not asserted; cannot invent Area A "
                        "communications-loss behaviour"
                    ),
                    established=False,
                    how_to_establish=(
                        "Provide simulated testing_mode=True for offline fixtures, or "
                        "later establish AMIGENT_TESTING on a real runtime"
                    ),
                )
            )

        profile_ok = init.read_only_mode is True
        if init.read_only_mode is True:
            pass
        elif init.read_only_mode is False:
            prerequisites.append(
                CompatibilityPrerequisite(
                    identifier="AMIGENT_READ_ONLY",
                    description="Simulated assertion read_only_mode=false",
                    established=False,
                    how_to_establish=(
                        "For offline fixtures set simulated read_only_mode=True; for a "
                        "real runtime, independently verify restricted profile later"
                    ),
                )
            )
        else:
            prerequisites.append(
                CompatibilityPrerequisite(
                    identifier="AMIGENT_READ_ONLY",
                    description=(
                        "Simulated read_only_mode not asserted; cannot invent "
                        "restricted tool surface"
                    ),
                    established=False,
                    how_to_establish=(
                        "Provide simulated read_only_mode=True for offline fixtures, or "
                        "later establish AMIGENT_READ_ONLY on a real runtime"
                    ),
                )
            )

    claims.append(
        CapabilityClaim(
            kind=CapabilityKind.TESTING_COMMS_MARKERS,
            identifier="AMIGENT_TESTING_comms_contract",
            tier=claim_tier,
            present=testing_ok,
            detail=(
                "Area A markers / no automatic reconnect/repeat/fallback/follow-up "
                + (
                    "(independent assertion)"
                    if runtime_assertions is not None
                    else "(simulated assertion)"
                )
            ),
        )
    )

    claims.append(
        CapabilityClaim(
            kind=CapabilityKind.RESTRICTED_RUNTIME_PROFILE,
            identifier="restricted_read_only_testing_profile",
            tier=claim_tier,
            present=profile_ok,
            detail=(
                "Restricted/testing profile "
                + (
                    "(independent assertion)"
                    if runtime_assertions is not None
                    else "(simulated assertion)"
                )
            ),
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

    # When restricted/testing profile is asserted, the pinned seven-tool surface
    # is required — contradictions are refusal grounds, not descriptive notes.
    expected_surface = set(COMBINED_RESTRICTED_TESTING_TOOLS)
    surface_ok = True
    if testing_ok and profile_ok:
        if tool_names != expected_surface:
            surface_ok = False
            refusals.append(
                "contradictory restricted/testing tool surface: expected "
                f"exactly {sorted(expected_surface)}, got {sorted(tool_names)}"
            )
            surface_note = "contradicts pinned seven-tool combined restricted/testing surface"
        else:
            surface_note = "matches pinned seven-tool combined restricted/testing surface"
    elif tool_names == expected_surface:
        surface_note = "matches pinned seven-tool combined restricted/testing surface"
    else:
        surface_note = (
            "enumerated surface differs from pinned seven-tool combined "
            f"restricted/testing set {sorted(expected_surface)}"
        )

    baseline_tool = next((t for t in tools if t.name == REQUIRED_TOOL), None)
    tools_ok = baseline_tool is not None
    schema_ok = True
    if baseline_tool is None:
        refusals.append(f"required tool {REQUIRED_TOOL!r} missing")
        if not tool_names.intersection(ADMITTED_PROVIDER_TOOLS):
            refusals.append(
                "runtime appears to lack Area B baseline capability "
                "(amiga_baseline not exposed)"
            )
    else:
        # Positive restricted/testing fixture requires a compatible machine selector.
        require_machine = bool(testing_ok and profile_ok)
        schema_ok, schema_reason = _schema_compatible(
            baseline_tool, profile_ok, require_machine_selector=require_machine
        )
        if not schema_ok:
            refusals.append(schema_reason)
            tools_ok = False

    claims.append(
        CapabilityClaim(
            kind=CapabilityKind.RESTRICTED_BASELINE,
            identifier=REQUIRED_TOOL,
            tier=claim_tier,
            present=tools_ok and schema_ok and surface_ok,
            detail=(
                (baseline_tool.description if baseline_tool is not None else "missing")
                + f"; {surface_note}"
            ),
            metadata=(baseline_tool.to_dict() if baseline_tool is not None else {}),
        )
    )

    hint_seen = bool(
        baseline_tool and baseline_tool.annotations.get("readOnlyHint") is True
    )
    prerequisites.append(
        CompatibilityPrerequisite(
            identifier="readOnlyHint_not_safety",
            description=(
                "MCP readOnlyHint annotation does not establish operational "
                f"safety (hint_present={hint_seen})"
            ),
            established=True,
            how_to_establish=(
                "Rely on restricted profile + testing communications contract, "
                "not annotations alone"
            ),
        )
    )

    runtime_prereqs = later_runtime_verification_prerequisites()

    if not testing_ok:
        refusals.append(
            "testing-compatible communications behaviour not established "
            "(simulated assertion)"
        )
    if not profile_ok:
        refusals.append(
            "restricted runtime profile not established (simulated assertion)"
        )

    unmet = [p for p in prerequisites if not p.established]
    compatible = (
        tools_ok
        and schema_ok
        and surface_ok
        and testing_ok
        and profile_ok
        and not unmet
    )
    if unmet:
        compatible = False
        for p in unmet:
            refusals.append(f"prerequisite unmet: {p.identifier}: {p.description}")

    assessment = CompatibilityAssessment(
        compatible=compatible,
        claims=claims,
        prerequisites=prerequisites,
        refusal_reasons=refusals,
        read_only_hint_sufficient=False,
        testing_comms_behaviour_established=testing_ok,
        restricted_profile_established=profile_ok,
        required_tools_present=tools_ok and schema_ok and surface_ok,
        mcp_metadata=mcp_metadata,
        simulated_compatibility_assertions=simulated_assertions,
        runtime_verification_prerequisites=runtime_prereqs,
    )
    # Attach independent assertions in mcp_metadata sidecar for evidence.
    if independent_assertions:
        assessment.mcp_metadata = {
            **assessment.mcp_metadata,
            "independent_runtime_assertions": independent_assertions,
        }
    return assessment


def _schema_compatible(
    tool: McpToolDescriptor,
    restricted_profile_asserted: bool,
    *,
    require_machine_selector: bool = False,
) -> tuple[bool, str]:
    schema = tool.input_schema or {}
    if not isinstance(schema, dict):
        return False, f"{tool.name}: input schema is not an object"
    schema_type = schema.get("type")
    if schema_type is None:
        return False, f"{tool.name}: input schema missing type"
    if schema_type != _EXPECTED_SCHEMA_TYPE:
        return False, (
            f"{tool.name}: incompatible input schema type {schema_type!r} "
            f"(expected {_EXPECTED_SCHEMA_TYPE!r})"
        )
    props = schema.get("properties")
    if props is None:
        props = {}
    if not isinstance(props, dict):
        return False, f"{tool.name}: input schema properties must be an object"
    unexpected_props = sorted(set(props) - _ALLOWED_OPTIONAL_PROPS)
    if unexpected_props:
        return False, (
            f"{tool.name}: unexpected schema properties {unexpected_props} "
            "incompatible with restricted baseline inspection"
        )
    if require_machine_selector:
        machine = props.get("machine")
        if not isinstance(machine, dict) or machine.get("type") != "string":
            return False, (
                f"{tool.name}: incompatible machine-selector schema "
                "(properties.machine.type must be 'string')"
            )
    required = schema.get("required")
    if required is None:
        required = []
    if not isinstance(required, list):
        return False, f"{tool.name}: schema required must be a list when present"
    # machine may be optional; anything else required is incompatible.
    bad_required = sorted(set(str(x) for x in required) - {"machine"})
    if bad_required:
        return False, (
            f"{tool.name}: unexpected required fields {bad_required} incompatible "
            "with restricted baseline inspection"
        )
    forbidden = {"command", "path", "data", "exec", "bytes"}
    if forbidden.intersection(str(x) for x in required):
        return False, (
            f"{tool.name}: mutating required fields incompatible with restricted "
            "baseline inspection"
        )
    if restricted_profile_asserted and bad_required:
        return False, (
            f"{tool.name}: contradictory restricted-profile claim with required "
            f"fields {bad_required}"
        )
    for prop, spec in props.items():
        if isinstance(spec, dict) and spec.get("writeOnly") is True:
            return False, (
                f"{tool.name}: contradictory restricted-profile claim "
                f"(writeOnly property {prop!r})"
            )
    return True, ""
