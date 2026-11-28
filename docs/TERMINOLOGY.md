# Terminology

This glossary establishes a shared vocabulary for ATestFramework. Where a term carries a specific boundary or distinction in this project (such as target environments or documentation statuses), that definition is authoritative across all repository documents.

---

## Governance and Documentation Status Terms

### Agreed Requirement
A requirement, boundary, or principle that has been explicitly confirmed as part of the project's foundation.

### Proposal
A recommended default or design direction that has not yet been formally confirmed and remains open to revision following review or discovery.

### Assumption
A condition treated as provisionally true for design purposes that has not yet been independently verified and must be validated before implementation depends on it.

### Unresolved Design Matter (Open Question)
A design decision, technical capability, or operational detail intentionally left open because insufficient evidence or stakeholder consensus currently exists to resolve it.

---

## Systems and Actors

### Host System (Host)
The computer external to the target machine that stores canonical test specifications, coordinates test execution, performs safety gating, persists collected evidence, and presents outcomes and recovery prompts to the operator.

### Target System (Target / System Under Test, SUT)
The Amiga-compatible machine and operating system environment being tested — initially **ApolloOS** running on physical hardware, and subsequently **AmigaOS** and potentially other compatible environments.

### AmiGent
An independent external agent/service that exposes remote execution, interaction, observation, and evidence-collection capabilities for Amiga-compatible targets (initially via MCP). ATestFramework consumes AmiGent's capabilities without becoming part of AmiGent's implementation.

### MCP (Model Context Protocol)
The initial enabling protocol used to communicate with AmiGent's capabilities. MCP is treated as an initial adapter boundary rather than a permanent architectural constraint on ATestFramework.

### Operator
The human user overseeing test execution, performing manual observations or verifications when required, and carrying out physical recovery actions on the target hardware.

---

## Target Testing Environments

### CLI without Workbench Running
A target testing environment in which the operating system has completed its normal startup initialisation (providing standard assigns, libraries, and required system/agent services as configured), **without** the Workbench graphical desktop running.

> **Important distinction:** *CLI without Workbench running* is **not** the same as *booting without `Startup-Sequence`*.

### Booting without `Startup-Sequence`
A minimal early-boot diagnostic shell state obtained by bypassing `S:Startup-Sequence`. In this state, standard startup configuration, assigns, drivers, networking, and remote agent infrastructure may be absent. It is **not** interchangeable with the *CLI without Workbench running* environment and is not assumed to support standard remote MCP execution.

### Workbench
The target graphical desktop environment for ApolloOS and AmigaOS. Directory Opus is **not** assumed to be the ApolloOS desktop; Workbench is the target desktop environment for ATestFramework.

### Installed Applications
User-facing software installed on the target system, explicitly including **Preferences** programs and **system utilities**, exercised as one of the three primary testing environments.

### Cross-Cutting OS Services
Operating system subsystems and shared services (for example, filesystem handlers, memory management, inter-process communication, ARexx hosts, graphics/windowing subsystems, networking, or shared libraries) whose behaviour spans environments and may be tested from CLI, Workbench, or installed applications.

---

## Execution Modes and Testing Types

### Human-Operated Testing
Test execution initiated, guided, or verified directly by a human operator using ATestFramework procedures and evidence recording.

### Model-Assisted Testing
Test execution in which an AI model assists with orchestration, interaction (such as graphical interaction), observation, or triage while adhering to ATestFramework's lifecycle, safety rules, and model-independent specifications.

### Model-Independent Automated Testing
Deterministic automated execution of test specifications that does not require an AI model at runtime.

### Exploratory Testing
A supplementary, investigative testing approach — particularly useful for application developers — where a human or model-assisted tester probes system or application behaviour without a rigid pre-authored assertion script, while still benefiting from ATestFramework's safety boundaries and progressive evidence capture. Exploratory testing, including any one-off operation within it, remains subject to the same persistent-write restrictions and memory protections as every other operating mode.

### Testing Categories
- **Functional testing:** Verifying that a command, OS service, desktop feature, or application performs its intended behaviour under defined inputs and preconditions.
- **Integration testing:** Verifying interactions across multiple OS services, components, or applications (for example, ARexx coordination, clipboard/data exchange, or Workbench-to-application workflows).
- **Compatibility testing:** Verifying consistent behaviour across target OS versions, environments, or platforms (such as ApolloOS and AmigaOS).
- **Stability testing:** Verifying reliable operation under repeated, sustained, or resource-constrained execution without crashes, hangs, or progressive resource degradation.
- **Regression testing:** Re-running established test specifications to detect unintended behavioural changes following OS, library, or application updates.

---

## Lifecycle, Safety, and Outcome Terms

### Test Specification
A structured, model-independent and harness-independent definition of a test's intent, target environment, prerequisites, resource requirements, steps, assertions, evidence expectations, and cleanup requirements.

### Capability Check
A pre-execution verification (lifecycle stage 1) confirming that the target system and active adapter/agent provide all capabilities and prerequisites required by a test specification. Capability checks form part of normal test admission and do not clear target taint (see *Recovery Verification*).

### Resource and Safety Check (Safety Gate)
A pre-execution verification (lifecycle stage 2) confirming that the target has sufficient memory headroom (including the OS memory reserve), that target-side writes are confined to `RAM:`, and that safety constraints are satisfied before the test begins. A successful check establishes admission at the time of checking only; it does not guarantee continued compliance during execution.

### Runtime Resource Protection
Protection of target resources — principally memory and the OS memory reserve — during target-modifying lifecycle stages and during baseline capture where that activity consumes significant target resources, complementing the pre-execution resource and safety check, together with safe responses to resource budget breaches. Concrete monitoring mechanisms, thresholds, and enforcement methods are unresolved.

### `RAM:` Confinement
The rule that all target-side files, temporary data, staging artefacts, and logs generated by test execution must reside exclusively in the target's volatile `RAM:` device rather than persistent storage.

### Implicit Persistent Write
A write to persistent storage performed automatically or indirectly by an application, utility, Preferences program, or OS component as a side effect of launching, running, configuring, or closing, even when the test itself only writes to `RAM:`. Where persistent-write behaviour is unknown or unclassified, it is treated as potentially persistent rather than as safe.

### OS Memory Reserve
The minimum amount of free target memory that must remain unallocated by test payloads and `RAM:` artefacts so the operating system and remote-access infrastructure remain stable during test execution.

### Test Evidence (Artefacts)
Observable outputs captured before, during, and after a test to substantiate the recorded outcome — such as command output, exit codes, logs, state snapshots, screenshots, memory readings, or operator notes.

### Progressive Evidence Retrieval
The practice of transferring and persisting test evidence on the host incrementally throughout execution, rather than waiting solely for the final retrieval stage, to reduce data loss on target crashes and limit `RAM:` consumption.

### Evidence Availability States
The distinct states in which an item of expected test evidence may be at a given time. Only evidence durably persisted on the host is treated as preserved:

- **Durably persisted on the host:** The host has confirmed a durable write of the evidence. Evidence received by the host but not yet durably committed is not in this state.
- **Collected but not yet transferred:** The evidence exists on the target (for example, in `RAM:`) and remains retrievable, but has not yet been durably persisted on the host.
- **Inaccessible:** The evidence may still exist on the target but cannot currently be retrieved (for example, because the target is unresponsive or communications have been lost). A crash or lockup does not, by itself, necessarily erase `RAM:`; inaccessible evidence may become retrievable if communications recover without a reboot, although its integrity cannot be assumed.
- **Lost on reboot:** The evidence was held only on the target and was cleared when the target was restarted.

Target safety takes precedence over evidence preservation. Any evidence loss — including evidence discarded at operator direction because retaining it compromised target safety — must be recorded explicitly, with its cause.

### Cleanup Verification
Confirmation during lifecycle stage 8 that test-generated `RAM:` artefacts, spawned processes, open windows, locks, or transient state changes have been removed and that the target has returned to an acceptable clean baseline. Cleanup is attempted only where its safety can be established; otherwise it is withheld rather than attempted blindly, and the target is marked tainted.

### Target Taint (Dirty State)
A condition in which a target system can no longer be assumed to be in a known clean state — for example, after failed or withheld cleanup, an unhandled crash, a hung task, suspected memory leak, unsuccessful evidence transfer with target-side evidence retained, a host failure mid-run, or lost connectivity at any lifecycle stage (including prerequisite checks) — requiring operator assessment and recovery verification before subsequent tests run.

### Recovery Verification
The procedure, distinct from normal test admission, by which a tainted target is assessed and returned to service. It follows operator assessment and any recovery action, is limited to verification checks and operator-authorised remediation, requires explicit operator confirmation, and records its own evidence and outcome on the host. Successful recovery verification clears target taint; the next test then undergoes its own stage 1 and stage 2 checks.

### Outcome Classification
The structured categorisation of a test run's result that explicitly separates **operating system / subject-under-test failures** from **testing infrastructure, environment, and communications failures**. Each result preserves three independent dimensions: the **functional assertion verdict**, the **execution / infrastructure outcome**, and the **cleanup / target disposition**.

### Physical Operator Intervention
Manual action taken by an operator directly at the physical target hardware (such as inspecting the display, dismissing a system requester, resetting, or rebooting the machine) to recover from an unrecoverable or tainted state. Physical operator intervention does not necessarily involve a reboot.

### Post-Reboot Recovery States
The distinct progression of states required after a target reboot before testing may resume. Although a reboot clears `RAM:` (removing the temporary test workspace and test-generated data), clearing `RAM:` does **not**, by itself, demonstrate that the operating system has returned to a verified operational baseline:

- **Target restarted:** The physical target hardware or operating system restart has completed.
- **Volatile test workspace cleared:** Volatile `RAM:` has been cleared by the restart, removing test-generated files and temporary workspaces.
- **Target reachable:** The host can re-establish communications with the target/agent.
- **Target operational:** Required operating system services and the intended testing environment (for example, *CLI without Workbench running* or *Workbench*) are running normally.
- **Target baseline verified:** Recovery verification baseline indicators (such as active environment confirmation, available memory against OS reserves, and clean `RAM:` state) have been checked and confirmed.
- **Target eligible for subsequent testing:** Recovery verification has succeeded, the operator has confirmed recovery, and target taint has been cleared; the next test may proceed to its own stage 1 admission checks.

Where recovery does not involve a restart, the *target restarted* and *volatile test workspace cleared* states do not apply; because `RAM:` has not been cleared, recovery verification must explicitly establish the state of the test workspace and any residual test-generated state before the baseline can be verified.

---

## Orchestration and Queue Terms

### Sequential Test Execution (Sequential Orchestration)
The agreed initial default execution model per target system ([`ADR-0007`](adr/0007-sequential-test-execution-default.md)), under which each admitted test completes its applicable lifecycle before another test is admitted against the same target. Sequential orchestration governs ordering between separate tests; it does **not** prohibit multitasking or concurrent activity within an individual test, and remains compatible with future parallel execution across independent target systems.

### Queue Continuation
The rule governing when a per-target test queue may proceed to subsequent queued tests ([`ADR-0007`](adr/0007-sequential-test-execution-default.md)). An ordinary assertion failure does not, by itself, prevent continuation where cleanup is verified (where applicable), the operational baseline is satisfactory, infrastructure is functioning, and subsequent test-specific admission checks pass. Test-specific prerequisite or resource blocks may similarly permit consideration of subsequent tests where no unresolved target or infrastructure condition prevents safe continuation.

### Queue Suspension, Resumption, and Termination
Pausing an affected target's test queue upon unsafe, unverified, or interrupted conditions — specifically failed, withheld, or unverifiable cleanup; unexpected or unverified target state; communications loss; confirmed or suspected target crash or lockup; infrastructure failure preventing safe continuation; or operator interruption — while preserving completed results, progressively persisted evidence, and pending queue entries ([`ADR-0007`](adr/0007-sequential-test-execution-default.md)). Retrying the interrupted test (as a separately recorded execution that does not overwrite previous results) or resuming with the next pending test requires applicable recovery verification, infrastructure restoration, and explicit operator authorisation. Distinct from resuming execution, the operator may terminate the remaining queue without recovering the target; termination preserves existing results and evidence, does not clear target taint, and must not report unexecuted tests as failed tests.

---

## Capability Discovery Terms

### Capability Discovery
The structured, staged investigation that establishes what target, adapter, and interface operations are possible and under what environments, preconditions, resource bounds, and failure modes ([`CAPABILITY-DISCOVERY.md`](CAPABILITY-DISCOVERY.md), [`ADR-0009`](adr/0009-capability-classification-and-staged-discovery.md)). Capability discovery is distinct from **formal testing** (which verifies expected subject-under-test behaviour against defined specifications) and may precede availability of every capability required by the full nine-stage formal test lifecycle, while remaining subject to operator authorisation, persistent-write restrictions, resource protection, progressive evidence preservation, safe cleanup, and recovery requirements. Capability discovery failures must not automatically be classified as ApolloOS defects.

### Capability Classifications (Documented, Exposed, Observed)
Three independent classifications applied to capabilities during discovery ([`ADR-0009`](adr/0009-capability-classification-and-staged-discovery.md)):

- **Documented:** Capabilities described by relevant documentation, source code, or published interfaces.
- **Exposed:** Capabilities actually advertised through the configured MCP interface, including tool names, schemas, and parameters.
- **Observed:** Capabilities demonstrated through controlled interaction with the physical target.

Neither documentation nor interface exposure establishes operational verification. Discovery records conceptually distinguish **missing**, **unavailable**, **untested**, **unsuccessful**, and **partially demonstrated** capabilities without prematurely selecting concrete status codes.

### Four-Stage Discovery Progression
The agreed staged sequence for Phase 2 capability discovery ([`CAPABILITY-DISCOVERY.md`](CAPABILITY-DISCOVERY.md), [`ADR-0009`](adr/0009-capability-classification-and-staged-discovery.md)), with review and assessment concluding each stage before progression:

1. **Stage 1 — Passive inspection:** Inspecting documentation, source code, interface definitions, and host configuration without interacting with the physical target (interface metadata retrieval is permitted only where established not to invoke target-side operations).
2. **Stage 2 — Read-only target interrogation:** Establishing target identity, connectivity, environment, and observable baseline characteristics using appropriately assessed operations, requiring explicit operator authorisation and without assuming advertised read-only operations are free of persistent side effects.
3. **Stage 3 — Controlled volatile operations:** Verifying appropriately bounded command execution, temporary files, transfers, evidence retrieval, and cleanup confined to `RAM:`, subject to resource protection, cleanup verification, and explicit operator authorisation.
4. **Stage 4 — Graphical and application interaction:** Verifying applicable screen observation, Workbench interaction, graphical input, and appropriately classified application behaviour, requiring application-specific persistent-write assessment and explicit operator authorisation.

### Conceptual Capability Inventory
The format-agnostic conceptual record used to capture capability discovery findings across thirteen defined information fields — including stable identifier, documentation/source references, exposed interface/schema, target environment, preconditions, safety classification, observed behaviour, resource implications, error/timeout behaviour, evidence references, limitations/unresolved matters, and relevant target, AmiGent, adapter, and host configuration information ([`CAPABILITY-DISCOVERY.md`](CAPABILITY-DISCOVERY.md), [`ADR-0009`](adr/0009-capability-classification-and-staged-discovery.md)). It must not be populated with speculative capabilities.
