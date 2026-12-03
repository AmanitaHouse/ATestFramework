# Limitations, Stage 2 Candidates, and Outstanding Questions

> **Strict Stage 1 boundary:** No candidate operation listed below has been executed, and no Stage 2 interrogation has commenced. Everything below is a **proposal or open question pending operator ratification**; none is an accepted decision. Progression into runtime MCP verification or Stage 2 read-only target interrogation requires **explicit operator authorisation** and resolution of the prerequisite questions in Section 4 and the assessment items in Section 5.
>
> **Reading guide:** "Track A" and "Track B" are source-level groupings (what AmiGent's source registers under, or outside, `AMIGENT_READ_ONLY=1`). They are not safety classes. Every candidate is classified independently as **host-only** or **requires physical target communication** (Section 3), and every candidate requires its own safety assessment (Section 3.4). Source-based statements describe the inspected AmiGent revision (`fbbecc78`). The sibling WSL2 runtime was separately inspected as installed wheel **`amigent==1.4.0`** ([`README.md`](README.md), Section 5.2). The installed `amigentd` on the physical target remains unverified.

---

## 1. Identified Limitations and Capability Gaps

Inspection of AmiGent `1.5.0` (`fbbecc78e4ae7135fa6b0e29eaff56dd77646642`) against ATestFramework's architectural and safety requirements ([`ARCHITECTURE.md`](../ARCHITECTURE.md), [`CAPABILITY-DISCOVERY.md`](../CAPABILITY-DISCOVERY.md), `ADR-0001`–`ADR-0009`) surfaces seven critical gaps. Each is recorded as a **discovery finding**; see Section 1.1 for how potential AmiGent capability gaps are treated.

1. **Missing AmiGent MCP configuration in `ATestFramework`, and sibling runtime ≠ inspected source:**
   - `ATestFramework` has no AmiGent MCP server configured; the sibling workspace MCP entry targets an external virtual-environment binary.
   - That binary is installed wheel **`amigent==1.4.0`** (`mcp==1.30.0`), not the inspected `fbbecc78` / `1.5.0` source. Under isolated metadata retrieval, **Exposed** for the six restricted tools is verified; other tools remain unverified ([`README.md`](README.md), Section 5.2).

2. **`AMIGENT_READ_ONLY=1` is too narrow for ATestFramework Stage 2–4, while unrestricted mode lacks safety guardrails:**
   - `AMIGENT_READ_ONLY=1` restricts MCP to 6 tools (`amiga_list`, `amiga_screen_text`, `amiga_tasks`, `amiga_loaded`, `amiga_notes`, `amiga_installs`). It excludes **all** memory/guru/lock inspection (`amiga_memory`, `amiga_where`, `amiga_locks`, `amiga_gurus`, `amiga_debug_log`), screen enumeration and captures (`amiga_screens`, `amiga_ui_tree`, `amiga_menus`, `amiga_screenshot`), read-only file reading (`amiga_read_text`, `amiga_get`), machine reachability (`amiga_machines`), and audio capture (`amiga_listen`), as well as all Stage 3–4 operations (`RAM:` writes/execution/input).
   - Unrestricted mode exposes all 97 tools simultaneously — including persistent disk writes, `amiga_delete`, `amiga_power`, `amiga_restart`, `amiga_emu68_update`, and unguarded `amiga_exec`. ATestFramework's Safety and Capability Gatekeeper cannot rely solely on AmiGent's binary `AMIGENT_READ_ONLY` switch for safe Stage 2–4 operation. **The restricted interface may not expose all capabilities required for ATestFramework's safety checks, and unrestricted operation is not an acceptable automatic workaround.** Using unrestricted mode merely to reach a missing read-only primitive is not endorsed; any use requires explicit operator authorisation and the individual assessment in Section 3.4.

3. **No standalone `SYSINFO`, `VOLUMES`, `STAT`, or `CHECKSUM` MCP tools:**
   - `AmigaChannel` provides pure read-only `sysinfo()`, `volumes()`, `stat()`, and `checksum()` operations, yet `amigent-server` only exposes `SYSINFO` + `VOLUMES` inside `amiga_status()` — which also executes AmigaDOS `EXEC` commands (`T:` scratch files), probes ports (unless `AMIGENT_REQUIRE_TLS=1`), spawns a PyPI HTTPS update check, and writes `uptime.json`/`link.json`.
   - Consequently, **`amiga_status` is unsafe as an unexamined Stage 2 read-only probe** under `ADR-0003`.

4. **Missing explicit environment-discrimination capability (*CLI without Workbench running* vs *Workbench*):**
   - Neither `amigentd` nor `amigent-server` offers an explicit `is_workbench_running` check. Environment state must be inferred carefully from `TASKS` / `LOADED` / `SCREENS` / `UITREE` (noting that `amiga_screens` and `amiga_ui_tree` are unavailable under `AMIGENT_READ_ONLY=1`, leaving only `amiga_tasks` and `amiga_screen_text` in strict read-only mode).

5. **`T:` assign dependency for `EXEC`:**
   - Every `amiga_exec` (including internal calls in `amiga_status`, `amiga_graphics`, `amiga_ppc`) creates and deletes `T:amigentd-exec-<n>` on the target (`amigentd.c:4862`). Under `ADR-0003`, `EXEC` cannot be classified as `RAM:`-confined until `T:` is verified to map to `RAM:` (e.g., `RAM:T`) on the target ApolloOS system. **The actual destination of `T:` must be established before any `EXEC`-dependent operation is permitted.** Even once `T:` resolves to `RAM:`, scratch files remain subject to resource protection, ownership and cleanup requirements ([`safety-and-mcp-assessment.md`](safety-and-mcp-assessment.md), Section 3.2.1). The restricted interface offers no tool that can establish the `T:` destination (no `READ`, `SYSINFO` or `VOLUMES`), and `EXEC`-based probing cannot be used to ask the question.

6. **`amigentd` baseline perturbation and V4-SA deployment ambiguity:**
   - Running `amigentd` globally sets `pr_WindowPtr = -1` (suppressing DOS volume requesters) and patches 11 `graphics.library` / `layers.library` / `exec.library` vectors (`hooks_start`) unless launched with `NOTEXT` and `NODEBUG`.
   - `docs/APOLLO_V4_HARDWARE_ACCEPTANCE_1_5_0.md` records V4-SA disk installation on 23 November 2026 as protocol-5/TLS **A** (`b00fef0e...`), whereas `amiga_loaded`, `amiga_tasks`, `amiga_memory`, `amiga_where`, `amiga_locks`, `amiga_cpu`, `amiga_task`, and protocol-6 `AUDIO` (`48`) require protocol **6** (`1.4.0+` / `1.5.0` **C** `0f1405a1...`) or protocol-5 advertised extensions. Live daemon protocol and flags on the physical V4-SA remain **unverified** in Stage 1. The daemon's hooks, startup flags and revision are relevant **baseline characteristics** of the target and must be recorded before operations that depend on them are assessed ([`safety-and-mcp-assessment.md`](safety-and-mcp-assessment.md), Section 3.6).

7. **Automatic follow-up behaviour after communications loss (not previously listed as a gap):**
   - AmiGent's source reconnects and repeats some operations after a dropped link, falls back from `amigentd` to plaintext `amigactld` unless suppressed, and calls `amiga_status()` (target `EXEC`, port probes) after a connection drop in `amiga_run`.
   - A framework-side halt after an MCP call **returns** is insufficient if those actions have already occurred inside AmiGent. `AMIGENT_READ_ONLY` and `AMIGENT_REQUIRE_TLS` do not disable automatic reconnection.
   - These require assessment against ATestFramework's taint and communications-loss rules ([`ARCHITECTURE.md`](../ARCHITECTURE.md), Sections 4.3, 6.3 and 6.4; [`ADR-0005`](../adr/0005-physical-recovery-and-deferred-automation.md)) before any operation that could trigger them is used. Operations whose internal communications-loss behaviour cannot be reconciled with those requirements **must remain blocked** ([`safety-and-mcp-assessment.md`](safety-and-mcp-assessment.md), Section 3.5).

### 1.1 Treatment of Potential AmiGent Capability Gaps

The gaps above (notably the absence of standalone read-only `SYSINFO`, `VOLUMES`, `STAT`, `CHECKSUM`, `READ`, `PEEK` and screen-enumeration tools in the restricted interface, the absence of an explicit environment-discrimination query, and the follow-up behaviours in item 7) are retained as **discovery findings**. They are translated into technology-neutral requirements and a concise external capability request draft in [`amigent-capability-requirements.md`](amigent-capability-requirements.md). They are **not** authorised modifications to AmiGent, no change to AmiGent or any other repository has been made or is proposed here, and no implementation technology (wrapper, adapter or otherwise) has been selected.

---

## 2. Pre-Stage-2 Host-Only Verification (`Exposed` Classification) — Status

> **Prerequisite tier:** This is **P1/P2** work in [`README.md`](README.md) Section 6. It is not Stage 2 (P3) and must not circularly depend on target interrogation.

**2026-12-03 results (completed under temporary isolation):**

1. **P1:** Sibling MCP configuration content inspected; later, under operator-authorised temporary `networkingMode=none`, the installed package was identified as wheel **`amigent==1.4.0`** with **`mcp==1.30.0`**, not `fbbecc78` / `1.5.0` ([`README.md`](README.md), Section 5.2).
2. **Isolation:** Established temporarily via `networkingMode=none` (loopback only; external network unreachable). Original WSL configuration restored byte-for-byte afterwards.
3. **P2:** Isolated stdio metadata session completed with `AMIGENT_READ_ONLY=1`, `AMIGENT_REQUIRE_TLS=1`, `AMIGENT_NO_UPDATE_CHECK=1` (inert on `1.4.0`). **Exposed (verified) tools:** `amiga_installs`, `amiga_list`, `amiga_loaded`, `amiga_notes`, `amiga_screen_text`, `amiga_tasks`. No `tools/call`. Resources/templates/prompts empty.
4. **Communications-loss:** Installed `1.4.0` still reconnects/repeats/follows up; **no disable switch**. Compatibility problem remains open.
5. **Sufficiency:** Verified restricted surface remains insufficient for ATestFramework's initial safety-check primitives; unrestricted mode is not an automatic workaround; further AmiGent capability or an alternative adapter remains a discovery finding only.

**Not done / not claimed:** Stage 2 target interrogation; operational verification of network or target behaviour; generalisation of exposure beyond the isolated sibling configuration.

---

## 3. Candidate Operations for Stage 2 Read-Only Interrogation (Not Executed)

All operations below require **explicit operator authorisation** prior to execution. They are grouped into Track A (strict `AMIGENT_READ_ONLY=1` server) and Track B (unrestricted server, conditional on operator-approved scope and explicit safety-gate exclusions). The tracks are **source-level groupings, not safety classes**: membership of Track A means only that AmiGent's source registers the tool under its read-only flag. It does not mean the operation has been independently shown to be non-persistent, and every candidate remains subject to the individual assessment in Section 3.4.

### 3.0 Contact Classification Key

Each candidate is classified by where it acts, as established from source (not Observed):

| Class | Meaning |
| --- | --- |
| **H — Host-only** | Reads or writes host-local state only. No target, daemon, LAN or internet traffic. |
| **T — Requires physical target communication** | Sends network traffic to the physical target (`amigentd`, and potentially `amigactld` if the fallback is not suppressed). Any indirect effect on the target (benchmark load, screen-client takeover, hook dependence, reconnect behaviour) is listed in the notes. |

No candidate is classified as host-network-only. Host-side persistence (for example `link.json`, `uptime.json`, `journal/*.jsonl`) is noted separately as a host-side effect and does not make a target-communicating candidate host-only.

### 3.1 Track A — Candidates Available Under `AMIGENT_READ_ONLY=1` (Source-Level)

| Order | Contact | Candidate Operation | Underlying Wire / Host Action | Objective & Preconditions | Residual Risks / Notes |
| --- | --- | --- | --- | --- | --- |
| **A1** | **H** | `amiga_notes()` and `amiga_installs()` | Reads `<config>/notes/*.json` and `<config>/installs/*.json` | Establish existing host-recorded context before opening a target socket. No target contact. | None on target. May reveal operator-machine history; review before sharing outside the host. |
| **A2** | **T** | `amiga_list(path="RAM:", recursive=False)` | `AmigaChannel.connect()` (TLS + `AUTH` + `CHANNEL` + initial `SYSINFO` on proto `5+` if link policy unknown) + `DIR RAM:` | Verify live connectivity, authentication/TLS, and `RAM:` workspace contents (including whether a `RAM:T` directory exists, which is circumstantial and does not establish the `T:` assignment). | Initial `SYSINFO` runs `measure_pack()` synchronously once per daemon boot and writes host `link.json` (an **indirect target effect** and a host write). The first target connection is also the first exposure to the communications-loss behaviours in [`safety-and-mcp-assessment.md`](safety-and-mcp-assessment.md), Section 3.5. |
| **A3** | **T** | `amiga_list(path="SYS:", recursive=False)` and `amiga_list(path="S:", recursive=False)` | `DIR SYS:`, `DIR S:` | Inspect top-level directory layout without modifying files. | Exposes directory names to host and model context (`GUIDE.md:903`); operator should confirm that disclosure is acceptable. |
| **A4** | **T** | `amiga_tasks()` | `TASKS` (skips `_ppc_task_section` because `READ_ONLY=1`) | Establish active processes/tasks, `amigentd` presence, and heuristic indicators for *CLI without Workbench running* vs *Workbench*. | Requires protocol `>=6` (or protocol 5 with `tasklist=1`); may fail cleanly with `AmigaError` if the target runs the unextended protocol-5 daemon **A**. Heuristic only, not a definitive environment test. |
| **A5** | **T** | `amiga_loaded(kind="all")` | `LOADED` | Verify loaded libraries, devices, resources (`exec`, `graphics`, `cybergraphics`, `amissl`, `rexxsyslib`, `arne.audio`), running program hunks, and residents. | Same protocol prerequisite as A4 (`>=6`, or protocol 5 with `modules=1`); traverses Exec lists under `Forbid` on the target. |
| **A6** | **T** | `amiga_screen_text()` | `TEXT` | Confirm front-screen hooked text capture works and observe whether Workbench/Shell text is visible (`I` header reveals recording status and `NOTEXT`). | Requires protocol `>=5` and `amigentd` started without `NOTEXT`; depends on the daemon's global `SetFunction` hooks being installed. Returns on-screen text, which may be sensitive. |

### 3.2 Track B — Additional Read-Only Candidates Requiring Unrestricted Server (Operator-Authorised Only)

> **Prerequisite caveat:** Running `amigent-server` without `AMIGENT_READ_ONLY=1` registers all 97 tools, removes AmiGent's MCP-door allowlist, and enables host `journal/*.jsonl` writes and `NOTE` packets to `amigent-monitor`. **Unrestricted operation is not an acceptable automatic workaround** for the narrow restricted interface. Track B candidates must **not** be invoked unless the operator explicitly authorises unrestricted server mode with `AMIGENT_REQUIRE_TLS=1`, only individually assessed calls are permitted, and the remaining unrestricted-mode tools beyond the six read-only ones are separately accounted for (for example by a call-level control that the operator ratifies). Where the runtime implements `AMIGENT_NO_UPDATE_CHECK` (present in inspected `1.5.0` source; **absent/inert on installed `1.4.0`**), set it as well; do not treat it as a prerequisite on `1.4.0`. Which control mechanism, if any, is acceptable is an open question (Section 4, question 4) and is **not** selected here. Also see communications-loss requirements in [`amigent-capability-requirements.md`](amigent-capability-requirements.md) before any target-communicating call.

| Order | Contact | Candidate Operation | Underlying Wire / Host Action | Objective & Preconditions | Residual Risks / Exclusions |
| --- | --- | --- | --- | --- | --- |
| **B1** | **T** | `amiga_machines()` | `tls.greet` (`6802` pinned TLS hello when `AMIGENT_REQUIRE_TLS=1`) | Confirm registered machine ID, address, conflict status, and TLS reachability. | Sends greeting traffic to **every** saved machine address, not only the physical ApolloOS target, and so is not host-only. Unavailable under `READ_ONLY=1`. With `REQUIRE_TLS=1` it should not send credentials or plaintext, which is a source-level claim only. |
| **B2** | **T** | `amiga_read_text(path="S:User-Startup")` and `amiga_read_text(path="S:Startup-Sequence")` (only if operator authorises reading startup configuration) | `READ` | Gather *evidence toward* the **`T:` assign target** (`RAM:T` vs disk), `amigentd` startup flags (`TLSONLY`, `NOTEXT`, `NODEBUG`, `ALLOWPOKE`), and desktop startup (`LoadWB` vs alternatives) without running `EXEC`. | Reading scripts is **inference, not verification** of the live assignment: the live `T:` assignment may be set elsewhere (for example in boot code or in a called script) and could differ from what the scripts suggest. No tool in either mode reports the live assignment table without `EXEC` (excluded). System-file content read only; no target write claimed. Requires explicit operator approval for reading `S:`. |
| **B3** | **T** | `amiga_screens()` | `Amigentd` screen socket + `SCREENS` | Distinguish *CLI without Workbench running* from *Workbench* screen presence, resolution, depth, and RTG/chipset flags (`0x8000`). | **Displaces any active `amigent-viewer` screen session** (`PROTOCOL.md:57-62`): an indirect target-side effect on the single screen-client slot. |
| **B4** | **T** | `amiga_ui_tree(pictures=False)` and `amiga_menus()` | Screen socket + `UITREE` + `MENUS` | Inspect front-screen windows, active window, gadgets, and `held` state without pixel capture. | **Active graphical operations**, not ordinary telemetry: `UITREE` runs a front-screen `ScreenToFront` probe on a helper process (`PROTOCOL.md:390-392`) and takes over the screen client. Not automatically a Stage 2 candidate; requires the Section 3.4 assessment, including communications-loss behaviour on the screen reconnect path. |
| **B5** | **T** | `amiga_memory` / `amiga_where` (bounded Exec-RAM read, e.g. `ExecBase` / library base) | `LOADED` + `PEEK` | Verify protocol-6 memory inspection on ApolloOS (if protocol `>=6` is active). | **Arbitrary memory inspection** (`PEEK`), distinct from active graphical ops and from ordinary non-persistent telemetry. Read `<$400` vectors only if explicitly needed (Enforcer/MuForce); defer Apollo MMIO refusal tests unless specifically authorised, because a read in guarded ranges can alter hardware state. Not automatically Stage 2. |
| **B6** | **T** | `amiga_locks()`, `amiga_gurus()`, `amiga_debug_log()`, `amiga_screen_modes(action="list")`, `amiga_listen()` (only if `audio=1`) | `LOCKS`, `SYSINFO`+`READ`, `DEBUGLOG`, `READ DEVS:Picasso96Settings`, `AUDIO` | Assess remaining non-persistent subsystem telemetry where supported by live daemon protocol. | Ordinary non-persistent telemetry candidates relative to B4/B5, still not auto-qualified as Stage 2. `amiga_gurus` may read `S:GuruHistory` if present; `amiga_screen_modes` is strictly `action="list"` only; `amiga_debug_log` / `amiga_listen` depend on hooks / `audio=1`. |

### 3.3 Explicit Stage 2 Exclusions (Do NOT Run in Stage 2)

- **Excluded unconditionally in Stage 2:**
  - `amiga_status` (triggers `EXEC`, `T:` scratch files, `others.scan()` port checks, PyPI HTTPS check).
  - `amiga_rexx_ports`, `amiga_arexx` (write `RAM:amigent.rexx` + run `EXEC`).
  - `amiga_graphics`, `amiga_ppc` (run `EXEC` / click gadgets on `dismiss`).
  - `amiga_audio_levels` (writes binary to `T:amigent-levels` + runs `EXEC`).
  - `amiga_inventory` (writes `RAM:amigent-*` + scans `SYS:` via `EXEC`).
  - `amiga_cpu` (raises task priority to 30 and silences `amigent-monitor`).
  - `amiga_exec`, `amiga_job`, `amiga_start`, `amiga_run`, `amiga_write_text`, `amiga_put`, `amiga_mkdir`, `amiga_move`, `amiga_delete` (Stage 3 `RAM:`-confined volatile execution/writes, after `T:` is verified and subject to the `RAM:` resource, ownership and cleanup requirements).
  - All input/UI actions (`amiga_click*`, `amiga_type`, `amiga_key`, `amiga_drag*`, `amiga_menu_select`, `amiga_software_failure('dismiss')`) (Stage 4).
  - All persistent-write, hardware-hazard, reboot, power, emulator, and PiStorm/Emu68 tools (`CAP-DISC-16`).
  - `amiga_find` with an empty address (LAN `/24` sweep) and `amiga_link` (may trigger `SYSINFO`), `amiga_viewer` and `amiga_update` (target screen slot, host and target package changes).

### 3.4 Individual Safety Assessment Is Required for Every Candidate

No candidate may be authorised on the strength of `AMIGENT_READ_ONLY=1` or a Track A/B grouping alone. Before an operation is proposed for operator authorisation, the following must be recorded for that operation individually (these are assessment requirements, not a selected procedure):

1. **Contact class** (H or T), host-side effects, and any indirect target effects (Section 3.0).
2. **Persistence:** whether any target write can occur, including through `T:` (requires the `T:` destination to be established first) and whether any `RAM:` artefact is created, who owns it, and how it is cleaned up and verified.
3. **Resource impact:** memory consumed on the target, daemon channel and screen-slot use, CPU load (for example the first-`SYSINFO` benchmark), and fit with memory reserve rules.
4. **Baseline dependence:** which `amigentd` revision, protocol, hooks and startup flags the operation depends on, and whether those have been identified.
5. **Communications-loss behaviour:** any automatic reconnect, repeat, fallback or follow-up the operation can trigger **before the MCP call returns**, assessed against ATestFramework's taint rules ([`safety-and-mcp-assessment.md`](safety-and-mcp-assessment.md), Section 3.5). If that behaviour cannot be reconciled, the operation remains blocked; a framework-side halt after return is not sufficient mitigation. Do not assume `AMIGENT_READ_ONLY` or `AMIGENT_REQUIRE_TLS` disables reconnection.
6. **Exposure basis:** whether the operation is actually exposed by the verified runtime interface (**Exposed**), as distinct from source-defined. Absence of P2 verification leaves Exposed `unverified`.
7. **Information disclosure:** what target content (directory names, file contents, screen text) reaches host and model context, and whether the operator accepts it.
8. **Evidence handling:** how results are persisted on the host, consistent with [`ADR-0004`](../adr/0004-progressive-evidence-and-host-persistence.md).
9. **Operation class:** active graphical, arbitrary memory inspection, or ordinary non-persistent telemetry — recorded explicitly so graphical/memory ops are not smuggled in as "read-only telemetry" or auto-labelled Stage 2.

---

## 4. Outstanding Questions Requiring Operator or AmiGent Developer Input

> All six questions remain **open**. They are **not** a single linear gate: see [`README.md`](README.md) Section 6 for separation of P1–P4 prerequisites. Operator answers will be recorded as **operator-confirmed information** (not independently verified) unless and until separately measured; for questions 2 and 3 in particular, an operator statement must not be recorded as an Observed finding. Italic notes beneath a question are review clarifications and do not alter the question.

1. **Intended MCP Server Runtime & Version (P1/P2):** Which AmiGent installation should ATestFramework verify during Phase 2: the external WSL2 environment currently referenced by the sibling AmiGent workspace's local MCP configuration, or a dedicated `amigent-server` entry pointing directly to the `amigent` `1.5.0` (`fbbecc78`) virtual environment?
   *Note:* answering this does not require Stage 2 target contact.
2. **Physical V4-SA Live `amigentd` Revision (P3):** Is the physical ApolloOS target currently running the protocol-5/TLS daemon **A** (`b00fef0e...`, as recorded on 23 November 2026 in `APOLLO_V4_HARDWARE_ACCEPTANCE_1_5_0.md`), or has `1.5.0` `amigentd.apollo` **C** (`0f1405a1...`) been installed since then? (Protocol 5 vs 6 determines whether `LOADED`, `TASKS`, `PEEK`, and `LOCKS` exist.)
   *Note:* the daemon's revision, hooks and startup flags are baseline characteristics ([`safety-and-mcp-assessment.md`](safety-and-mcp-assessment.md), Section 3.6). This is not a prerequisite for P1/P2.
3. **Target Configuration & `T:` Assign (P4 gate for EXEC; evidence may begin in P3):** On the physical ApolloOS target, is `T:` assigned to `RAM:T` (non-persistent) or to a disk volume, and is `amigentd` started with `TLSONLY`, `NOTEXT`, `NODEBUG`, or `ALLOWPOKE`?
   *Note:* the `T:` destination must be established before any `EXEC`-dependent operation is permitted and must not be established by using EXEC; a `RAM:` destination would not by itself remove resource-protection, ownership and cleanup requirements (Section 1, item 5).
4. **Stage 2 Mode Decision (`AMIGENT_READ_ONLY=1` vs Audited Track B / Thin Safe MCP Wrapper) (P3):** Given that `AMIGENT_READ_ONLY=1` excludes `amiga_machines`, `amiga_screens`, `amiga_ui_tree`, `amiga_read_text`, `amiga_memory`, and `amiga_gurus`, while `amiga_status` runs `EXEC`, does the operator wish to:
   - start Stage 2 strictly inside `AMIGENT_READ_ONLY=1` (Track A only),
   - additionally authorise selected Track B unrestricted-mode read-only calls (`AMIGENT_REQUIRE_TLS=1`, and `AMIGENT_NO_UPDATE_CHECK=1` only on runtimes that implement it), or
   - evaluate requesting upstream AmiGent enhancements / an alternative adapter for testing-compatible communications-loss behaviour and pure read-only baseline inspection (`SYSINFO`, `VOLUMES`, and related) as set out in [`amigent-capability-requirements.md`](amigent-capability-requirements.md)?
   *Note:* selecting the unrestricted option is not an automatic workaround; the third option, if pursued, would take the form of a potential external capability request or a separately governed design evaluation, not an authorised change to AmiGent, and no technology is selected here (Section 1.1).
5. **Transition Between *CLI without Workbench running* and *Workbench* (P4 / environment-specific):** How will the operator boot or transition the physical ApolloOS target cleanly between *CLI without Workbench running* and *Workbench* (without altering persistent startup files) when environment-specific verification begins?
6. **External WSL2 Runtime Patch Divergence (P1):** Does the external virtual environment contain unmerged patches beyond `fbbecc78`?
   *Answered for the current sibling install:* it is release wheel **`1.4.0`**, not a patched `fbbecc78` tree; no disable-reconnect gates and no expanded `READ_ONLY_TOOLS` were found. Choosing whether Phase 2 continues against `1.4.0` or a dedicated `1.5.0`/`fbbecc78` environment remains an operator decision (question 1).
7. **Isolation arrangement for P2:** Temporary `networkingMode=none` was used and restored for metadata retrieval. Any future MCP session under mirrored networking needs a fresh isolation decision.

---

## 5. Items Requiring Assessment Before Stage 2 (Arising from Review)

These items are not a substitute for Section 4 and do not collapse P1–P4 into one gate. They record matters that review identified as requiring assessment or an operator decision before any Stage 2 (P3) operation is authorised.

1. **Interface sufficiency:** whether the restricted interface, once its actual exposure is verified (P2), provides the capabilities ATestFramework's safety checks require; if not, how that gap is to be handled (Section 1.1). Unrestricted operation is not an acceptable automatic workaround.
2. **`T:` destination:** established independently (without EXEC), and by what evidence, before any EXEC-dependent (P4) operation is permitted.
3. **`RAM:` governance:** resource protection, ownership and cleanup requirements for any scratch file AmiGent creates, even if it resolves to `RAM:`.
4. **Communications-loss behaviour:** assessment of AmiGent's reconnect, repeat, transport-fallback and post-drop follow-up behaviours against ATestFramework's taint rules, including the insufficiency of a framework-side halt after MCP return, and the fact that `AMIGENT_READ_ONLY` / `AMIGENT_REQUIRE_TLS` do not disable reconnection. Irreconcilable operations remain blocked.
5. **Baseline characteristics:** identification of the installed `amigentd` revision, protocol, hooks and startup flags as part of the target baseline (P3), without making that a prerequisite for P1/P2.
6. **Per-operation assessment:** completion of the Section 3.4 assessment for each operation proposed, rather than reliance on the `AMIGENT_READ_ONLY` flag or vague "safe with caution" labels.
7. **Host-only versus target-communicating scoping:** an authorisation, if given, should state for each operation whether it is host-only (H) or requires physical target communication (T), consistent with the safety gates in [`AGENTS.md`](../../AGENTS.md), Section 3.
8. **Isolation for further MCP sessions:** P2 metadata isolation via temporary `networkingMode=none` was completed and restored (Section 2). Any future MCP session under mirrored networking needs a fresh isolation decision (Section 4, question 7).
9. **Capability requirements / integration review:** operator review of [`amigent-capability-requirements.md`](amigent-capability-requirements.md) and [`amigent-capability-integration.md`](amigent-capability-integration.md) before treating Stage 1 limitations as accepted or before authorising Stage 2 MCP target operations. Areas A/B host-development delivery does **not** by itself Expose those capabilities on the Stage 1 sibling install; Area C remains parked and EXEC blocked.
10. **Operator-assisted baseline (optional before MCP):** [`stage-2-operator-assisted-procedure.md`](stage-2-operator-assisted-procedure.md) may be executed without `tools/call`; it does not replace Exposed/Observed verification.
11. **Host-only framework spike (optional, independent of AmiGent Area C):** [`host-only-implementation-increment.md`](host-only-implementation-increment.md) proposes a simulated-adapter increment; ratification is separate from Stage 2 MCP authorisation.
