# ADR-0002: Target Platform Progression and Primary Testing Environments

- **Status:** Accepted
- **Decision Basis:** Agreed Requirement
- **Date:** 2026-11-28

## Context

ATestFramework aims to test Amiga-compatible operating systems and applications reproducibly across multiple OS families and runtime contexts. Without explicit target scoping and environment definitions, test specifications risk mixing incompatible preconditions, assuming the wrong desktop shell, or conflating distinct CLI boot states.

## Decision

1. **Agreed requirement:** **ApolloOS** running on physical hardware is the initial development and validation target.
2. **Agreed requirement:** **AmigaOS** is the intended subsequent target, with other Amiga-compatible environments potentially supported later.
3. **Agreed requirement:** Testing is structured around three primary environments:
   - **CLI without Workbench running.**
   - **Workbench.**
   - **Installed applications**, including Preferences programs and system utilities.
4. **Agreed requirement:** **Cross-cutting OS services** may be tested from more than one primary environment.
5. **Agreed requirement (explicit boundary):** **Workbench** is the target desktop environment; Directory Opus shall **not** be assumed to be the ApolloOS desktop.
6. **Agreed requirement (explicit distinction):** **CLI without Workbench running** is explicitly distinct from **booting without `Startup-Sequence`** and must not be conflated with it.
7. **Proposal (architectural mechanism):** Platform differences between ApolloOS, AmigaOS, and future targets should be expressed through **Target Profiles** rather than conditional assumptions embedded in the core lifecycle.

## Rationale

- **Physical ApolloOS first:** Validating on real ApolloOS hardware exposes real timing, memory, graphical, and recovery constraints early.
- **AmigaOS compatibility by design:** Modelling target platforms explicitly from Phase 1 reduces rework when AmigaOS support is introduced later.
- **Environment precision:**
  - *CLI without Workbench running* assumes normal startup initialisation has prepared required OS services without starting Workbench, whereas *booting without `Startup-Sequence`* bypasses standard startup configuration (`S:Startup-Sequence`), assigns, drivers, and potentially networking/agent infrastructure. Treating them as identical would produce broken assumptions about available capabilities.
  - Explicitly naming *Workbench* prevents accidental assumptions that Directory Opus is the desktop environment on ApolloOS.

## Consequences

### Positive
- Clear, unambiguous preconditions for every test specification.
- Clean separation between *subject under test* (including cross-cutting OS services) and *execution environment*.
- Reduced risk of ApolloOS-specific assumptions obstructing future AmigaOS support.

### Negative and Trade-Offs
- Tests targeting cross-cutting services may need to be executed across multiple environments, increasing sequential run time.
- Supporting both "CLI without Workbench running" and "Workbench" requires a well-defined, non-persistent way to verify or transition between environments without altering boot configuration.

### Operational Implications
- Stage 1 capability checks must verify the active target environment (for example, confirming Workbench is or is not running) before executing environment-sensitive tests.

## Assumptions

- ApolloOS supports operating in a CLI-without-Workbench state while still exposing required system services (and potentially AmiGent — see Unresolved Matters).
- A reference physical ApolloOS machine and baseline configuration will be defined prior to Phase 3 prototyping.

## Unresolved Matters

- Does AmiGent (and its underlying network/transport stack) operate in the *CLI without Workbench running* environment on ApolloOS, or do any capabilities depend on Workbench/Intuition being active?
- How should the operator or framework transition between *CLI without Workbench running* and *Workbench* without modifying persistent boot configuration?
- Which AmigaOS release(s) and hardware/emulated configurations will form the initial Phase 5 AmigaOS target?
- Will *booting without `Startup-Sequence`* ever be brought into scope as a manual or out-of-band (deferred video capture) test category?

## Related Documents

- [`CHARTER.md`](../CHARTER.md) (Section 3)
- [`DESIGN-PRINCIPLES.md`](../DESIGN-PRINCIPLES.md) (DP-02, DP-03, DP-04, DP-05)
- [`ARCHITECTURE.md`](../ARCHITECTURE.md) (Section 2)
- [`TERMINOLOGY.md`](../TERMINOLOGY.md)
