# Project Charter

**Project:** ATestFramework (Amiga Test Framework)
**Organisation:** AmanitaHouse
**Repository:** [https://github.com/AmanitaHouse/ATestFramework](https://github.com/AmanitaHouse/ATestFramework)
**Phase:** Phase 1 Complete — Transitioning to Phase 2 (Capability Discovery Methodology Established)

---

## 1. Mission

ATestFramework exists to establish a reproducible, platform-respecting testing methodology and framework for Amiga-compatible operating systems and their applications. It enables structured verification of operating system and application behaviour while protecting physical target hardware, preserving test evidence off-target, and remaining independent of specific AI models, harnesses, or transport implementations.

## 2. Project Objectives

The agreed objectives of ATestFramework are to:

1. Develop a reproducible methodology for **functional**, **integration**, **compatibility**, **stability**, and **regression** testing of Amiga-compatible operating systems and applications.
2. Target **ApolloOS** running on physical hardware for initial development and validation.
3. Subsequently support **AmigaOS** and potentially other Amiga-compatible environments.
4. Initially utilise **AmiGent** and its Model Context Protocol (MCP) capabilities for remote execution, interaction, observation, and evidence collection, while remaining architecturally independent of both AmiGent and MCP.
5. Support **human-operated**, **model-assisted**, and **model-independent automated** testing.
6. Maintain test specifications independently of individual AI models and execution harnesses.
7. Support **exploratory testing** as a supplementary capability, particularly for application developers.

## 3. Target Platforms and Environments

### 3.1 Platform Progression

- **Initial target (Agreed):** ApolloOS running on physical hardware.
- **Subsequent target (Agreed):** AmigaOS.
- **Potential future targets (Deferred):** Other Amiga-compatible operating systems or environments (for example, alternative classic or next-generation Amiga-compatible distributions, to be scoped in a later phase).

### 3.2 Primary Testing Environments

ATestFramework recognises three primary target testing environments, defined formally in [`TERMINOLOGY.md`](TERMINOLOGY.md):

1. **CLI without Workbench running** — a booted target system whose normal startup initialisation has prepared required operating system services without loading the Workbench desktop. This is explicitly distinct from *booting without `Startup-Sequence`* (see [`TERMINOLOGY.md`](TERMINOLOGY.md) and [`ADR-0002`](adr/0002-target-platform-progression-and-environments.md)).
2. **Workbench** — the target graphical desktop environment. Directory Opus is **not** assumed to be the ApolloOS desktop; Workbench is the target desktop environment.
3. **Installed applications** — user-facing software installed on the target system, including Preferences programs and system utilities.

**Cross-cutting OS services** (such as filesystem handling, memory management, inter-process communication, ARexx, networking, or system libraries) may be exercised from more than one of these environments.

## 4. Operating Modes

ATestFramework is chartered to accommodate four complementary operating modes:

- **Human-operated testing:** An operator executes test procedures or guides execution manually, recording observations and verifying behaviour directly.
- **Model-assisted testing:** An AI model assists with test execution, observation, graphical interaction, triage, or evidence interpretation under the framework's lifecycle and safety rules.
- **Model-independent automated testing:** Test specifications execute deterministically without requiring an AI model in the execution loop.
- **Exploratory testing (supplementary):** Structured yet flexible investigative sessions — particularly useful for application developers — that benefit from the framework's safety gates and progressive evidence collection without requiring a pre-authored pass/fail regression specification.

The framework's persistent-write restrictions and memory protections apply equally to all four operating modes, including one-off operations within them.

## 5. Scope Boundaries

### 5.1 In Scope (Initial Phases)

- Foundational methodology, conceptual architecture, terminology, and decision records.
- Staged capability discovery across documented, exposed, and observed classifications prior to formal test automation ([`CAPABILITY-DISCOVERY.md`](CAPABILITY-DISCOVERY.md), [`ADR-0009`](adr/0009-capability-classification-and-staged-discovery.md)).
- Testing on physical ApolloOS hardware via AmiGent's MCP capabilities (once verified).
- Testing across the three primary environments and cross-cutting OS services using AmigaDOS commands/scripts, native Amiga test executables, graphical interaction via MCP, ARexx, manual verification, or combinations thereof.
- Non-persistent target execution confined to `RAM:`, with explicit handling (constraint or exclusion) of applications that implicitly write to persistent storage.
- Memory-aware execution and progressive host-side evidence persistence.
- Sequential test execution per target system as the initial default, with structured queue continuation, suspension, and resumption ([`ADR-0007`](adr/0007-sequential-test-execution-default.md)).
- Physical operator intervention for target recovery.

### 5.2 Explicitly Out of Scope (Initial Phases)

- Modifying persistent filesystems or boot configuration on the target system.
- Embedding ATestFramework inside AmiGent or coupling ATestFramework to AmiGent's internal implementation.
- Assuming undocumented ApolloOS or AmiGent capabilities.
- Unattended hardware recovery, remote power cycling, and independent video capture.
- Premature commitment to programming languages, test-definition formats, libraries, or runner technologies prior to capability discovery and specification design.

### 5.3 Deferred Capabilities

The following capabilities are recognised as valuable but intentionally deferred beyond initial phases (see [`ROADMAP.md`](ROADMAP.md)):

- Remote power control and automated target reboot/recovery.
- Independent hardware video capture and external observation channels.
- Unattended recovery from target hangs, crashes, or dirty states.
- Controlled persistent-storage or boot-configuration testing (which would require safe snapshot/restore or sacrificial media).
- Non-MCP execution/transport adapters where needed for broader target compatibility.
- Concurrent multi-test execution on a single target, and parallel multi-target orchestration across independent targets, if later justified ([`ADR-0007`](adr/0007-sequential-test-execution-default.md)).

## 6. Relationship to Other Projects

- **AmiGent:** ATestFramework is an independent project that consumes AmiGent's exposed capabilities (initially over MCP). Changes required in AmiGent to support testing should be articulated as external capability requests rather than tight architectural coupling (see [`ADR-0001`](adr/0001-amigent-independence-and-mcp-abstraction.md)).
- **ApolloOS and AmigaOS:** These are systems under test (SUTs). ATestFramework observes and exercises them through documented or verified interfaces without modifying their persistent installations during initial phases.

## 7. Assumptions and Unresolved Charter Matters

### 7.1 Current Assumptions

- A physical ApolloOS test system with operator access is available for subsequent discovery and validation phases.
- A host system (separate from the target) is available to orchestrate tests and persist evidence.
- AmiGent will provide at least a subset of remote execution, file transfer, and observation capabilities over MCP, though exact supported operations remain to be audited.

### 7.2 Unresolved Matters Requiring Discussion

1. **Repository governance and licensing:** Contribution guidelines — the branch-based Pull Request workflow, branch naming, review requirements, the squash-and-merge default, human merge authority, and AI-agent responsibilities — are established in [`CONTRIBUTING.md`](../CONTRIBUTING.md) and [`AGENTS.md`](../AGENTS.md). Open-source licence selection and release cadence have not yet been agreed. Configuring GitHub repository settings to enforce the documented governance remains an operator responsibility.
2. **Baseline hardware and OS configuration:** The reference physical ApolloOS hardware model, installed RAM size, OS version baseline, and standard installed-application set need to be formally documented before Phase 2/3 validation.
3. **Exploratory testing integration:** It is not yet decided whether exploratory sessions share the full 9-stage lifecycle or use a lightweight variant while retaining safety checks and progressive evidence capture.
4. **Scope of future compatible environments:** Which operating systems beyond ApolloOS and AmigaOS (if any) are candidate targets has not yet been prioritised.
5. **Preferences and system utilities with persistent writes:** The boundary between testable read-only/transient behaviour (such as `Use` vs `Save` semantics, where applicable) and excluded persistent-write behaviour requires concrete review per application.
