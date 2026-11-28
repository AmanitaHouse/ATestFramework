# Conceptual Architecture

> **Scope note:** This document describes the **conceptual architecture** of ATestFramework. In accordance with Phase 1 constraints, it does **not** select programming languages, test-definition formats, libraries, or transport implementations, and it does **not** assume undocumented ApolloOS or AmiGent capabilities.

For project objectives and scope boundaries, see [`CHARTER.md`](CHARTER.md). For the full list of founding principles, see [`DESIGN-PRINCIPLES.md`](DESIGN-PRINCIPLES.md). For authoritative definitions, see [`TERMINOLOGY.md`](TERMINOLOGY.md).

---

## 1. Architectural Boundaries

ATestFramework separates responsibility across three logical domains: the **Host System**, the **Capability / Adapter Boundary**, and the **Target System**.

```text
+---------------------------------------------------------------------------+
|                                HOST SYSTEM                                |
|                                                                           |
|  +-----------------------+    +----------------------------------------+  |
|  | Canonical Test        |    | Execution Orchestrator                 |  |
|  | Specifications        |--->| (Human / Model-Assisted / Automated /  |  |
|  | (Model- & Harness-    |    |  Exploratory modes)                    |  |
|  |  Independent)         |    +----+---------------+--------------+----+  |
|  +-----------------------+         |               |              |       |
|                                    v               v              v       |
|  +-----------------------+  +-------------+  +-----------+  +----------+  |
|  | Safety & Capability   |  | Progressive |  | Outcome   |  | Operator |  |
|  | Gatekeeper            |  | Evidence    |  | Classifier|  | Interface|  |
|  | (Env, RAM:, Reserve)  |  | Store       |  | & Reporter|  | (Manual/ |  |
|  +-----------+-----------+  +------+------+  +-----------+  | Recovery)|  |
|              |                     ^                        +----------+  |
|              +----------+----------+                                      |
|                         v                                                 |
|  +---------------------------------------------------------------------+  |
|  |          Target Capability Abstraction (Adapter Boundary)           |  |
|  +----------------------------------+----------------------------------+  |
+-------------------------------------|-------------------------------------+
                                      |
                   Initial Adapter: AmiGent via MCP
               (Future adapters possible without changing
                  test specifications or core lifecycle)
                                      |
+-------------------------------------|-------------------------------------+
|                               TARGET SYSTEM                               |
|                (ApolloOS initially; AmigaOS subsequently)                 |
|                                                                           |
|  +---------------------------------------------------------------------+  |
|  | Target Environments:                                                |  |
|  |   1. CLI without Workbench running (distinct from no Startup-Seq.)  |  |
|  |   2. Workbench (target desktop; NOT assumed to be Directory Opus)   |  |
|  |   3. Installed applications (including Preferences & utilities)     |  |
|  | Cross-cutting OS services exercised across one or more environments |  |
|  +---------------------------------------------------------------------+  |
|  +----------------------------------+  +-------------------------------+  |
|  | Testing Mechanisms               |  | Safety & Resource Boundary    |  |
|  | - AmigaDOS commands & scripts    |  | - Test writes confined to RAM:|  |
|  | - Native Amiga test executables  |  | - OS memory reserve respected |  |
|  | - Graphical interaction via MCP  |  | - Persistent storage untouched|  |
|  | - ARexx application interaction  |  +-------------------------------+  |
|  | - Human observation/verification |                                     |
|  | - Hybrid combinations            |                                     |
|  +----------------------------------+                                     |
+---------------------------------------------------------------------------+
```

### 1.1 Host-Side Conceptual Components

1. **Canonical Test Specification Store**
   Holds test definitions independently of any specific AI model, prompt convention, or runner harness. Each specification declares intent, target OS/environment requirements, required capabilities, memory and `RAM:` budget expectations, implicit-write risk classification, execution steps, assertions, evidence expectations, and cleanup rules.
2. **Execution Orchestrator**
   Drives the common test lifecycle (Section 4) and manages run ordering (proposed initial default: sequential execution, see [`ADR-0007`](adr/0007-sequential-test-execution-default.md)). It supports human-operated, model-assisted, and model-independent automated execution, and can host exploratory sessions under the same safety and evidence discipline.
3. **Safety and Capability Gatekeeper**
   Enforces pre-execution checks before any target-side test action occurs: verifies target identity and environment, confirms adapter/agent capabilities, checks free target memory against test requirements plus OS reserve, blocks persistent-write tests under the initial safety profile, and prevents execution against a tainted target.
4. **Progressive Evidence Store**
   Durably persists artefacts and timestamped run metadata on the host as they are produced across the lifecycle, ensuring that evidence survives target crashes or loss of connectivity and does not accumulate indefinitely in target `RAM:`.
5. **Outcome Classifier and Reporter**
   Records structured results that clearly distinguish operating system / subject-under-test failures from testing infrastructure, environment, safety-gate, and communications failures (see Section 5 and [`ADR-0008`](adr/0008-failure-classification-separation.md)).
6. **Operator Interface**
   Supports manual test steps, human-observed assertions, exploratory notes, and physical recovery prompts whenever the target enters an unrecoverable or tainted state.

### 1.2 Target Capability Abstraction (Adapter Boundary)

ATestFramework is independent of AmiGent ([`ADR-0001`](adr/0001-amigent-independence-and-mcp-abstraction.md)). All communication with the target flows through a conceptual capability boundary so that MCP is the initial enabling technology rather than a permanent constraint.

**Candidate conceptual capability categories** *(Proposal — exact availability in AmiGent and ApolloOS is NOT assumed and must be audited in Phase 2)*:

- **Liveness and identity probing:** Confirming target reachability, OS/environment state, and whether Workbench is running.
- **Command and process execution:** Running AmigaDOS commands, scripts, or native test executables and capturing exit status and console output.
- **Volatile file transfer and management:** Staging test inputs/executables into `RAM:`, reading outputs/logs from `RAM:`, and cleaning up `RAM:` paths.
- **Resource telemetry:** Querying available target memory and relevant resource indicators.
- **Graphical observation and interaction:** Capturing display state and sending pointer/keyboard or window interaction events (where Workbench or graphical screens are active).
- **ARexx interaction:** Checking ARexx port availability, dispatching ARexx commands, and capturing replies/return codes.

Any capability not supported by the active adapter or environment must fail cleanly at stage 1 (Capability and prerequisite checks) rather than failing mid-test as an apparent OS bug.

---

## 2. Target Environments and Target Profiles

To support ApolloOS initially and AmigaOS (and potentially other compatible environments) subsequently, target differences are modelled conceptually via **Target Profiles** *(Proposal)* rather than embedded assumptions.

### 2.1 Primary Environments

1. **CLI without Workbench running**
   Normal startup initialisation has completed so required system services are available, but the Workbench desktop is not running. This environment is explicitly distinct from **booting without `Startup-Sequence`**, where standard startup configuration, assigns, and remote agent infrastructure may be absent.
2. **Workbench**
   The target graphical desktop environment. Workbench is assumed as the desktop environment on ApolloOS and AmigaOS; Directory Opus is **not** assumed to be the ApolloOS desktop.
3. **Installed applications (including Preferences and system utilities)**
   Applications installed on the target system, exercised individually or in combination with Workbench and OS services, subject to implicit persistent-write review (Section 6.1).

### 2.2 Cross-Cutting OS Services

Cross-cutting OS services (for example, filesystem handlers, memory management, ARexx, networking, or shared libraries) are modelled as **subjects under test** orthogonal to the **execution environment**. A specification targeting a cross-cutting service may be applicable to one, two, or all three primary environments.

---

## 3. Testing Mechanisms

ATestFramework accommodates six testing mechanisms (individually or in combination):

| Mechanism | Typical Use | Primary Dependencies (to verify in Phase 2) |
| --- | --- | --- |
| **AmigaDOS commands and scripts** | CLI utilities, DOS semantics, filesystem operations in `RAM:`, scripted workflows | Command execution and output/status capture |
| **Native Amiga test executables** | Low-level OS APIs, libraries, memory/task stress, deterministic assertion harnesses staged in `RAM:` | Volatile file transfer to `RAM:`, execution, return-code/output capture, cross-compiled or native binaries |
| **Graphical interaction via MCP** | Workbench behaviour, windows, menus, gadgets, Preferences UI, graphical applications | Workbench/screen active, verified AmiGent MCP GUI/screen capabilities |
| **ARexx-based application interaction** | Scriptable application workflows, inter-application integration, reproducible state inspection | ARexx host availability, verified command dispatch mechanism |
| **Human-observed and manually verified behaviour** | Visual/audio fidelity, complex UI checks, early-boot or non-automatable scenarios | Operator prompts and structured evidence/verdict recording |
| **Combined (hybrid) mechanisms** | For example, launching an app from Workbench, driving it via ARexx or MCP GUI, and verifying outputs via AmigaDOS or human check | Union of required capabilities declared at stage 1 |

---

## 4. Common Test Lifecycle

The following nine-stage conceptual lifecycle is **agreed** ([`ADR-0006`](adr/0006-common-test-lifecycle.md)):

```text
  [1. Capability & Prerequisite Checks]
                  |
                  v
  [2. Resource & Safety Checks]
                  |
                  v
  [3. Capture Initial State]  ================+
                  |                           |
                  v                           |
  [4. Prepare Test Environment] ==============+---> Progressive Evidence
                  |                           |     Retrieval & Host
                  v                           |     Persistence
  [5. Execute Test] ==========================+     (continuous across
                  |                           |      stages 3 to 8)
                  v                           |
  [6. Evaluate Assertions] ===================+
                  |                           |
                  v                           |
  [7. Retrieve Evidence (Final / Consolidate)]+
                  |                           |
                  v                           |
  [8. Perform Cleanup & Verify Outcome] ======+
                  |
                  v
  [9. Record Result]
```

### 4.1 Stage Responsibilities

1. **Capability and prerequisite checks:** Confirm target connectivity, target profile compatibility, active environment (for example, Workbench running vs CLI without Workbench running), absence of unresolved target taint, and availability of every capability required by the test specification.
2. **Resource and safety checks:** Verify that the test conforms to the active safety profile (writes confined to `RAM:`, no excluded implicit persistent writes) and that available target memory exceeds the test's declared footprint plus the mandatory OS memory reserve.
3. **Capture initial state:** Record baseline target metadata and state relevant to the test (such as free memory, active environment confirmation, relevant `RAM:` state, or initial visual snapshot) and persist it immediately on the host.
4. **Prepare the test environment:** Create isolated `RAM:` workspace directories, transfer required scripts/data/native executables into `RAM:`, and establish test-specific preconditions (such as launching a target application or verifying an ARexx port).
5. **Execute the test:** Run the test actions using one or more of the supported mechanisms while streaming or periodically persisting intermediate evidence to the host.
6. **Evaluate assertions:** Compare collected observations, return codes, outputs, or operator verification inputs against the test specification's expected outcomes.
7. **Retrieve evidence (final consolidation):** Collect any remaining target-side evidence from `RAM:` and verify completeness of the host-side evidence bundle. *Note: This stage complements, rather than replaces, progressive retrieval during stages 3–6 and 8 (see [`ADR-0004`](adr/0004-progressive-evidence-and-host-persistence.md)).*
8. **Perform cleanup and verify its outcome:** Terminate test-spawned tasks or applications, delete test-created `RAM:` workspaces, confirm removal of temporary artefacts, and compare post-test baseline indicators (such as memory headroom and environment responsiveness) against the initial state.
9. **Record the result:** Persist the final structured outcome classification (Section 5), link all host-stored evidence, update target taint status if cleanup failed or connectivity was lost, and notify the operator if recovery is required.

### 4.2 Progressive Evidence Collection

Waiting until stage 7 to transfer evidence creates two unacceptable risks: a target crash during stage 4, 5, or 6 destroys all evidence in `RAM:`, and large intermediate artefacts consume scarce target memory. Therefore:

- Each significant lifecycle milestone (baseline snapshot, step outputs, screenshots, logs, crash diagnostics, cleanup verification) is persisted on the host as soon as it is produced.
- Stage 7 acts as the **final retrieval and completeness check** for any remaining artefacts generated during execution or assertion evaluation.
- Where target memory is constrained, already-persisted intermediate artefacts in `RAM:` may be purged during execution once host durability is confirmed.

### 4.3 Abnormal Paths, Interruption, and Uncompleted Cleanup

The lifecycle is explicitly designed for non-ideal execution:

| Fault Condition | Required Lifecycle Behaviour |
| --- | --- |
| **Stage 1 failure** (missing capability, wrong environment, prior target taint) | Do not modify target state; skip stages 2–8; proceed to stage 9 and record an **infrastructure / prerequisite** outcome (not an OS failure). |
| **Stage 2 failure** (insufficient memory headroom, disallowed persistent-write risk) | Do not modify target state; skip stages 3–8; proceed to stage 9 and record a **safety-gate blocked** outcome. |
| **Failure during stage 4 (preparation)** | Persist partial evidence; attempt stage 8 cleanup of any partially staged `RAM:` artefacts; classify accurately (setup/infrastructure vs OS failure depending on cause); record result in stage 9. |
| **Assertion failure during stage 6** | Continue through stages 7, 8, and 9 so full evidence is consolidated and cleanup is still attempted and verified. |
| **Operator interruption or timeout** | Halt execution as safely as possible; persist all evidence gathered to that point; attempt stage 8 cleanup if the target remains responsive; mark target tainted if cleanup cannot be verified; record interrupted/timed-out outcome in stage 9. |
| **Loss of connectivity / suspected target crash or hang** | Immediately preserve all progressively collected host evidence; do **not** assume cleanup succeeded; skip unreachable target operations in stages 7–8; mark target **tainted / recovery required**; record a communications-loss / suspected-crash outcome in stage 9; prompt operator for physical intervention. |
| **Cleanup failure or unverifiable cleanup in stage 8** | Persist cleanup diagnostics; mark the target **tainted**; record the cleanup failure alongside the test outcome in stage 9; halt subsequent sequential tests until the operator confirms recovery. |

---

## 5. Outcome Classification Model (Conceptual)

An agreed founding requirement (DP-14, [`ADR-0008`](adr/0008-failure-classification-separation.md)) is that test outcomes **must distinguish operating system failures from testing infrastructure and communications failures**.

The exact schema and status codes are **proposed** for formalisation in Phase 2, structured conceptually around two primary domains:

1. **Subject-Under-Test (OS / Application) Outcomes** *(Proposal)*:
   - `PASS` — All automated and/or manual assertions satisfied and cleanup verified.
   - `FAIL` — Valid test execution completed, and one or more assertions about OS or application behaviour failed.
   - `INCONCLUSIVE` / `MANUAL_PENDING` — Execution completed, but human verification or further triage is required before a pass/fail verdict can be assigned.
2. **Infrastructure, Environment, Safety, and Communications Outcomes** *(Proposal)*:
   - `BLOCKED_PREREQUISITE` — Required capability, environment, or clean-target precondition not met (stage 1).
   - `BLOCKED_SAFETY` — Memory reserve or non-persistent safety constraint prevented execution (stage 2).
   - `INFRASTRUCTURE_ERROR` — Host-side runner, adapter, specification, or test-harness defect prevented valid evaluation.
   - `COMMUNICATIONS_LOST` — Transport/MCP connectivity failed during execution. *(Note: On physical hardware, a severe OS crash or lockup can manifest externally as communications loss. Where the host cannot independently distinguish a network/agent drop from an OS freeze without deferred out-of-band video/power tooling, the outcome must preserve that ambiguity until operator inspection clarifies it.)*
   - `INTERRUPTED` — Execution halted by operator request or timeout before completion.
3. **Orthogonal Post-Run State Flag** *(Proposal)*:
   - `CLEANUP_VERIFIED` vs `CLEANUP_FAILED` / `TARGET_TAINTED` — Recorded independently so a test that passed its functional assertion but leaked memory or failed cleanup still flags target taint and blocks blindly continuing a sequential suite.

---

## 6. Safety, Isolation, and Resource Management

### 6.1 Non-Persistent Target Guarantee

- **Explicit writes:** All test-generated files, staging directories, scripts, native test binaries, and target-side logs are confined to dedicated paths under `RAM:`.
- **Excluded operations:** Tests requiring persistent filesystem or boot configuration modifications are excluded in initial phases.
- **Implicit persistent writes:** Applications (especially Preferences programs and system utilities) must be reviewed for automatic or side-effect writes to persistent storage before being admitted to non-persistent test suites. Where an application cannot be safely constrained to volatile storage, it is excluded from initial automated runs.

### 6.2 Memory Budgeting and OS Reserve

Because `RAM:` shares memory with the operating system and running applications on Amiga-compatible systems:

- Every test specification must conceptually declare (or inherit a default for) its expected target memory footprint (working memory + `RAM:` staging + peak transient artefacts).
- Stage 2 compares free target memory against `(required test footprint + OS memory reserve)`.
- Progressive host-side retrieval (Section 4.2) keeps `RAM:` consumption bounded across multi-step tests.

### 6.3 Sequential Execution, Taint Propagation, and Post-Reboot Recovery

Under the **proposed** sequential execution default ([`ADR-0007`](adr/0007-sequential-test-execution-default.md)), only one test runs on a given physical target at a time. If stage 8 fails to verify cleanup — or cannot execute due to connectivity loss — the target is marked **tainted**, and the orchestrator must stop executing further tests against that target until physical operator intervention and post-reboot verification confirm a clean operational baseline.

A reboot clears `RAM:` and consequently removes the temporary test workspace and test-generated data residing within it. However, clearing `RAM:` does **not**, by itself, demonstrate that the operating system has returned to a verified operational baseline. Post-reboot recovery therefore distinguishes six progressive states (defined in [`TERMINOLOGY.md`](TERMINOLOGY.md)):

1. **Target restarted** — hardware/OS restart has occurred.
2. **Volatile test workspace cleared** — `RAM:` and test-generated volatile artefacts have been cleared by the restart.
3. **Target reachable** — host-to-target communications have been re-established.
4. **Target operational** — required OS services and the intended testing environment are running normally.
5. **Target baseline verified** — baseline state checks (environment, free memory/OS reserve, clean `RAM:`) have passed.
6. **Target eligible for subsequent testing** — target taint is cleared and the next test may enter stage 1.

---

## 7. Key Architectural Uncertainties and Open Questions

The following architectural questions are deliberately left open for Phase 2 discovery and design review:

1. **AmiGent and ApolloOS capability verification:** What exact MCP operations does AmiGent expose today (command execution, binary transfer, memory inspection, Workbench/GUI capture and input, ARexx invocation), and how do they behave on ApolloOS?
2. **AmiGent availability in CLI without Workbench running:** Does AmiGent (and its underlying network/transport stack) operate fully in the "CLI without Workbench running" environment, or do any capabilities depend on Workbench/Intuition being active?
3. **Environment transition mechanics:** How will the target switch between "CLI without Workbench running" and "Workbench" cleanly without modifying boot configuration (for example, starting Workbench manually/programmatically from CLI vs operator-selected boot state)?
4. **Distinguishing OS crash from transport drop:** Without deferred independent video capture or remote power control, what lightweight host-side heuristics and operator triage steps best separate a target OS crash from an AmiGent/network failure?
5. **Memory measurement and reserve thresholds:** Which memory pools/metrics must be inspected on ApolloOS (and later AmigaOS), and what OS memory reserve margins are safe for each environment?
6. **Constraining Preferences and system utilities:** Which Preferences programs and utilities support safe volatile-only testing (for example, transient `Use` behaviour versus persistent `Save`), and which must be excluded in initial phases?
7. **Exploratory session lifecycle:** Should exploratory sessions wrap individual actions in lightweight safety gates and continuous evidence logging, or use an interactive variant of the 9-stage lifecycle?
8. **Native test executable lifecycle:** How will native Amiga test executables be built, versioned, transferred into `RAM:`, and kept independent of host-side runner technology?
