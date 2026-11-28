# ADR-0009: Capability Classification and Staged Discovery Methodology

- **Status:** Accepted
- **Decision Basis:** Agreed Requirement
- **Date:** 2026-11-28

## Context

ATestFramework is independent of AmiGent and adopts MCP as its initial enabling technology without assuming undocumented ApolloOS or AmiGent capabilities ([`ADR-0001`](0001-amigent-independence-and-mcp-abstraction.md), [`ADR-0002`](0002-target-platform-progression-and-environments.md)). Before designing the host–target capability abstraction contract, formal test specifications, or any implementation, the project must discover what operations AmiGent, its MCP interface, and the physical ApolloOS target actually support, under which environments and preconditions, and with what safety, resource, and error characteristics.

Conducting ad-hoc probing directly against physical hardware risks confusing documentation claims with verified reality, overlooking environment-dependent differences, triggering unintended persistent writes, or misclassifying adapter or discovery failures as operating system defects. A disciplined, staged methodology is therefore required to govern Phase 2 capability discovery.

## Decision

Full operational guidance for this methodology is recorded in [`CAPABILITY-DISCOVERY.md`](../CAPABILITY-DISCOVERY.md). The following requirements are **agreed**:

### 1. Three Independent Capability Classifications (Agreed Requirement)

Capabilities shall be classified along three **independent** dimensions:

- **Documented:** Capabilities described by relevant documentation, source code, or published interfaces.
- **Exposed:** Capabilities actually advertised through the configured MCP interface, including tool names, schemas, and parameters.
- **Observed:** Capabilities demonstrated through controlled interaction with the physical target.

Neither documentation nor interface exposure establishes operational verification; similarly, an exposed or observed capability may lack documentation or diverge from it. Missing, unavailable, untested, unsuccessful, and partially demonstrated capabilities must be distinguishable conceptually, without prematurely selecting concrete status codes.

### 2. Environment-Specific Verification (Agreed Requirement)

- Capabilities shall be recorded against their applicable target environment ([`ADR-0002`](0002-target-platform-progression-and-environments.md)):
  - **CLI without Workbench running** (distinct from *booting without `Startup-Sequence`*).
  - **Workbench** (target desktop; Directory Opus is not assumed).
  - **Installed applications**, including Preferences programs and system utilities.
- **Cross-cutting OS services** remain distinct from execution environments.
- Capability observations must record relevant **target, AmiGent, adapter, and host configuration information**.
- Successful verification of a capability in one environment must **not** automatically establish verification in another.

### 3. Four-Stage Discovery Progression (Agreed Requirement)

Capability discovery shall proceed through four sequential stages, each concluding with review and assessment before progression to the next stage:

1. **Stage 1 — Passive inspection:** Inspect available documentation, source code, interface definitions, and host configuration without interacting with the physical target. Interface metadata retrieval is permitted within Stage 1 **only** where it is established that obtaining it does not invoke target-side operations.
2. **Stage 2 — Read-only target interrogation:** Establish target identity, connectivity, environment, and observable baseline characteristics using appropriately assessed operations. Requires **explicit operator authorisation**. An operation advertised as read-only must **not** automatically be assumed free of persistent side effects.
3. **Stage 3 — Controlled volatile operations:** Verify appropriately bounded operations involving command execution, temporary files, transfers, evidence retrieval, and cleanup. All target-side writes remain confined to `RAM:`. Resource protection and cleanup verification apply ([`ADR-0003`](0003-ram-confinement-and-non-persistent-scope.md)). Requires **explicit operator authorisation**.
4. **Stage 4 — Graphical and application interaction:** Verify applicable screen observation, Workbench interaction, graphical input, and appropriately classified application behaviour. Requires **application-specific persistent-write assessment** ([`ADR-0003`](0003-ram-confinement-and-non-persistent-scope.md)) and **explicit operator authorisation**.

Unsupported, missing, unavailable, or partially demonstrated capabilities are valid discovery findings.

### 4. Conceptual Capability Inventory (Agreed Requirement)

Discovery findings shall be captured using a format-agnostic **conceptual capability inventory** comprising thirteen conceptual information fields, without prematurely selecting a concrete file format or storage technology:

1. Stable capability identifier.
2. Description.
3. Documentation and source references.
4. Exposed interface and schema.
5. Target environment.
6. Preconditions.
7. Safety classification.
8. Observed behaviour.
9. Resource implications.
10. Error and timeout behaviour.
11. Supporting evidence references.
12. Limitations and unresolved matters.
13. Relevant version and configuration information.

The inventory shall **not** be populated with speculative AmiGent capabilities.

### 5. Discovery Versus Formal Testing (Agreed Requirement)

- **Capability discovery** establishes what operations are possible and under what conditions; **formal testing** verifies expected subject-under-test behaviour against defined specifications.
- Capability discovery may precede availability of every capability required by the full nine-stage formal test lifecycle ([`ADR-0006`](0006-common-test-lifecycle.md)).
- Discovery nevertheless remains subject to **operator authorisation**, **persistent-write restrictions** (`RAM:` confinement and implicit persistent-write review), **resource protection**, **progressive evidence preservation**, **safe cleanup**, and **recovery requirements** ([`ADR-0003`](0003-ram-confinement-and-non-persistent-scope.md), [`ADR-0004`](0004-progressive-evidence-and-host-persistence.md), [`ADR-0005`](0005-physical-recovery-and-deferred-automation.md)).
- Capability discovery failures must **not** automatically be classified as ApolloOS defects ([`ADR-0008`](0008-failure-classification-separation.md)).

## Rationale

- **Epistemic accuracy:** Separating documented, exposed, and observed status prevents unverified assumptions from entering the adapter contract or test specifications, and makes gaps between documentation, advertised schemas, and physical behaviour visible.
- **Environment precision:** Capabilities that work under Workbench may behave differently — or fail entirely — in *CLI without Workbench running*, and vice versa. Recording environment and configuration context prevents false generalisation.
- **Graduated physical safety:** Progressing from passive inspection through read-only interrogation and `RAM:`-confined volatile operations before graphical and application interaction minimises risk to the physical ApolloOS target and enforces review gates before higher-risk operations begin.
- **Honest failure attribution:** Keeping discovery distinct from formal testing ensures missing tools, schema mismatches, timeouts, or unsupported operations are recorded as discovery findings rather than misreported as ApolloOS bugs.
- **Technology deferral preserved:** Defining conceptual inventory fields without choosing a serialisation format or storage backend maintains Phase 1/2 technology neutrality.

Alternatives rejected:
- *Treating published documentation or MCP tool listings as verified capabilities:* Risks building specifications and adapter contracts on unverified, broken, or environment-incompatible operations.
- *Unstaged probing directly against the physical target:* Increases risk of unexpected persistent writes, resource exhaustion, or unrecoverable state before baseline characteristics are understood.
- *Requiring the full nine-stage formal test lifecycle before any discovery can occur:* Creates a circular dependency, because lifecycle stages such as resource inspection, baseline capture, and cleanup verification depend on capabilities that discovery is meant to establish.
- *Pre-populating the capability inventory with assumed AmiGent operations:* Violates epistemic discipline and encourages confirmation bias during Phase 2.

## Consequences

### Positive
- Provides a repeatable, auditable Phase 2 methodology grounded in independently verified observations.
- Protects physical hardware with explicit per-stage operator authorisation and review boundaries.
- Produces structured evidence to inform the capability abstraction contract, safety thresholds, and subsequent AmigaOS capability parity audits (Phase 5).

### Negative and Trade-Offs
- Staged review gates introduce deliberate pauses before live hardware interrogation and graphical testing commence.
- Environment-specific verification increases discovery effort when the same capability must be verified separately across *CLI without Workbench running*, *Workbench*, and installed applications.

### Operational Implications
- Actual AmiGent and physical target interrogation does **not** begin until explicitly authorised by the operator, starting with Stage 1 passive inspection.
- Any Stage 1 metadata retrieval against an MCP server must first be confirmed not to trigger target-side operations.
- Read-only claims in documentation or schemas must be assessed for potential side effects before Stage 2 execution.
- Discovery evidence must be progressively persisted on the host and linked to inventory entries, and any target taint arising during discovery requires recovery verification before further target interaction.

## Assumptions

- Relevant AmiGent documentation, source code, or host-side interface definitions will be available for Stage 1 passive inspection prior to physical target interaction.
- The physical ApolloOS target and operator will be available for operator-authorised Stage 2–4 verification once Stage 1 review is complete.

## Unresolved Matters

- Concrete status-code schema for capability verification states (preserving the conceptual distinctions among missing, unavailable, untested, unsuccessful, and partially demonstrated capabilities).
- Concrete file format, schema representation, or storage technology for the capability inventory (deferred until technology/format evaluation).
- Verification that host-side MCP metadata retrieval in the configured environment invokes no target-side operations (to be established during Stage 1).
- Concrete Phase 2 probe sequence, environment-transition procedure between *CLI without Workbench running* and *Workbench*, and application persistent-write audit order.
- Mapping from verified capability inventory findings to the conceptual Target Capability Abstraction (adapter contract).

## Related Documents

- [`CAPABILITY-DISCOVERY.md`](../CAPABILITY-DISCOVERY.md)
- [`DESIGN-PRINCIPLES.md`](../DESIGN-PRINCIPLES.md) (DP-01, DP-04, DP-06, DP-08, DP-14, DP-15)
- [`ARCHITECTURE.md`](../ARCHITECTURE.md) (Sections 1.2, 2, 4, 6)
- [`TERMINOLOGY.md`](../TERMINOLOGY.md)
- [`ROADMAP.md`](../ROADMAP.md) (Phase 2)
- [`ADR-0001`](0001-amigent-independence-and-mcp-abstraction.md)
- [`ADR-0002`](0002-target-platform-progression-and-environments.md)
- [`ADR-0003`](0003-ram-confinement-and-non-persistent-scope.md)
- [`ADR-0004`](0004-progressive-evidence-and-host-persistence.md)
- [`ADR-0005`](0005-physical-recovery-and-deferred-automation.md)
- [`ADR-0006`](0006-common-test-lifecycle.md)
- [`ADR-0008`](0008-failure-classification-separation.md)
