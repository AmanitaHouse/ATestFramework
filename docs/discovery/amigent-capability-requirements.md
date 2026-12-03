# AmiGent Testing-Compatible Capability Requirements (Stage 1 Close-out)

> **Status:** Requirements retained as ATestFramework needs. **Delivery tracking** for AmiGent Areas A–C (committed implementation vs simulated verification vs Exposed runtime vs physical observation) lives in [`amigent-capability-integration.md`](amigent-capability-integration.md) and must not be read as an upgrade of the Stage 1 sibling install or physical daemon.
>
> **Basis:** Stage 1 Documented inspection of AmiGent source `fbbecc78` (`1.5.0`) and Exposed verification of sibling installed wheel **`amigent==1.4.0`** / `mcp==1.30.0` under isolated metadata retrieval ([`README.md`](README.md), Section 5.2). No `tools/call`, no physical target contact, and no Observed classifications were established in Stage 1.
>
> **Epistemic note:** Requirements below are ATestFramework needs derived from accepted ADRs and discovery evidence. Candidate resolutions were proposals at close-out; AmiGent later committed host-development work for Areas A and B on its own `main` (see integration record). Area C remains incomplete/parked. Host-only simulated-transport verification can exercise host-side behaviour; physical target verification remains required for any claim about target effects.

---

## 0. Stage 1 completion and established limitations

Stage 1 (Passive Inspection), including host-only installed-runtime verification (P1/P2), is **complete for documentation purposes** with the following established limitations carried forward:

| Limitation | Consequence |
| --- | --- |
| Restricted six-tool surface lacks standalone identity / volume / assignment / file-read / memory primitives | Initial safety-check interrogation cannot be completed through the verified restricted MCP interface alone |
| Installed `1.4.0` (and inspected `1.5.0` source) reconnect, repeat, fall back and follow up after communications loss with **no disable switch** | Target-communicating MCP operations remain incompatible with ATestFramework taint rules until a testing-compatible mode exists or each operation is shown not to trigger those behaviours |
| Physical `amigentd` revision, protocol, hooks and flags unknown | Protocol-dependent capabilities and baseline effects are unverified |
| `T:` destination unknown | No `EXEC`-dependent operation may be admitted |
| Unrestricted mode is not an automatic workaround | Full tool registration remains blocked as a default path to missing primitives |

Stage 2 has **not** begun. Progression requires explicit operator authorisation after review of this requirements set and of the open questions in [`stage-2-candidates-and-questions.md`](stage-2-candidates-and-questions.md).

---

## 1. Area A — Deterministic communications-failure handling

### A-REQ-1 — No automatic follow-up after communications loss (testing-compatible mode)

| Field | Content |
| --- | --- |
| **Requirement** | In a distinct testing-compatible operating mode, after communications loss or an uncertain transport failure, AmiGent must not automatically reconnect, repeat an in-flight command, change transport (for example `amigactld` fallback), or issue follow-up target operations before returning control to the caller. |
| **Evidence** | [`safety-and-mcp-assessment.md`](safety-and-mcp-assessment.md) §3.5; installed `1.4.0` retains `_with_ctl`, `_retry`, `amiga_run`→`amiga_status`, fallback logic; no disable switch ([`README.md`](README.md) §5.2). |
| **Existing limitation** | `AMIGENT_READ_ONLY` / `AMIGENT_REQUIRE_TLS` suppress some fallbacks but do **not** disable reconnect-and-repeat on the primary path. |
| **Candidate resolution** | Add an explicit opt-in testing mode (name/technology unspecified) that disables reconnect, repeat, transport fallback and post-drop follow-up for the duration of the mode. |
| **Acceptance criteria** | With the mode enabled: a forced mid-call drop returns a failure/uncertainty indication **without** a second connect, without repeating the command, without plaintext fallback, and without calling status/exec/probe helpers. Mode off preserves current interactive behaviour. |
| **Host / target dependency** | Primarily host-side AmiGent client/server behaviour; daemon may still need to tolerate half-closed sessions cleanly. |
| **Host-only verification** | Feasible with a simulated transport that drops after first write/read. |
| **Physical target verification** | Ultimately required to confirm no second TLS/plain connect or follow-up opcodes reach the live daemon. |

### A-REQ-2 — Explicit uncertain-completion reporting

| Field | Content |
| --- | --- |
| **Requirement** | When a command may have completed, partially completed, or not run at all because of communications loss, the interface must report completion as **uncertain** rather than success or a silently retried outcome. |
| **Evidence** | Reconnect-and-repeat can hide whether the first attempt ran ([`safety-and-mcp-assessment.md`](safety-and-mcp-assessment.md) §3.5.1); ATestFramework taint rules require unknown state after loss ([`ADR-0005`](../adr/0005-physical-recovery-and-deferred-automation.md)). |
| **Existing limitation** | Current helpers prefer reconnect/repeat; no first-class uncertain-completion signal for testing consumers. |
| **Candidate resolution** | Structured error/result distinguishing transport failure, refused reconnect (testing mode), and uncertain target-side completion. |
| **Acceptance criteria** | Dropped-link cases never report ordinary success for a possibly executed command; callers can distinguish “not attempted”, “uncertain”, and “definitively failed before send”. |
| **Host / target dependency** | Host-side reporting; may use daemon ACKs where already available. |
| **Host-only verification** | Feasible with simulated drops before/after send. |
| **Physical target verification** | Required for end-to-end ACK/timeout realism. |

### A-REQ-3 — Preserve diagnostic evidence on failure

| Field | Content |
| --- | --- |
| **Requirement** | On communications loss in testing-compatible mode, already-captured host-side diagnostics and partial results must be preserved and returned; AmiGent must not discard them in favour of an automatic recovery path. |
| **Evidence** | Progressive evidence rules ([`ADR-0004`](../adr/0004-progressive-evidence-and-host-persistence.md)); Stage 1 host journal/`link.json` behaviour ([`safety-and-mcp-assessment.md`](safety-and-mcp-assessment.md) §3.4). |
| **Existing limitation** | Follow-up paths may overwrite or obscure the original failure context (for example post-drop `amiga_status`). |
| **Candidate resolution** | Return the original failure context first; any optional diagnostic enrichment must be caller-requested, not automatic target contact. |
| **Acceptance criteria** | After a drop, callers receive the original error context plus any already-buffered payload; no automatic target probe is performed to “enrich” the result. |
| **Host / target dependency** | Host-side. |
| **Host-only verification** | Feasible. |
| **Physical target verification** | Optional for this requirement. |

### A-REQ-4 — Preserve normal interactive behaviour outside the mode

| Field | Content |
| --- | --- |
| **Requirement** | Default AmiGent interactive/operator behaviour (reconnect, helpful follow-up) may remain unchanged when the testing-compatible mode is **not** enabled. |
| **Evidence** | Discovery treats current behaviour as intentional for interactive use; conflict is with testing taint rules, not with AmiGent’s general product goals ([`stage-2-candidates-and-questions.md`](stage-2-candidates-and-questions.md) §1 item 7). |
| **Existing limitation** | Single behavioural profile today. |
| **Candidate resolution** | Opt-in mode; default remains current. |
| **Acceptance criteria** | With mode off, existing reconnect/follow-up behaviour is unchanged relative to the release under test; with mode on, A-REQ-1–3 hold. |
| **Host / target dependency** | Host-side mode gate. |
| **Host-only verification** | Regression tests comparing mode on/off. |
| **Physical target verification** | Spot-check only. |

---

## 2. Area B — Restricted baseline inspection

Technology-neutral **information needs** (not a mandate for new MCP tools). Satisfaction may be via existing opcodes under a restricted allowlist, a narrowed composite operation, an operator-assisted observation, or another interface AmiGent chooses to expose.

### B-REQ-1 — Target identity and OS version

| Field | Content |
| --- | --- |
| **Need** | Stable identifiers sufficient to confirm the intended physical target and OS version/build string without `EXEC`. |
| **Evidence** | Gatekeeper identity checks ([`ARCHITECTURE.md`](../ARCHITECTURE.md) §1.1); `SYSINFO` is Documented as non-`EXEC` but only bundled inside `amiga_status` which runs `EXEC` ([`stage-2-candidates-and-questions.md`](stage-2-candidates-and-questions.md) §1 item 3). |
| **Existing limitation** | No restricted standalone identity primitive; verified Exposed tools do not provide OS version. |
| **Existing primitive?** | Wire `SYSINFO` exists on `AmigaChannel` (Documented). Not Exposed under restricted mode. |
| **AmiGent enhancement?** | Likely: expose `SYSINFO` (or equivalent) without accompanying `EXEC`/port probes/update checks, under the restricted/testing surface. |
| **Operator-assisted?** | Yes: operator can read version from the target console / Workbench About and record it as operator-confirmed (not Observed via MCP). |
| **Acceptance criteria** | Testing-compatible path returns identity/version fields without creating `T:` scratch files or running AmigaDOS via `EXEC`. |
| **Host-only verification** | Schema/contract tests only. |
| **Physical target verification** | Required for Observed classification. |

### B-REQ-2 — Available memory and resource headroom

| Field | Content |
| --- | --- |
| **Need** | Free/available memory figures adequate for pre-admission reserve checks ([`ADR-0003`](../adr/0003-ram-confinement-and-non-persistent-scope.md)). |
| **Evidence** | `SYSINFO` Documented to carry memory-related fields; first connect may run `measure_pack()` once per boot ([`safety-and-mcp-assessment.md`](safety-and-mcp-assessment.md) §3.1–3.2). |
| **Existing limitation** | Same packaging problem as B-REQ-1; metric semantics on ApolloOS unverified. |
| **Existing primitive?** | Partial via `SYSINFO` (Documented). |
| **AmiGent enhancement?** | Expose memory fields without `EXEC`; document which pools/metrics are returned on ApolloOS. |
| **Operator-assisted?** | Yes: operator `Avail` / equivalent, recorded as operator-confirmed. |
| **Acceptance criteria** | Restricted path returns memory headroom without `EXEC`; side effects of obtaining it (if any) are documented and assessable. |
| **Host-only verification** | Simulated `SYSINFO` payload. |
| **Physical target verification** | Required. |

### B-REQ-3 — Volume and assignment inspection

| Field | Content |
| --- | --- |
| **Need** | List volumes and resolve critical assignments — especially live `T:` — without `EXEC`. |
| **Evidence** | `VOLUMES` Documented; live assignment table not available without `EXEC` or inference from startup scripts ([`safety-and-mcp-assessment.md`](safety-and-mcp-assessment.md) §3.2; stage-2 §1 items 3 and 5). |
| **Existing limitation** | Restricted mode has neither `VOLUMES` nor assignment query; `amiga_list("RAM:")` is circumstantial only. |
| **Existing primitive?** | `VOLUMES` yes (Documented); live `Assign` table **no** dedicated non-`EXEC` MCP tool found. |
| **AmiGent enhancement?** | Expose `VOLUMES`; preferably a non-`EXEC` assignment query or explicit `T:` resolution helper. |
| **Operator-assisted?** | **Strong fit:** operator runs `Assign` / inspects startup and confirms `T:` (required before any `EXEC`-dependent work regardless). |
| **Acceptance criteria** | Testing path can obtain volume list without `EXEC`; `T:` destination is established by a method that does not itself use `EXEC`. |
| **Host-only verification** | Partial (mock volumes). |
| **Physical target verification** | Required for `T:`. |

### B-REQ-4 — Installed daemon identity and protocol capabilities

| Field | Content |
| --- | --- |
| **Need** | Daemon binary/revision identity, protocol version, and capability/flags relevant to baseline (`TLSONLY`, `NOTEXT`, `NODEBUG`, `ALLOWPOKE`, hooks state) ([`safety-and-mcp-assessment.md`](safety-and-mcp-assessment.md) §3.6). |
| **Evidence** | Protocol 5 vs 6 gates `LOADED`/`TASKS`/`PEEK`; hooks alter baseline. |
| **Existing limitation** | No restricted tool returns daemon SHA/flags; `amiga_loaded`/`amiga_tasks` need protocol support and do not replace flag inventory. |
| **Existing primitive?** | Partial: handshake/`SYSINFO` `self=` (Documented for newer daemons); Exposed `amiga_loaded`/`amiga_tasks` under restricted mode (names only verified). |
| **AmiGent enhancement?** | Explicit daemon/protocol/capability report without `EXEC`. |
| **Operator-assisted?** | **Strong fit:** operator reports installed binary, startup args, and `Version` of `amigentd`. |
| **Acceptance criteria** | Testing path or accepted operator procedure records protocol and flags before depending on protocol-6 opcodes. |
| **Host-only verification** | Handshake mocks. |
| **Physical target verification** | Required. |

### B-REQ-5 — Environment identification (*CLI without Workbench* vs *Workbench*)

| Field | Content |
| --- | --- |
| **Need** | Discriminate the two initial environments without assuming Directory Opus ([`ADR-0002`](../adr/0002-target-platform-progression-and-environments.md)). |
| **Evidence** | No explicit `is_workbench_running`; inference from `TASKS`/`LOADED`/`SCREENS`/`UITREE`; restricted mode only has `amiga_tasks` / `amiga_screen_text` ([`stage-2-candidates-and-questions.md`](stage-2-candidates-and-questions.md) §1 item 4). |
| **Existing limitation** | Heuristic only; `amiga_screens`/`amiga_ui_tree` unrestricted and have screen-slot / graphical side effects. |
| **Existing primitive?** | Partial/heuristic via Exposed `amiga_tasks` / `amiga_screen_text`. |
| **AmiGent enhancement?** | Optional explicit environment discriminator that avoids screen-client takeover. |
| **Operator-assisted?** | **Strong fit:** operator visual confirmation on the physical display. |
| **Acceptance criteria** | A documented method (automated and/or operator-assisted) classifies the environment; automated path must declare uncertainty rather than guess when indicators conflict. |
| **Host-only verification** | Limited. |
| **Physical target verification** | Required for Observed. |

### B summary — satisfaction matrix

| Need | Existing restricted Exposed (`1.4.0`) | Existing Documented primitive (not restricted-exposed) | AmiGent enhancement likely | Operator-assisted viable |
| --- | --- | --- | --- | --- |
| Identity / OS version | No | `SYSINFO` (via unsafe composite today) | Yes | Yes |
| Memory headroom | No | `SYSINFO` fields | Yes | Yes |
| Volumes | No | `VOLUMES` | Yes | Partial |
| Live `T:` / assignments | No | No clean non-`EXEC` tool found | Preferable | **Yes (preferred interim)** |
| Daemon / protocol / flags | Partial (`loaded`/`tasks` if protocol allows) | Handshake / `self=` | Yes | **Yes (preferred interim)** |
| Environment | Heuristic only | `SCREENS`/`UITREE` (side effects) | Optional | **Yes (preferred interim)** |

---

## 3. Area C — Controlled temporary storage

Applies before Stage 3 volatile operations and to any AmiGent-created scratch, even when under `RAM:` ([`safety-and-mcp-assessment.md`](safety-and-mcp-assessment.md) §3.2.1).

### C-REQ-1 — Confine temporary/staging files to authorised `RAM:` locations

| Field | Content |
| --- | --- |
| **Requirement** | Testing-compatible operations that create temporary or staging files must use only caller-authorised `RAM:` locations (or locations independently verified to resolve to `RAM:`). |
| **Evidence** | [`ADR-0003`](../adr/0003-ram-confinement-and-non-persistent-scope.md); `T:amigentd-exec-*`, `T:amigent-levels`, `RAM:amigent.*` patterns. |
| **Existing limitation** | `EXEC` always uses `T:`; `T:` may be disk; some artefacts never deleted. |
| **Candidate resolution** | Configurable scratch root under `RAM:`; refuse `EXEC`/staging when scratch root is unverified or outside policy. |
| **Acceptance criteria** | In testing mode, no scratch write occurs outside the authorised `RAM:` tree; attempts to use unverified `T:` fail closed. |
| **Host / target dependency** | Host policy + daemon `EXEC` scratch behaviour may both need changes. |
| **Host-only verification** | Policy enforcement unit tests. |
| **Physical target verification** | Required. |

### C-REQ-2 — Identifiable artefact ownership

| Field | Content |
| --- | --- |
| **Requirement** | Every testing-created artefact name must be attributable to a known operation/session so ATestFramework can avoid deleting foreign files. |
| **Evidence** | Ownership rules in §3.2.1; mixed `amigent-*` prefixes today. |
| **Existing limitation** | Shared namespaces; some files undocumented as retained. |
| **Candidate resolution** | Deterministic prefix including session/operation id; publish ownership rules. |
| **Acceptance criteria** | Names match a documented pattern; inventory of retained files is published per release. |
| **Host-only verification** | Naming contract tests. |
| **Physical target verification** | Spot-check. |

### C-REQ-3 — Bounded resource consumption

| Field | Content |
| --- | --- |
| **Requirement** | Temporary storage and in-flight `EXEC` output must honour caller-visible size/time bounds compatible with OS memory reserve checks. |
| **Evidence** | Unbounded `EXEC` output held in `T:` until completion ([`safety-and-mcp-assessment.md`](safety-and-mcp-assessment.md) §3.2.1); [`ADR-0003`](../adr/0003-ram-confinement-and-non-persistent-scope.md). |
| **Existing limitation** | Limited caller control over daemon-side scratch growth. |
| **Candidate resolution** | Enforce max output/scratch size and timeouts in testing mode; surface breaches as structured failures. |
| **Acceptance criteria** | Exceeding bound fails closed without exhausting the configured OS reserve in test scenarios. |
| **Host / target dependency** | Likely both host client and daemon. |
| **Host-only verification** | Partial with mocks. |
| **Physical target verification** | Required. |

### C-REQ-4 — Cleanup verification and interrupted operations

| Field | Content |
| --- | --- |
| **Requirement** | Normal completion removes owned scratch files or reports leftovers; interrupted/timed-out operations report uncertain cleanup and must not spawn automatic recovery commands that contact a tainted target. |
| **Evidence** | Timeout leaving processes/`T:` files (§3.2.1); never-deleted `RAM:amigent.rexx` / `T:amigent-levels`; taint rules ([`ADR-0005`](../adr/0005-physical-recovery-and-deferred-automation.md)). |
| **Existing limitation** | Cleanup incomplete by design for some artefacts; post-drop follow-up conflicts with taint halt. |
| **Candidate resolution** | Explicit cleanup status; testing mode disables automatic post-failure target probes; document which files intentionally persist. |
| **Acceptance criteria** | After success: owned scratch absent or listed as retained-by-design. After interrupt: cleanup status `uncertain` or `failed`, with no automatic reconnect/exec follow-up when testing mode is on. |
| **Host / target dependency** | Both. |
| **Host-only verification** | Interrupt injection on host client. |
| **Physical target verification** | Required for leftover detection. |

---

## 4. Recommended resolution order

1. **Area A (communications-failure mode)** — without it, almost any target-communicating MCP call remains hard to reconcile with taint rules. *(AmiGent host-development: delivered on AmiGent `main` PR #30 / `df51a31`; still unexposed on Stage 1 sibling `1.4.0` — [`amigent-capability-integration.md`](amigent-capability-integration.md).)*
2. **Area B non-`EXEC` baseline primitives** — especially identity/memory/volumes — so automated Stage 2 safety checks can proceed without unrestricted mode. *(AmiGent host-development: delivered on AmiGent `main` PR #31 / `f3990b6`; same Exposed caveat.)*
3. **Operator-assisted interim for `T:`, daemon flags, and environment** — unblocks planning and some Stage 2 recording without waiting for every enhancement. *(Procedure: [`stage-2-operator-assisted-procedure.md`](stage-2-operator-assisted-procedure.md).)*
4. **Area C temporary-storage controls** — required before Stage 3 volatile/`EXEC` work, after `T:`/`RAM:` policy is settled. *(**Parked / incomplete** on AmiGent draft PR #32 / `594a6ef`; general EXEC admission remains blocked; must not block ATestFramework host-only work.)*

Alternative adapter designs remain possible under [`ADR-0001`](../adr/0001-amigent-independence-and-mcp-abstraction.md); none is selected here. Host-only preparation with a simulated adapter is proposed in [`host-only-implementation-increment.md`](host-only-implementation-increment.md).

---

## 5. External capability request (for AmiGent maintainers)

**Title:** Testing-compatible mode and restricted baseline inspection for external orchestrators

**Context:** ATestFramework consumes AmiGent as an external capability provider ([independence requirement](../adr/0001-amigent-independence-and-mcp-abstraction.md)). Stage 1 review against installed `1.4.0` and source `1.5.0` found that (a) automatic reconnect/repeat/fallback/follow-up after link loss cannot be disabled, and (b) the restricted read-only MCP surface omits non-`EXEC` baseline primitives (`SYSINFO`, `VOLUMES`, and related) that safety admission needs.

**Request (technology-neutral):**

1. Provide an **opt-in testing-compatible mode** that disables automatic reconnect, command repetition, transport fallback, and post-drop follow-up target operations; reports uncertain completion; preserves diagnostics; and leaves default interactive behaviour unchanged when disabled.
2. Provide a **restricted baseline inspection** path that can obtain target identity/OS version, memory headroom, and volume information **without** bundling `EXEC`, LAN probes, or update checks. Prefer reusing existing wire primitives over inventing parallel protocols.
3. Support **controlled temporary storage** for testing: authorised `RAM:` scratch locations, identifiable ownership, bounds, and cleanup/interrupt reporting — including clear behaviour when `T:` is not verified as `RAM:`.

**Out of scope for this request:** changing AmiGent’s default interactive UX; implementing ATestFramework; any requirement that every capability appear as a new MCP tool.

**Acceptance (summary):** Mode-on drop tests show no second connect/repeat/fallback/follow-up; restricted baseline queries create no `T:amigentd-exec-*`; scratch policy fail-closed outside authorised `RAM:`.

---

## 6. Stage 2 baseline observations obtainable by operator-assisted inspection

The following may be recorded as **operator-confirmed** (not MCP Observed) without using currently incompatible automatic-reconnect MCP target operations:

| Observation | Method |
| --- | --- |
| Physical display environment (*CLI without Workbench* vs *Workbench*) | Operator visual inspection |
| OS version / machine identity strings | Operator console `Version` / About |
| Live `T:` assignment | Operator `Assign` (and related) on the target console |
| `amigentd` binary present, path, and startup flags | Operator inspection of startup and process/command line |
| Protocol expectations / packaged daemon identity | Operator comparison with known release artefacts (still not a live protocol Observed result) |
| Whether `RAM:T` exists as a directory | Operator `List RAM:` (circumstantial only for `T:`) |
| Host-side AmiGent notes/install records | Operator reading host config files (or future host-only MCP with no target connect) |

These do **not** replace Area A requirements for automated MCP use, and do **not** authorise Stage 2 MCP `tools/call` operations.
