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
