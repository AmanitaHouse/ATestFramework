# Conceptual Architecture

> **Scope note:** This document describes the **conceptual architecture** of ATestFramework. In accordance with foundational technology-neutrality constraints, it does **not** select programming languages, test-definition formats, libraries, or transport implementations, and it does **not** assume undocumented ApolloOS or AmiGent capabilities.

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
   Drives the common test lifecycle (Section 4) and manages run ordering (agreed initial default: sequential execution per target with structured queue continuation, suspension, and resumption; see Section 6.3 and [`ADR-0007`](adr/0007-sequential-test-execution-default.md)). It supports human-operated, model-assisted, and model-independent automated execution, and can host exploratory sessions under the same safety and evidence discipline.
3. **Safety and Capability Gatekeeper**
   Enforces pre-execution checks before any target-side test action occurs: verifies target identity and environment, confirms adapter/agent capabilities, checks free target memory against test requirements plus OS reserve, blocks operations with known or unclassified persistent-write behaviour under the initial safety profile, and prevents execution against a tainted target. These safety rules apply equally to human-operated, model-assisted, model-independent automated, and exploratory testing, including one-off operations (Section 6.1). Pre-execution checks are complemented by runtime resource protection during execution (Section 6.2), whose mechanisms remain unresolved.
4. **Progressive Evidence Store**
   Durably persists artefacts and timestamped run metadata on the host as they are produced across the lifecycle, so that evidence already persisted survives target crashes, loss of connectivity, and target reboots, and does not accumulate indefinitely in target `RAM:`. It also records the availability state of expected evidence (Section 4.2).
5. **Outcome Classifier and Reporter**
   Records structured results that keep the functional assertion verdict, the execution/infrastructure outcome, and the cleanup/target disposition independent, clearly distinguishing operating system / subject-under-test failures from testing infrastructure, environment, safety-gate, and communications failures (see Section 5 and [`ADR-0008`](adr/0008-failure-classification-separation.md)).
6. **Operator Interface**
   Supports manual test steps, human-observed assertions, exploratory notes, and physical recovery prompts whenever the target enters an unrecoverable or tainted state.

### 1.2 Target Capability Abstraction (Adapter Boundary)

ATestFramework is independent of AmiGent ([`ADR-0001`](adr/0001-amigent-independence-and-mcp-abstraction.md)). All communication with the target flows through a conceptual capability boundary so that MCP is the initial enabling technology rather than a permanent constraint.

**Candidate conceptual capability categories** *(Proposal — exact availability in AmiGent and ApolloOS is NOT assumed and must be established through staged Phase 2 capability discovery; see [`CAPABILITY-DISCOVERY.md`](CAPABILITY-DISCOVERY.md) and [`ADR-0009`](adr/0009-capability-classification-and-staged-discovery.md))*:

- **Liveness and identity probing:** Confirming target reachability, OS/environment state, and whether Workbench is running.
- **Command and process execution:** Running AmigaDOS commands, scripts, or native test executables and capturing exit status and console output.
- **Volatile file transfer and management:** Staging test inputs/executables into `RAM:`, reading outputs/logs from `RAM:`, and cleaning up `RAM:` paths.
- **Resource telemetry:** Querying available target memory and relevant resource indicators.
- **Graphical observation and interaction:** Capturing display state and sending pointer/keyboard or window interaction events (where Workbench or graphical screens are active).
- **ARexx interaction:** Checking ARexx port availability, dispatching ARexx commands, and capturing replies/return codes.

Any capability not supported by the active adapter or environment must fail cleanly at stage 1 (Capability and prerequisite checks) rather than failing mid-test as an apparent OS bug.

**Capability discovery versus formal testing:** Before the adapter contract is finalised, Phase 2 capability discovery independently classifies capabilities as **documented**, **exposed**, and **observed** across applicable target environments via a four-stage progression ([`CAPABILITY-DISCOVERY.md`](CAPABILITY-DISCOVERY.md), [`ADR-0009`](adr/0009-capability-classification-and-staged-discovery.md)). Discovery may precede availability of every capability required by the full nine-stage formal test lifecycle (Section 4), while remaining subject to operator authorisation, persistent-write restrictions, resource protection, progressive evidence preservation, safe cleanup, and recovery requirements. Discovery failures must not automatically be classified as ApolloOS defects.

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

1. **Capability and prerequisite checks:** Confirm target connectivity, target profile compatibility, active environment (for example, Workbench running vs CLI without Workbench running), absence of unresolved target taint, and availability of every capability required by the test specification. Stage 1 is part of normal test admission; it does not clear taint (see Section 6.4).
2. **Resource and safety checks:** Verify that the test conforms to the active safety profile (writes confined to `RAM:`, no known or unclassified persistent-write behaviour) and that available target memory exceeds the test's declared footprint plus the mandatory OS memory reserve. A successful stage 2 check establishes admission at the time of checking only; it does not guarantee continued compliance during execution (Section 6.2).
3. **Capture initial state:** Record baseline target metadata and state relevant to the test (such as free memory, active environment confirmation, relevant `RAM:` state, or initial visual snapshot) and persist it immediately on the host. Where baseline capture consumes significant target resources (for example, staging captures in `RAM:`), it is subject to runtime resource protection (Section 6.2). Stage 4 must not begin unless the baseline needed for stage 8 cleanup verification has been successfully captured and durably persisted.
4. **Prepare the test environment:** Create isolated `RAM:` workspace directories, transfer required scripts/data/native executables into `RAM:`, and establish test-specific preconditions (such as launching a target application or verifying an ARexx port).
5. **Execute the test:** Run the test actions using one or more of the supported mechanisms while streaming or periodically persisting intermediate evidence to the host, subject to runtime resource protection (Section 6.2).
6. **Evaluate assertions:** Compare collected observations, return codes, outputs, or operator verification inputs against the test specification's expected outcomes.
7. **Retrieve evidence (final consolidation of test evidence):** Collect any remaining target-side test evidence generated during stages 3–6 and verify the completeness of the host-side evidence bundle *before* stage 8 removes target-side sources. *Note: This stage complements, rather than replaces, progressive retrieval; evidence generated during stage 8 is persisted progressively by stage 8 itself (Section 4.2 and [`ADR-0004`](adr/0004-progressive-evidence-and-host-persistence.md)).*
8. **Perform cleanup and verify its outcome:** Where cleanup can be established as safe (Section 4.4), terminate test-spawned tasks or applications, delete test-created `RAM:` workspaces, confirm removal of temporary artefacts, and compare post-test baseline indicators (such as memory headroom and environment responsiveness) against the initial state. Cleanup actions and verification results are persisted progressively as stage 8 evidence. Target-side evidence whose host persistence has not been confirmed is not deleted, except at operator direction where its retention compromises target safety (Section 4.2).
9. **Record the result:** Attempted on the host in every case, regardless of the preceding failure, subject to host availability. Persist the result across its three independent dimensions (Section 5), record the completeness of the evidence bundle (including stage 8 evidence and any evidence that is inaccessible, not yet transferred, or lost on reboot), link all host-stored evidence, update the target disposition (including taint), and notify the operator if assessment or recovery is required.

### 4.2 Progressive Evidence Collection

Deferring all evidence transfer to stage 7 creates two unacceptable risks: if the target crashes, locks up, or loses connectivity during stages 4–6, target-side evidence becomes inaccessible and is lost entirely if recovery requires a reboot (which clears `RAM:`); and large intermediate artefacts consume scarce target memory. Therefore:

- Each significant lifecycle milestone (baseline snapshot, step outputs, screenshots, logs, crash diagnostics, cleanup actions, and cleanup verification) is persisted on the host as soon as it is produced.
- Stage 7 acts as the **final retrieval and completeness check for test evidence generated during stages 3–6**, performed before cleanup removes target-side sources.
- Evidence generated during stage 8 is persisted progressively as it is produced; the completeness of the overall evidence bundle, including stage 8 evidence, is recorded in stage 9.
- Where target memory is constrained, already-persisted intermediate artefacts in `RAM:` may be purged during execution once host durability is confirmed.
- **Target safety takes precedence over evidence preservation.** Where retaining untransferred target-side evidence would compromise target safety (for example, by threatening the OS memory reserve), testing halts and operator direction is sought. Any evidence loss that results — including evidence discarded at operator direction — must be recorded explicitly, with its cause.

**Evidence availability states.** A target crash or lockup does not, by itself, necessarily erase `RAM:`; it may instead leave target-side evidence temporarily or permanently unreachable. Evidence is therefore recorded according to its availability state (defined in [`TERMINOLOGY.md`](TERMINOLOGY.md)):

- **Durably persisted on the host** — the host has confirmed a durable write. Only evidence in this state is treated as preserved. Evidence received by the host but not yet durably committed is not treated as durably persisted.
- **Collected but not yet transferred** — the evidence exists on the target (for example, in `RAM:`) and remains retrievable, but has not yet been durably persisted on the host.
- **Inaccessible** — the evidence may still exist on the target but cannot currently be retrieved (for example, because the target is unresponsive or communications have been lost). It may become retrievable again if communications recover without a reboot, although its integrity after a crash cannot be assumed.
- **Lost on reboot** — the evidence was held only on the target and was cleared when the target was restarted.

### 4.3 Abnormal Paths, Interruption, and Uncompleted Cleanup

The lifecycle is explicitly designed for non-ideal execution ([`ADR-0006`](adr/0006-common-test-lifecycle.md)). The following general rules apply to every abnormal path:

1. **Stage 9 is always attempted.** Result recording is attempted on the host regardless of the preceding failure, subject to host availability. Where the host itself is unavailable, the incomplete run must remain detectable and is recorded as soon as the host becomes available.
2. **Evidence is preserved, subject to target safety.** Already-persisted evidence is retained, and the availability state of outstanding evidence is recorded. Where retaining untransferred evidence would compromise target safety, testing halts, operator direction is sought, and any resulting evidence loss is recorded explicitly (Section 4.2).
3. **Cleanup is never attempted blindly.** Cleanup proceeds only where its safety can be established (Section 4.4); otherwise it is withheld and the target is marked tainted.
4. **Unknown target state is treated as taint.** Where the target's state cannot be determined — including communications loss at any stage, a suspected crash or lockup, or a host failure mid-run — the target is marked tainted pending operator assessment and recovery verification (Section 6.4).
5. **Classification follows the established cause, not the stage alone.** Where the cause cannot be established, the ambiguity is preserved rather than resolved by guesswork (Section 5).

| Fault Condition | Required Lifecycle Behaviour |
| --- | --- |
| **Stage 1 failure** (missing capability, wrong environment, prior target taint) | Do not modify target state; skip stages 2–8; attempt stage 9 and record a **prerequisite-blocked** execution outcome (not an OS failure). Cleanup is not required; the target disposition is unchanged. Where the block is test-specific and no unresolved target taint or infrastructure fault prevents safe continuation, subsequent queued tests may be considered (Section 6.3). |
| **Communications loss during stage 1 or 2** | Do not proceed; skip stages 3–8; attempt stage 9 and record a **communications-loss** execution outcome that is not presumed to be a failure of the subject under test. Because the cause (transport or agent fault, or a target crash that may relate to earlier activity) and the target state are unknown, mark the target **tainted (state unknown)** and suspend the affected queue pending operator assessment and recovery verification (Sections 6.3 and 6.4). |
| **Stage 2 failure** (insufficient memory headroom, known or unclassified persistent-write risk) | Do not modify target state; skip stages 3–8; attempt stage 9 and record a **safety-gate blocked** execution outcome. Where the block is test-specific and no unresolved target or infrastructure condition prevents safe continuation, subsequent queued tests may be considered (Section 6.3). |
| **Failure during stage 3 (baseline capture)** | Do not proceed to stage 4, because stage 8 cleanup verification depends on the baseline; persist any partial baseline evidence. If baseline capture left target-side artefacts (for example, staged capture files in `RAM:`), remove them only where cleanup is safe, otherwise mark the target tainted. If the failure arises from communications loss, follow the communications-loss path. Attempt stage 9, classifying the outcome by its established cause. |
| **Failure during stage 4 (preparation)** | Persist partial evidence; where the target remains reachable, consolidate retrievable evidence (stage 7); attempt stage 8 cleanup of partially staged `RAM:` artefacts only where cleanup is safe; classify accurately (setup/infrastructure vs OS failure depending on cause); attempt stage 9. |
| **Failure during stage 5 (execution)** (for example, a target-side command or harness error, an unexpected target state, or a crashed test executable) | Persist evidence gathered to that point; assess whether the target remains reachable and in an assessable state. If so, continue to stage 6 where assertions remain meaningful (a target-side failure may itself be the behaviour under assertion), then stage 7, stage 8 where safe, and stage 9. If not, follow the communications-loss / suspected-crash path. Classify OS vs infrastructure failure by established cause, preserving ambiguity. |
| **Runtime resource budget breach** (stages 4–8, or stage 3 where baseline capture consumes significant target resources) | Respond safely and attempt stage 9 without presuming the cause. *Proposal (unratified response policy, Section 6.2):* avoid further test-driven allocation, preserve evidence subject to target safety, assess target state, attempt cleanup only where safe, and mark the target tainted if a clean baseline cannot be verified. Detection mechanisms and the specific response policy remain unresolved. |
| **Assertion failure during stage 6** | Continue through stages 7, 8, and 9 so full evidence is consolidated and cleanup is still attempted (where safe) and verified. An ordinary assertion failure does not, by itself, prevent subsequent queued tests from executing where cleanup, operational baseline, infrastructure, and subsequent admission checks remain satisfactory (Section 6.3). |
| **Evidence transfer failure** (progressive retrieval or stage 7) with the target still reachable | Record the affected evidence as **collected but not yet transferred**; do not delete target-side copies whose host persistence has not been confirmed. Because cleanup cannot then be verified as complete, mark the target tainted and suspend the affected queue pending an operator decision on the retained evidence (Section 6.3). If retaining that evidence compromises target safety, halt testing and seek operator direction, recording any resulting evidence loss explicitly. Record the evidence incompleteness and an infrastructure outcome in stage 9. |
| **Host persistence or orchestrator failure** (the host cannot durably write evidence or results, or the host runner fails mid-run) | Halt further test steps as safely as possible, because evidence can no longer be preserved; do not delete target-side evidence unless operator direction requires it for target safety (recording the loss explicitly); withhold cleanup actions that would remove unpersisted evidence and perform other cleanup only where safe. Attempt stage 9 by whatever host means remain available, or as soon as host persistence is restored, recording an infrastructure outcome and the evidence integrity as unverified. Treat the target as tainted (state unknown) and suspend the affected queue until assessed and infrastructure is restored (Section 6.3). |
| **Operator interruption or timeout** | Halt execution as safely as possible; persist all evidence gathered to that point; attempt stages 7 and 8 only if the target remains reachable and cleanup is safe; mark the target tainted if cleanup cannot be verified; attempt stage 9 and record an interrupted/timed-out outcome. Operator interruption suspends the affected queue, preserving completed results, evidence, and pending entries (Section 6.3). |
| **Loss of connectivity / suspected target crash or lockup** (stages 3–8) | Preserve all progressively persisted host evidence; record outstanding target-side evidence as **inaccessible**; do **not** assume cleanup succeeded; skip unreachable target operations in stages 7–8 and do not attempt cleanup unless communications recover and cleanup is established as safe; mark the target **tainted / recovery required** and suspend the affected queue; attempt stage 9 and record a communications-loss / suspected-crash outcome; prompt the operator for assessment and physical intervention (Sections 6.3 and 6.4). |
| **Cleanup failure, withheld cleanup, or unverifiable cleanup in stage 8** | Persist cleanup diagnostics (including the reason cleanup was withheld); mark the target **tainted**; record the cleanup disposition independently of the assertion verdict in stage 9; suspend the affected queue against that target until recovery verification clears the taint and the operator authorises resumption (Sections 6.3 and 6.4). |

### 4.4 Cleanup Safety

Cleanup modifies target state and can itself cause harm when performed against a target whose condition is unknown — for example, deleting paths after an unexpected state change, interacting with an unexplained system requester, or terminating tasks that may not belong to the test. Cleanup is therefore attempted only where its safety can be established, and is otherwise withheld rather than attempted blindly (agreed requirement, [`ADR-0006`](adr/0006-common-test-lifecycle.md)).

*Proposal (conceptual preconditions; objective criteria to be defined in Phase 2):* cleanup safety requires at least that:

- the target is reachable and responsive;
- the active environment and target state are consistent with expectations, or any deviation is understood;
- the cleanup scope is limited to artefacts, tasks, and state owned by the test (for example, the test's dedicated `RAM:` workspace); and
- cleanup would not delete target-side evidence whose host persistence has not been confirmed (except at operator direction where retention compromises target safety, Section 4.2).

When cleanup is withheld, the reason is recorded, the target is marked tainted, and the operator is asked to assess it.

---

## 5. Outcome Classification Model (Conceptual)

An agreed founding requirement (DP-14, [`ADR-0008`](adr/0008-failure-classification-separation.md)) is that test outcomes **must distinguish operating system failures from testing infrastructure and communications failures**.

It is also an agreed requirement that each run's result preserves **three independent dimensions**, so that no dimension masks another:

1. the **functional assertion verdict** about the subject under test;
2. the **execution / infrastructure outcome** describing whether and how the lifecycle ran; and
3. the **cleanup / target disposition** describing cleanup and the target's state afterwards.

Each result is also accompanied by the completeness of its evidence bundle, expressed using the evidence availability states (Section 4.2).

The candidate status codes below are **proposals** for illustration and Phase 2 formalisation only. The final status-code schema is **not** ratified.

1. **Functional Assertion Verdict** *(Proposal)*:
   - `PASS` — All automated and/or manual assertions were satisfied. `PASS` describes the functional verdict only; it makes no claim about cleanup or target disposition.
   - `FAIL` — Assertions were validly evaluated, and one or more assertions about OS or application behaviour failed.
   - `INCONCLUSIVE` / `MANUAL_PENDING` — Human verification or further triage is required before a pass/fail verdict can be assigned.
   - `NOT_EVALUATED` — Assertions were not reached or could not be validly evaluated.
2. **Execution / Infrastructure Outcome** *(Proposal)*:
   - `COMPLETED` — The lifecycle ran to its intended end without an infrastructure, safety, communications, or interruption fault.
   - `BLOCKED_PREREQUISITE` — Required capability, environment, or clean-target precondition not met (stage 1).
   - `BLOCKED_SAFETY` — Memory reserve or non-persistent safety constraint prevented execution (stage 2).
   - `INFRASTRUCTURE_ERROR` — Host-side runner, adapter, specification, test-harness, evidence-transfer, or host-persistence defect prevented valid evaluation or recording.
   - `COMMUNICATIONS_LOST` — Transport/MCP connectivity failed at any lifecycle stage. *(Note: On physical hardware, a severe OS crash or lockup can manifest externally as communications loss. Where the host cannot independently distinguish a network/agent drop from an OS freeze without deferred out-of-band video/power tooling, the outcome must preserve that ambiguity until operator inspection clarifies it.)*
   - `INTERRUPTED` — Execution halted by operator request or timeout before completion.
3. **Cleanup / Target Disposition** *(Proposal)*:
   - `CLEANUP_NOT_REQUIRED` — The test modified no target state (for example, it was blocked at stage 1 or 2). This does not, by itself, imply that the target is clean; communications loss during stage 1 or 2 still leaves the target `TAINTED`.
   - `CLEANUP_VERIFIED` — Cleanup was performed and verified against the baseline.
   - `CLEANUP_FAILED` — Cleanup was attempted but failed or could not be verified.
   - `CLEANUP_WITHHELD` — Cleanup was not attempted because the target was unreachable or cleanup safety could not be established (Section 4.4).
   - Target status `CLEAN` or `TAINTED` (with reason, such as failed cleanup or unknown state), which determines eligibility for subsequent tests.

For example, a test may record `PASS` with `COMPLETED` and `CLEANUP_FAILED` / `TAINTED` (the functional behaviour was correct but the target was left dirty), or `PASS` with `COMMUNICATIONS_LOST` and `CLEANUP_WITHHELD` / `TAINTED` (assertions were evaluated before communications were lost during cleanup).

How these dimensions are combined into summary or exit statuses, and how results are aggregated across a suite, remain **unresolved** for Phase 2 (see [`ADR-0008`](adr/0008-failure-classification-separation.md)).

---

## 6. Safety, Isolation, and Resource Management

### 6.1 Non-Persistent Target Guarantee

These rules apply equally to **human-operated**, **model-assisted**, **model-independent automated**, and **exploratory** testing, including **one-off operations** performed outside a formal test specification (for example, a single command or application launch during an exploratory or diagnostic session). They are not limited to automated or repeated execution.

- **Explicit writes:** All test-generated files, staging directories, scripts, native test binaries, and target-side logs are confined to dedicated paths under `RAM:`.
- **Excluded operations:** Tests and operations requiring persistent filesystem or boot configuration modifications are excluded in initial phases.
- **Implicit persistent writes:** Applications (especially Preferences programs and system utilities) must have their automatic or side-effect writes to persistent storage reviewed and classified before being used in any operating mode. Where an application cannot be safely constrained to volatile storage, it is excluded under the initial safety profile.
- **Unknown behaviour is not evidence of safety:** An application, command, or operation whose persistent-write behaviour is unknown or unclassified is treated as potentially persistent and is not admitted until it has been classified. Likewise, the absence of an observed persistent write is not, by itself, proof that none occurs.

How these rules are enforced for exploratory and one-off operations, as opposed to pre-audited test specifications, remains unresolved (Section 7).

### 6.2 Memory Budgeting, OS Reserve, and Runtime Resource Protection

Because `RAM:` shares memory with the operating system and running applications on Amiga-compatible systems:

- Every test specification must conceptually declare (or inherit a default for) its expected target memory footprint (working memory + `RAM:` staging + peak transient artefacts).
- Stage 2 compares free target memory against `(required test footprint + OS memory reserve)`.
- Progressive host-side retrieval (Section 4.2) keeps `RAM:` consumption bounded across multi-step tests.

A successful stage 2 check establishes admission at the time of checking only. Memory consumption can change during execution — for example, through test-induced allocation, leaks, fragmentation, unexpected artefact growth, or activity by other target tasks — so a successful pre-execution check does **not** guarantee continued compliance with the OS memory reserve. Without runtime protection, a breach may only become visible as instability or communications loss.

- **Agreed requirement:** Runtime resource protection is required during target-modifying stages (4–8), and during baseline capture (stage 3) where that activity consumes significant target resources, together with safe responses to resource budget breaches.
- **Proposal (conceptual response, unratified):** A detected budget breach is treated as an abnormal path (Section 4.3): avoid further test-driven allocation, preserve evidence subject to target safety, assess target state, attempt cleanup only where safe, and record the breach without presuming whether it reflects a test-specification defect, an infrastructure effect, or a genuine OS or application failure.
- **Unresolved (Phase 2):** Concrete monitoring mechanisms, sampling frequency, thresholds, enforcement methods, the specific response policy, and the effect of monitoring overhead on the behaviour under test.

### 6.3 Sequential Execution, Queue Orchestration, and Taint Propagation

Under the **agreed** sequential execution default ([`ADR-0007`](adr/0007-sequential-test-execution-default.md)):

- **Sequential per-target orchestration:** Only one admitted test runs against a given target system at a time; each admitted test completes its applicable lifecycle (including stage 8 cleanup verification where applicable, and stage 9 result recording) before another test is admitted against that target. This does not prohibit multitasking or concurrent activity within an individual test, and future parallel execution across independent target systems remains possible.
- **Queue continuation:** An ordinary assertion failure (stage 6) does not, by itself, prevent subsequent queued tests from executing. Continuation requires verified cleanup where applicable, a satisfactory operational baseline, functioning infrastructure, and compliance with each subsequent test's own admission checks (stages 1 and 2). Test-specific prerequisite or resource blocks may permit consideration of subsequent queued tests, provided no unresolved target condition (such as target taint) or infrastructure condition prevents safe continuation.
- **Queue suspension:** The orchestrator suspends the affected target's queue following:
  - failed, withheld, or unverifiable cleanup;
  - unexpected or unverified target state (including target taint);
  - communications loss (at any lifecycle stage);
  - confirmed or suspected target crash or lockup;
  - infrastructure failure preventing safe continuation; or
  - operator interruption.
- **Preservation and resumption:** Suspension preserves all completed results, progressively persisted evidence, and pending queue entries. Following applicable recovery verification (Section 6.4), infrastructure restoration, and explicit operator authorisation, the operator may resume execution by **retrying** the interrupted or affected test or **resuming** with the next pending test.
- **Queue termination:** Distinct from resuming execution, the operator may **terminate** the remaining queue without recovering the target. Termination preserves all completed results and progressively persisted evidence, does **not** clear target taint, and does **not** classify unexecuted tests as failed tests.
- **Retries and unexecuted entries:** Retries constitute separately recorded executions and must not overwrite previous results or evidence. Unexecuted tests (whether pending during suspension or remaining after queue termination) must not be reported as failed tests.

Concrete queue persistence, concrete retry policies, optional fail-fast behaviour, and aggregate suite status remain **unresolved** for Phase 2 ([`ADR-0007`](adr/0007-sequential-test-execution-default.md), [`ADR-0008`](adr/0008-failure-classification-separation.md)).

### 6.4 Recovery Verification and Post-Reboot Recovery States

Taint is cleared only through **recovery verification**, which is distinct from normal test admission. Because stage 1 of every test requires the absence of unresolved taint, a tainted target cannot be returned to service by attempting to admit a test against it. Recovery verification instead:

- follows operator assessment and any recovery action;
- is limited to verification checks and any operator-authorised remediation, rather than test actions;
- requires explicit operator confirmation before taint is cleared ([`ADR-0005`](adr/0005-physical-recovery-and-deferred-automation.md)); and
- records its own evidence and outcome on the host, separately from any test result.

Once taint is cleared, the next test enters stage 1 and performs its own test-specific capability, prerequisite, and safety checks as normal admission.

**Recovery paths.** Physical operator intervention does not necessarily require a reboot. Depending on the situation, the operator may, for example, dismiss a system requester, close an unexpected window, restore a network connection, or reset or reboot the target.

**Post-reboot recovery.** A reboot clears `RAM:` and consequently removes the temporary test workspace and test-generated data residing within it. However, clearing `RAM:` does **not**, by itself, demonstrate that the operating system has returned to a verified operational baseline. Post-reboot recovery therefore distinguishes six progressive states (defined in [`TERMINOLOGY.md`](TERMINOLOGY.md)):

1. **Target restarted** — hardware/OS restart has occurred.
2. **Volatile test workspace cleared** — `RAM:` and test-generated volatile artefacts have been cleared by the restart.
3. **Target reachable** — host-to-target communications have been re-established.
4. **Target operational** — required OS services and the intended testing environment are running normally.
5. **Target baseline verified** — recovery verification baseline checks (environment, free memory/OS reserve, clean `RAM:`) have passed.
6. **Target eligible for subsequent testing** — recovery verification has succeeded, the operator has confirmed recovery, and target taint is cleared; the next test may enter stage 1.

**Recovery without reboot.** Where recovery does not involve a restart, the *target restarted* and *volatile test workspace cleared* states do not apply. Because `RAM:` has **not** been cleared, recovery verification must explicitly establish the state of the test workspace and of any residual test-generated artefacts, tasks, or memory consumption (removing them only where cleanup is safe) before the target baseline can be verified. The remaining states — *target reachable*, *target operational*, *target baseline verified*, and *target eligible for subsequent testing* — still apply.

The exact recovery verification checks, and the criteria for when non-reboot recovery is acceptable versus when a reboot should be required (for example, where operating system integrity may have been compromised by a crash), remain unresolved for Phase 2.

---

## 7. Key Architectural Uncertainties and Open Questions

The following architectural questions are deliberately left open for Phase 2 discovery and design review:

1. **AmiGent and ApolloOS capability verification:** What exact operations are documented, exposed over MCP, and observed on ApolloOS across each target environment (to be established via the four-stage discovery methodology in [`CAPABILITY-DISCOVERY.md`](CAPABILITY-DISCOVERY.md) and [`ADR-0009`](adr/0009-capability-classification-and-staged-discovery.md))?
2. **AmiGent availability in CLI without Workbench running:** Does AmiGent (and its underlying network/transport stack) operate fully in the "CLI without Workbench running" environment, or do any capabilities depend on Workbench/Intuition being active?
3. **Environment transition mechanics:** How will the target switch between "CLI without Workbench running" and "Workbench" cleanly without modifying boot configuration (for example, starting Workbench manually/programmatically from CLI vs operator-selected boot state)?
4. **Distinguishing OS crash from transport drop:** Without deferred independent video capture or remote power control, what lightweight host-side heuristics and operator triage steps best separate a target OS crash from an AmiGent/network failure?
5. **Memory measurement and reserve thresholds:** Which memory pools/metrics must be inspected on ApolloOS (and later AmigaOS), and what OS memory reserve margins are safe for each environment?
6. **Constraining Preferences and system utilities:** Which Preferences programs and utilities support safe volatile-only testing (for example, transient `Use` behaviour versus persistent `Save`), and which must be excluded in initial phases?
7. **Exploratory session lifecycle:** Should exploratory sessions wrap individual actions in lightweight safety gates and continuous evidence logging, or use an interactive variant of the 9-stage lifecycle?
8. **Native test executable lifecycle:** How will native Amiga test executables be built, versioned, transferred into `RAM:`, and kept independent of host-side runner technology?
9. **Runtime resource protection:** How can memory and related resource consumption be monitored during execution using verified capabilities, what thresholds and enforcement methods apply, what is the specific safe response to a breach, and how is monitoring overhead kept from distorting the behaviour under test?
10. **Persistent-write enforcement outside formal specifications:** How is persistent-write classification recorded and checked before exploratory or one-off operations, so that unclassified applications and operations are not used inadvertently?
11. **Cleanup safety and recovery verification criteria:** What objective criteria establish that cleanup is safe to attempt, what checks constitute recovery verification, and when is non-reboot recovery acceptable?
12. **Evidence transfer and host persistence failures:** What retry policy applies to failed evidence transfers, how is integrity of evidence retrieved after a crash assessed, and how are incomplete runs detected after a host failure?
13. **Queue persistence, retry policies, fail-fast behaviour, and suite aggregation:** How is pending queue state persisted on the host, what concrete retry policies or optional fail-fast behaviour should be offered, and how should aggregate suite status summarise completed, retried, blocked, and unexecuted tests ([`ADR-0007`](adr/0007-sequential-test-execution-default.md), [`ADR-0008`](adr/0008-failure-classification-separation.md))?
