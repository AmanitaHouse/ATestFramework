# ADR-0001: Independence from AmiGent and MCP Capability Abstraction

- **Status:** Accepted
- **Decision Basis:** Agreed Requirement
- **Date:** 2026-11-28

## Context

ATestFramework requires remote execution, graphical interaction, observation, and evidence collection against physical Amiga-compatible hardware. **AmiGent** and its Model Context Protocol (MCP) capabilities provide the planned initial mechanism for this host-to-target interaction.

At the same time, ATestFramework is intended to outlive any single remote agent, transport protocol, AI model, or execution harness, and must support human-operated, model-assisted, and model-independent automated testing.

## Decision

1. **Agreed requirement:** ATestFramework shall remain an independent project that consumes AmiGent's capabilities rather than becoming part of AmiGent's implementation.
2. **Agreed requirement:** MCP is adopted as the initial enabling technology for target interaction, but must not constrain ATestFramework's longer-term architecture.
3. **Agreed requirement:** Canonical test specifications shall be maintained independently of individual AI models and execution harnesses.
4. **Proposal (architectural mechanism):** All host-to-target interaction should pass through a conceptual **Target Capability Abstraction (adapter boundary)** so that AmiGent/MCP serves as the initial adapter implementation while permitting future non-MCP or alternative-agent adapters without rewriting test specifications or lifecycle logic.

## Rationale

- **Decoupled evolution:** AmiGent can evolve its internal design and MCP surface independently of ATestFramework's test methodology, lifecycle rules, and regression suites.
- **Model independence:** Decoupling specifications from MCP tool schemas and AI prompt conventions enables deterministic model-independent automation alongside model-assisted execution.
- **Future portability:** Supporting AmigaOS or other compatible targets — or environments where MCP is unavailable (such as early-boot states) — requires avoiding hard coupling to a single transport protocol.

Alternatives rejected:
- *Embedding ATestFramework inside AmiGent:* Would conflate remote-control transport concerns with testing methodology and tie test suites to one agent codebase.
- *Authoring tests directly as raw MCP tool sequences or model prompts:* Would break model and harness independence and increase maintenance cost whenever MCP interfaces change.

## Consequences

### Positive
- Clear separation of concerns between testing methodology and target-control transport.
- Test specifications remain portable across execution modes and future target adapters.
- Missing capabilities in AmiGent can be surfaced explicitly at lifecycle stage 1 rather than causing opaque mid-test failures.

### Negative and Trade-Offs
- Introduces an additional conceptual abstraction layer (the capability boundary) that must be designed carefully during Phase 2.
- Requires an explicit capability audit of AmiGent before the adapter contract can be finalised.

### Operational Implications
- Capability gaps identified in AmiGent must be tracked as external dependencies or handled via manual/hybrid test mechanisms rather than private workarounds inside AmiGent's implementation.

## Assumptions

- AmiGent will expose a documented, stable set of MCP capabilities usable by an external host orchestrator.
- Target interaction latency and reliability over AmiGent/MCP are sufficient for sequential test execution and progressive evidence retrieval (to be verified in Phase 2).

## Unresolved Matters

- Exact list of verified MCP operations currently provided by AmiGent on ApolloOS (command execution, file transfer, memory inspection, graphical observation/interaction, ARexx invocation).
- Whether AmiGent's MCP server requires an AI host wrapper or can be invoked directly by a model-independent automated runner.
- How graphical assertions in model-independent tests will be expressed independently of model-specific vision/prompt behaviour.

## Related Documents

- [`CHARTER.md`](../CHARTER.md)
- [`DESIGN-PRINCIPLES.md`](../DESIGN-PRINCIPLES.md) (DP-01)
- [`ARCHITECTURE.md`](../ARCHITECTURE.md) (Section 1.2)
