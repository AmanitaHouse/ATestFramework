# Capability Discovery Methodology

This document defines the authoritative methodology governing Phase 2 capability discovery for **ATestFramework**, implementing [`ADR-0009`](adr/0009-capability-classification-and-staged-discovery.md).

> **Scope and status note:** This document establishes the **agreed methodology** for capability discovery. Phase 2 **Stage 1** (passive inspection and isolated installed-runtime metadata) is recorded under [`discovery/`](discovery/README.md). Stage 2+ physical target interrogation and MCP `tools/call` still require explicit operator authorisation and have **not** commenced here. This document does **not** assume undocumented AmiGent capabilities, and does **not** select concrete status codes, file formats, storage technologies, or implementation tooling.

For the formal decision rationale and trade-offs, see [`ADR-0009`](adr/0009-capability-classification-and-staged-discovery.md). For shared definitions, see [`TERMINOLOGY.md`](TERMINOLOGY.md).

---

## 1. Purpose and Relationship to Formal Testing

Capability discovery and formal testing serve distinct purposes:

- **Capability discovery** establishes what operations are possible across the host, adapter/interface, and physical target, and under what environments, preconditions, resource bounds, and failure modes.
- **Formal testing** verifies expected subject-under-test behaviour (ApolloOS, AmigaOS, or installed applications) against defined, model- and harness-independent test specifications.

### Governance and Safety Applicability

Capability discovery may precede the availability of every capability required to run the full nine-stage formal test lifecycle ([`ADR-0006`](adr/0006-common-test-lifecycle.md)) — for example, formal baseline memory checks or automated cleanup verification may themselves depend on capabilities not yet verified. Discovery is nevertheless strictly governed by ATestFramework's established safety and epistemic protections:

- **Operator authorisation:** Live target interaction requires explicit operator authorisation prior to each applicable stage (Stages 2–4).
- **Persistent-write restrictions:** All target-side writes remain confined to `RAM:`, persistent filesystem and boot configuration changes remain excluded, and unknown or unclassified persistent-write behaviour is treated as potentially persistent rather than safe ([`ADR-0003`](adr/0003-ram-confinement-and-non-persistent-scope.md)).
- **Resource protection:** Target memory awareness and OS memory reserve protection apply throughout discovery, including bounded volatile operations and baseline captures ([`ADR-0003`](adr/0003-ram-confinement-and-non-persistent-scope.md)).
- **Progressive evidence preservation:** Discovery observations, outputs, and diagnostics are persisted progressively on the host, with target safety taking precedence over evidence preservation ([`ADR-0004`](adr/0004-progressive-evidence-and-host-persistence.md)).
- **Safe cleanup and recovery:** Cleanup is attempted only where its safety can be established; unexpected target state, communications loss, or failed/withheld cleanup taints the target and requires physical operator assessment and recovery verification before further target interaction ([`ADR-0005`](adr/0005-physical-recovery-and-deferred-automation.md), [`ADR-0006`](adr/0006-common-test-lifecycle.md)).
- **Failure attribution:** Capability discovery failures (such as missing tools, schema mismatches, timeouts, unsupported operations, or communications errors) must **not** automatically be classified as ApolloOS defects ([`ADR-0008`](adr/0008-failure-classification-separation.md)).

---

## 2. Three Independent Capability Classifications

Every candidate or discovered capability is tracked across three **independent** classifications:

| Classification | Definition | What It Establishes |
| --- | --- | --- |
| **Documented** | Described by relevant documentation, source code, or published interfaces. | Stated intent or design surface only; does **not** confirm interface exposure or physical operation. |
| **Exposed** | Actually advertised through the configured MCP interface, including tool names, schemas, and parameters. | Active host-visible interface contract only; does **not** confirm operational correctness or safety on the physical target. |
| **Observed** | Demonstrated through controlled interaction with the physical target. | Independently verified operational behaviour under recorded environment and configuration conditions. |

### Independence and Conceptual Verification Distinctions

- The three classifications are orthogonal: a capability may be documented without being exposed, exposed without being documented, or documented and exposed yet unsuccessful or unavailable on the target.
- Neither documentation nor interface exposure establishes operational verification.
- Discovery records must conceptually distinguish capabilities that are:
  - **missing** (absent from documentation and/or interface);
  - **unavailable** (present conceptually or advertised, but not usable in the target environment or configuration);
  - **untested** (not yet exercised against the physical target);
  - **unsuccessful** (exercised, but failed to perform the intended operation); and
  - **partially demonstrated** (succeeded only under restricted conditions, parameters, or environments, or with material limitations).
- Concrete status codes for these conceptual distinctions are intentionally **not** selected here and remain unresolved for later Phase 2 specification design.

---

## 3. Environment-Specific Verification

Capabilities must be verified and recorded against their applicable target testing environment ([`ADR-0002`](adr/0002-target-platform-progression-and-environments.md), [`TERMINOLOGY.md`](TERMINOLOGY.md)):

1. **CLI without Workbench running** — normal startup initialisation has prepared required OS services without running Workbench. This remains explicitly distinct from *booting without `Startup-Sequence`*.
2. **Workbench** — the target graphical desktop environment. Directory Opus is **not** assumed to be the ApolloOS desktop.
3. **Installed applications** — user-facing software installed on the target system, including Preferences programs and system utilities.

Additional verification rules:

- **Cross-cutting OS services** (such as filesystem handlers, memory management, ARexx, networking, or shared libraries) remain distinct from execution environments; where a capability exercises a cross-cutting service, the execution environment in which it was observed must still be recorded.
- **No cross-environment transfer by assumption:** Successful verification of a capability in one environment (for example, *Workbench*) must **not** automatically establish verification in another (for example, *CLI without Workbench running*).
- **Configuration provenance:** Every capability observation must record relevant **target**, **AmiGent**, **adapter**, and **host** version and configuration information so observations remain reproducible and comparable across updates and across future AmigaOS parity audits (Phase 5).

---

## 4. Four-Stage Discovery Progression

Capability discovery progresses sequentially through four stages. Each stage concludes with explicit **review and assessment** before progression to the next stage. Unsupported, unavailable, or partially demonstrated capabilities are **valid discovery findings** and must be recorded honestly rather than bypassed or concealed.

```text
  [Stage 1: Passive Inspection]
         (No physical target interaction)
                     |
           [Review & Assessment]
                     |
                     v   <-- Explicit operator authorisation
  [Stage 2: Read-Only Target Interrogation]
         (Assessed read-only baseline & identity)
                     |
           [Review & Assessment]
                     |
                     v   <-- Explicit operator authorisation
  [Stage 3: Controlled Volatile Operations]
         (RAM:-confined commands, transfers, evidence, cleanup)
                     |
           [Review & Assessment]
                     |
                     v   <-- Explicit operator authorisation +
                             application persistent-write assessment
  [Stage 4: Graphical & Application Interaction]
         (Screen observation, Workbench, input, classified apps)
                     |
           [Review & Assessment]
```

### Stage 1 — Passive Inspection

- **Objective:** Catalogue documented capabilities, source-level behaviour, advertised interface schemas, and host-side configuration without interacting with the physical target.
- **Permitted activities:**
  - Inspecting available AmiGent documentation, source code, published interface definitions, and local/host configuration.
  - Retrieving interface metadata (such as advertised MCP tool names, schemas, and parameter definitions) **only** where it is established that obtaining that metadata does not invoke target-side operations.
- **Restrictions:** No network, transport, or command operations against the physical target or `amigentd` are permitted in this stage.
- **Stage exit review:** Review documented vs exposed findings, identify candidate read-only operations and their potential side-effect risks, confirm safety preconditions, and obtain explicit operator authorisation before entering Stage 2.

### Stage 2 — Read-Only Target Interrogation

- **Objective:** Establish target identity, connectivity, active environment, and observable baseline characteristics (such as OS/environment indicators and available memory reporting) using appropriately assessed operations.
- **Authorisation gate:** Requires **explicit operator authorisation** prior to commencement.
- **Safety rule:** An operation advertised or documented as read-only must **not** automatically be assumed free of persistent side effects. Each candidate operation must be assessed before execution, and unknown or unclassified side-effect behaviour must be treated conservatively ([`ADR-0003`](adr/0003-ram-confinement-and-non-persistent-scope.md)).
- **Stage exit review:** Review observed connectivity, identity, environment behaviour, latency/timeout characteristics, and any anomalies; verify the target remains clean and responsive; obtain explicit operator authorisation before entering Stage 3.

### Stage 3 — Controlled Volatile Operations

- **Objective:** Verify appropriately bounded operations involving command execution, temporary file creation and removal, host–target transfers, progressive evidence retrieval, and cleanup.
- **Authorisation gate:** Requires **explicit operator authorisation** prior to commencement.
- **Safety rules:**
  - All target-side writes remain strictly confined to dedicated paths under `RAM:` ([`ADR-0003`](adr/0003-ram-confinement-and-non-persistent-scope.md)).
  - Target memory awareness, OS memory reserve protection, and runtime resource precautions apply.
  - Progressive evidence retrieval and host-side persistence apply ([`ADR-0004`](adr/0004-progressive-evidence-and-host-persistence.md)).
  - Safe cleanup and cleanup verification apply; where cleanup safety cannot be established, cleanup is withheld, the target is marked tainted, and recovery verification is required ([`ADR-0005`](adr/0005-physical-recovery-and-deferred-automation.md), [`ADR-0006`](adr/0006-common-test-lifecycle.md)).
- **Stage exit review:** Review observed volatile execution, transfer reliability, resource impact, error/timeout semantics, and cleanup verification results; confirm clean target baseline; obtain explicit operator authorisation before entering Stage 4.

### Stage 4 — Graphical and Application Interaction

- **Objective:** Verify applicable screen observation, Workbench interaction, graphical pointer/keyboard or window input, and appropriately classified application behaviour (including Preferences programs and system utilities where safe).
- **Authorisation and classification gates:**
  - Requires **application-specific persistent-write assessment** prior to exercising any installed application, Preferences program, or system utility; unclassified applications and operations are treated as potentially persistent and excluded until classified ([`ADR-0003`](adr/0003-ram-confinement-and-non-persistent-scope.md), DP-08).
  - Requires **explicit operator authorisation** prior to commencement.
- **Safety rules:** `RAM:` confinement, OS memory reserve protection, progressive evidence persistence, safe cleanup, and recovery verification continue to apply throughout Stage 4.
- **Stage exit review:** Consolidate observed graphical and application capabilities, limitations, environment dependencies, and evidence references to inform the Phase 2 capability abstraction contract and test specification design.

---

## 5. Conceptual Capability Inventory

Discovery outputs are organised conceptually as a **capability inventory**. In accordance with Phase 1/2 technology-neutrality constraints, this section defines the **conceptual information fields only** — it does **not** select a file format, schema language, or storage technology, and it is **not** pre-populated with speculative AmiGent capabilities.

| # | Conceptual Field | Purpose |
| --- | --- | --- |
| 1 | **Stable capability identifier** | Unique, persistent identifier allowing specifications, ADRs, and evidence records to reference the capability consistently across revisions. |
| 2 | **Description** | Concise, plain-language statement of what the capability is intended to do. |
| 3 | **Documentation and source references** | Pointers to relevant documentation, source files, or published interface specifications (**Documented** classification basis). |
| 4 | **Exposed interface and schema** | Advertised MCP tool name(s), input/output schemas, parameters, and transport metadata (**Exposed** classification basis). |
| 5 | **Target environment** | Applicable target testing environment (*CLI without Workbench running*, *Workbench*, or *Installed applications*) and any distinction regarding cross-cutting OS services. |
| 6 | **Preconditions** | Required target state, OS services, permissions, active environment, or prerequisite capabilities needed for the capability to function. |
| 7 | **Safety classification** | Assessment of persistent-write risk, `RAM:` confinement applicability, read-only verification status, and any required constraints or exclusions. |
| 8 | **Observed behaviour** | Independently verified operational outcome from controlled interaction with the physical target (**Observed** classification basis), distinguishing missing, unavailable, untested, unsuccessful, and partially demonstrated states conceptually. |
| 9 | **Resource implications** | Observed or assessed impact on target memory, `RAM:` footprint, OS memory reserve, CPU/timing, or host–target bandwidth. |
| 10 | **Error and timeout behaviour** | Observed failure modes, error reporting fidelity, timeout semantics, and whether transport drops are distinguishable from target-side errors. |
| 11 | **Supporting evidence references** | References to progressively persisted host-side evidence (logs, outputs, captures, operator notes) substantiating the recorded observations. |
| 12 | **Limitations and unresolved matters** | Known constraints, partial-support boundaries, environment caveats, open questions, or external capability gaps. |
| 13 | **Relevant version and configuration information** | Target hardware/OS version, AmiGent version, adapter version, and host configuration active when the capability was inspected or observed. |

---

## 6. Unresolved Matters

The following methodological and Phase 2 design details remain intentionally open:

1. **Concrete verification status codes:** Selecting a formal status-code schema that faithfully represents missing, unavailable, untested, unsuccessful, and partially demonstrated capabilities.
2. **Concrete inventory representation:** Selecting a concrete file format, schema, or storage mechanism for the capability inventory (deferred until format/technology evaluation).
3. **Stage 1 metadata-retrieval safety verification:** Establishing on the configured host setup that retrieving advertised MCP tool schemas invokes no target-side operations before performing Stage 1 metadata retrieval.
4. **Environment transition procedure:** Determining how to transition cleanly between *CLI without Workbench running* and *Workbench* without modifying persistent boot configuration so environment-specific verification can be conducted safely.
5. **Adapter contract mapping:** Translating verified capability inventory records into the conceptual Target Capability Abstraction ([`ARCHITECTURE.md`](ARCHITECTURE.md), Section 1.2) and identifying external capability requests for AmiGent where gaps exist.

---

## Related Documents

- [`ADR-0009`](adr/0009-capability-classification-and-staged-discovery.md)
- [`ARCHITECTURE.md`](ARCHITECTURE.md) (Sections 1.2, 2, 4, 6)
- [`DESIGN-PRINCIPLES.md`](DESIGN-PRINCIPLES.md) (DP-01, DP-04, DP-06, DP-08, DP-14, DP-15)
- [`TERMINOLOGY.md`](TERMINOLOGY.md)
- [`ROADMAP.md`](ROADMAP.md) (Phase 2)
