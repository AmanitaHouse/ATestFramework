# Phase 2, Stage 1 — Passive Capability Discovery

> **Status and scope:** This directory records the **Stage 1 (Passive Inspection)** findings for **ATestFramework**. No physical ApolloOS target contact, no `amigentd`/`amigactld` connection, and no MCP `tools/call` occurred. Stage 1 documentation (including installed-runtime verification) is **complete** with established limitations recorded below and in [`amigent-capability-requirements.md`](amigent-capability-requirements.md). Stage 2 MCP target interrogation has **not** begun. AmiGent Areas A/B are recorded as **host-development deliveries** (not Exposed on the Stage 1 sibling install; not Observed); Area C is **parked** — see [`amigent-capability-integration.md`](amigent-capability-integration.md). Host-only implementation preparation is proposed in [`host-only-implementation-increment.md`](host-only-implementation-increment.md).
> - **Documented** classifications reflect static inspection of AmiGent source revision `fbbecc78` (`1.5.0`) and its documentation. They are not statements about installed software in general.
> - **Exposed** classifications: for the sibling WSL2 MCP runtime, under the exact isolated configuration in Section 5.2, the restricted six-tool surface was **verified** via metadata retrieval only. That exposure finding is **not** generalised to unrestricted mode, other installs, or the `1.5.0` source tree. Capabilities outside that verified six-tool surface remain **`unverified`** for runtime exposure. `ATestFramework` itself still has no AmiGent MCP server entry.
> - **Observed** classifications remain **`untested`** across all entries ([`CAPABILITY-DISCOVERY.md`](../CAPABILITY-DISCOVERY.md), [`ADR-0009`](../adr/0009-capability-classification-and-staged-discovery.md)).
> - **Technology neutrality:** Markdown is a provisional Stage 1 reporting medium only. Nothing here authorises AmiGent modification or selects ATestFramework implementation technology.
> - **Path convention:** Unlinked paths such as `src/amigent/server.py:343` refer to the AmiGent repository at the cited commit. Private host paths, distribution names, credentials and target addresses are omitted from version control.

---

## Key Findings and Epistemic Boundaries

### A. Five distinctions that every reader must preserve

| # | Distinction | Established in Stage 1 *(source inspection)* | Not established in Stage 1 |
| --- | --- | --- | --- |
| 1 | **Inspected source revision vs runtime and installed software** | AmiGent source at commit `fbbecc78e4ae7135fa6b0e29eaff56dd77646642` (`1.5.0`, `v1.5.0-132-gfbbecc7`) was read directly (Section 3.1). | The sibling WSL2 MCP runtime is a separate **installed wheel `amigent==1.4.0`** (Section 5.2), not that source tree. The installed `amigentd` on the physical target remains unverified. |
| 2 | **Source-defined MCP tool registration vs actual runtime interface exposure** | `fbbecc78` defines 97 `@mcp.tool()` functions and a six-tool read-only allowlist (**Documented**). Installed `1.4.0` defines **79** tool functions in its package and the same six-name read-only allowlist. | Under the isolated sibling configuration (Section 5.2), **Exposed** for those six tools was verified by `tools/list`. Other tools and other configurations remain unverified. |
| 3 | **AmiGent's read-only mode vs independently established non-persistent operation safety** | `AMIGENT_READ_ONLY=1` is a source-level *tool-surface and wire-opcode allowlist* with documented behavioural reductions. | That any operation is non-persistent on the actual target. The flag is an AmiGent design choice, not an ATestFramework safety verdict; it does not establish `T:` or `RAM:` destinations, resource impact, side effects of connecting, or daemon baseline effects. Each candidate operation requires its own assessment. |
| 4 | **Host-side vs target-side operations, including indirect effects** | Each operation's host-side writes, host network traffic, and target-directed traffic were identified from source. | Observed behaviour. Host-side operations can have indirect target consequences (for example a connection that triggers a daemon benchmark, a screen-client takeover, or an automatic follow-up command). See `stage-2-candidates-and-questions.md`, Section 3. |
| 5 | **Source-level MCP metadata safety findings vs verification of the actual configured runtime** | In `fbbecc78`, metadata retrieval opens no `amigentd`/`amigactld` sockets (**Documented**). | Under temporary `networkingMode=none` isolation, the installed `1.4.0` server completed metadata retrieval with no network route available (Section 5.2). That does **not** verify behaviour under mirrored networking or during `tools/call`. |

### B. Findings recorded prominently

1. **The restricted MCP interface may not expose all capabilities required by ATestFramework's safety checks.** `AMIGENT_READ_ONLY=1` offers six tools. It omits standalone `SYSINFO`, `VOLUMES`, `STAT`, `CHECKSUM`, `READ`, `PEEK`, and screen enumeration, which are the primitives most relevant to target identity, environment discrimination, and `T:` verification (`safety-and-mcp-assessment.md`, Section 2.1; `stage-2-candidates-and-questions.md`, Section 1).
2. **Unrestricted MCP operation is not an acceptable automatic workaround.** Unrestricted mode offers all 97 tools, including persistent writes, deletion, `EXEC`, reboot and power tools. Selecting it merely to reach a missing read-only primitive is not endorsed. Any use requires explicit operator authorisation and individual operation assessment.
3. **The actual destination of `T:` must be established before any `EXEC`-dependent operation is permitted.** `amigentd` `EXEC` creates scratch files in `T:`, and `T:` may or may not resolve to `RAM:`. This is unknown until independently determined (`safety-and-mcp-assessment.md`, Section 3.2).
4. **Even `RAM:`-resolved scratch files remain subject to resource protection, ownership and cleanup requirements.** A `RAM:` destination removes the persistent-write concern only; it does not remove memory-reserve checks, the question of which component owns and removes each file, or cleanup verification. Some AmiGent artefacts are documented as never deleted (`safety-and-mcp-assessment.md`, Section 3.2).
5. **Automatic follow-up operations after communications loss require assessment against ATestFramework's taint rules, and a framework-side halt after an MCP return is insufficient.** AmiGent's source may already have reconnected, repeated an operation, changed transport or executed follow-up work inside a tool call before the client sees the result. `AMIGENT_READ_ONLY` and `AMIGENT_REQUIRE_TLS` do not disable automatic reconnection. Operations whose internal communications-loss behaviour cannot be reconciled with ATestFramework's accepted safety requirements must remain blocked (`safety-and-mcp-assessment.md`, Section 3.5).
6. **`amigentd` hooks, startup flags and daemon revisions are baseline characteristics.** The daemon patches system vectors, alters the DOS requester window pointer, and behaves differently by revision and flags (`NOTEXT`, `NODEBUG`, `TLSONLY`, `ALLOWPOKE`). These are part of the target baseline and are currently unknown for the physical target (`amigent-architecture.md`, Section 4; `safety-and-mcp-assessment.md`, Section 3.6).
7. **Candidate Stage 2 operations require individual safety assessment** and must not rely solely on the `AMIGENT_READ_ONLY` flag (`stage-2-candidates-and-questions.md`, Section 3).
8. **Potential AmiGent capability gaps are retained as discovery findings or potential external capability requests.** They are not authorised modifications to AmiGent, and no change to AmiGent or any other repository is proposed or implied by this directory (`stage-2-candidates-and-questions.md`, Section 1.1).
9. **The installed sibling runtime is AmiGent `1.4.0`, not the inspected `1.5.0` / `fbbecc78` source.** It remains a wheel install with reconnect/repeat/follow-up behaviour and **no** switch to disable those behaviours. It does **not** already resolve the communications-loss compatibility problem (Section 5.2).
10. **Restricted exposure is verified only for the isolated sibling configuration.** The six exposed tools match the documented allowlist and remain insufficient for identity / `T:` / environment primitives without further AmiGent capability or an alternative adapter design.

### C. Stage 2 gate and integration posture

No Stage 2 **MCP target** activity has begun. Capability requirements remain in [`amigent-capability-requirements.md`](amigent-capability-requirements.md). Integration status of AmiGent Areas A–C (committed vs simulated vs Exposed vs physical) is in [`amigent-capability-integration.md`](amigent-capability-integration.md). Operator-assisted Stage 2 recording (no required `tools/call`) is proposed in [`stage-2-operator-assisted-procedure.md`](stage-2-operator-assisted-procedure.md). The prerequisite questions in `stage-2-candidates-and-questions.md` (Section 4) remain open where not superseded.

---

## 1. Document Index

| Document | Scope |
| --- | --- |
| [`README.md`](README.md) | Source inventory, provenance, host-only runtime/isolation status, P1–P4 prerequisite separation, and Stage 1 summary. |
| [`amigent-architecture.md`](amigent-architecture.md) | AmiGent architectural boundaries, host–target transports, `amigentd` internals, out-of-band paths, and ApolloOS/68080 divergences. |
| [`safety-and-mcp-assessment.md`](safety-and-mcp-assessment.md) | MCP metadata retrieval safety assessment, `AMIGENT_READ_ONLY` / `AMIGENT_REQUIRE_TLS` enforcement analysis, side-effect findings with precise omit/introduce conditions, communications-loss compatibility (including insufficiency of post-return halts), and doc-versus-source conflicts. |
| [`initial-capability-inventory.md`](initial-capability-inventory.md) | Complete 97-tool MCP index and provisional thirteen-field conceptual capability inventory ([`CAPABILITY-DISCOVERY.md`](../CAPABILITY-DISCOVERY.md), Section 5). |
| [`stage-2-candidates-and-questions.md`](stage-2-candidates-and-questions.md) | Identified limitations and capability gaps (retained as discovery findings), host-only versus target-communicating classification of candidate Stage 2 operations (none executed), individual safety-assessment requirements, separated prerequisite questions, and review-derived assessment items. |
| [`amigent-capability-requirements.md`](amigent-capability-requirements.md) | Stage 1 close-out: technology-neutral testing-compatible AmiGent capability requirements (communications-loss mode, restricted baseline inspection, controlled temporary storage), external capability request draft, and operator-assisted interim observations. |
| [`amigent-capability-integration.md`](amigent-capability-integration.md) | AmiGent Areas A/B host-development delivery record, Area C parked/incomplete, evidence-tier distinctions, and ATestFramework admission posture (no implied runtime/daemon upgrade). |
| [`stage-2-operator-assisted-procedure.md`](stage-2-operator-assisted-procedure.md) | Proposed operator-assisted Stage 2 baseline recording procedure (no required MCP target calls; EXEC remains blocked). |
| [`host-only-implementation-increment.md`](host-only-implementation-increment.md) | Host-only Increment 1 (accepted): simulated adapter, lifecycle, admission, disposition, evidence, independent results, sequential orchestration. |
| [`restricted-amigent-adapter.md`](restricted-amigent-adapter.md) | Host-only Increment 2: optional restricted AmiGent adapter, capability contracts, offline simulated MCP, allowlist and failure mapping (no physical discovery). |
| [`isolated-amigent-runtime-verification.md`](isolated-amigent-runtime-verification.md) | Isolated `f3990b6` candidate runtime: MCP metadata (Exposed for that candidate) + FakeAmiga baseline exchanges (Simulated verification); no physical contact. |
| [`restricted-stdio-integration.md`](restricted-stdio-integration.md) | Host-only Increment 3: restricted MCP protocol + stdio transport; Gate 1 fixtures; Gate 2 deterministic subprocess. |
| [`isolated-amigent-integration.md`](isolated-amigent-integration.md) | Host-only Increment 4: enforced loopback-only isolation; sealed actual AmiGent admission; framework→FakeAmiga e2e (Simulated verification). |
| [`deferred-host-hardening.md`](deferred-host-hardening.md) | Residual host-hardening items 1–5 retained before physical execution; live-admission residuals 6–8 resolved in Increment 3; Stage 2 baseline assessment. |
| [`physical-stage2-readiness.md`](physical-stage2-readiness.md) | Physical Stage 2 preparation: proposed runtime, host TLS assessment, binding, procedure, checklist, first-session proposal (no physical contact; admission not enabled). |
| [`stage2-ram-list-closeout.md`](stage2-ram-list-closeout.md) | Sanitised close-out of Observed non-recursive `amiga_list` on `RAM:` (associations, consumed auth, CLEAN; no directory names). |
| [`stage2-next-amiga-screen-text-assessment.md`](stage2-next-amiga-screen-text-assessment.md) | Accepted host-only assessment for defaults-only `amiga_screen_text`. |
| [`stage2-screen-text-physical-contract-proposal.md`](stage2-screen-text-physical-contract-proposal.md) | Redacted physical session contract proposal for defaults-only screen text (executed; see close-out). |
| [`stage2-screen-text-closeout.md`](stage2-screen-text-closeout.md) | Sanitised close-out of Observed defaults-only `amiga_screen_text` (associations, consumed auth, CLEAN; no screen bodies). |
| [`stage2-discovery-review.md`](stage2-discovery-review.md) | Bounded Stage 2 discovery review: established capabilities, timings, exit-criteria status (no verified operational baseline). |
| [`phase3-next-functional-test-increment.md`](phase3-next-functional-test-increment.md) | Phase 3 assessment for simulated structured `observe_directory_listing` (implemented). |
| [`phase3-simulated-observation-acceptance.md`](phase3-simulated-observation-acceptance.md) | Acceptance of PR #21 simulated observation increment (R81–R84). |
| [`phase3-isolated-observation-bridge-assessment.md`](phase3-isolated-observation-bridge-assessment.md) | Accepted assessment for LifecycleRunner observation via isolated AmiGent → FakeAmiga. |
| [`phase3-isolated-observation-acceptance.md`](phase3-isolated-observation-acceptance.md) | Acceptance of PR #23 isolated formal observation increment (R81–R88). |
| [`phase3-physical-formal-observation-assessment.md`](phase3-physical-formal-observation-assessment.md) | Accepted design for first physical formal `observe_directory_listing`. |
| [`phase3-physical-formal-observation-implementation.md`](phase3-physical-formal-observation-implementation.md) | Implementation note: lease/finaliser ownership, digest binding, R89–R91, rehearsals, limitations. |
| [`phase3-physical-formal-observation-acceptance.md`](phase3-physical-formal-observation-acceptance.md) | Acceptance of PR #25 physical formal observation host path (R89–R91). |
| [`phase3-physical-formal-observation-operational-proposal.md`](phase3-physical-formal-observation-operational-proposal.md) | Operational proposal for first physical smoke (executed; see close-out). |
| [`phase3-physical-formal-observation-closeout.md`](phase3-physical-formal-observation-closeout.md) | Sanitised close-out of first physical formal smoke (associations, CLEAN; no entry names). |
| [`phase3-first-apolloos-behavioural-test-assessment.md`](phase3-first-apolloos-behavioural-test-assessment.md) | Accepted next objective: first substantive ApolloOS behavioural test. |
| [`systemtags-async-handle-ownership.md`](systemtags-async-handle-ownership.md) | AmigaDOS `SystemTags`/`SYS_Asynch` handle ownership (do not Close in parent). |
| [`lifecycle-offline-foundation-acceptance.md`](lifecycle-offline-foundation-acceptance.md) | Acceptance of offline ADR-0013 lifecycle foundation (PR #33); genuine-target still disabled. |
| [`genuine-disposable-lifecycle-observation-objective.md`](genuine-disposable-lifecycle-observation-objective.md) | Approved objective; Echo = mechanism demo (no AE resume). |
| [`genuine-disposable-lifecycle-observation-acceptance.md`](genuine-disposable-lifecycle-observation-acceptance.md) | `ba06198e` accepted (Δ=0); objective **closed** (PR #35). |
| [`genuine-disposable-reclaim-investigation.md`](genuine-disposable-reclaim-investigation.md) | Differentials + delivery fix; admission hold; capability-aware Shell tasks. |
| [`apolloexplorer-disposable-lifecycle-adoption-objective.md`](apolloexplorer-disposable-lifecycle-adoption-objective.md) | AE disposable lifecycle adoption objective; **closed**. |
| [`apolloexplorer-disposable-lifecycle-adoption-acceptance.md`](apolloexplorer-disposable-lifecycle-adoption-acceptance.md) | Independent adoption accepted; genuine `ApolloExplorerSrv` reclaim defect detected (`289d6efd`, Δ 209,728); target **TAINTED** (PR #36 / AE PR #2). |
| [`developer-usability-distribution-readiness-acceptance.md`](developer-usability-distribution-readiness-acceptance.md) | Wheel/sdist verification; non-editable consumer installs on Windows + Linux; consumer docs; AE offline compatibility; next-preview requirements. |
| [`phase3-amiga-dos-echo-oracle.md`](phase3-amiga-dos-echo-oracle.md) | Locked `Echo ATEST_ORACLE_OK` oracle (exact stdout + rc=0; SystemTags context). |
| [`phase3-amiga-dos-echo-host-prep.md`](phase3-amiga-dos-echo-host-prep.md) | Formal Echo op + Shell-route admission; physical confined route executed. |
| [`phase3-amiga-dos-echo-physical-closeout.md`](phase3-amiga-dos-echo-physical-closeout.md) | First formal Echo behavioural PASS close-out. |
| [`phase3-amiga-dos-regression-small-closeout.md`](phase3-amiga-dos-regression-small-closeout.md) | Expanded AmigaDOS Shell-route regression suite PASS (25/25). |
| [`phase3-apolloos-native-coverage-closeout.md`](phase3-apolloos-native-coverage-closeout.md) | Native Exec/DOS/Intuition/Graphics/Workbench coverage 48/48 dual-run (Shell-route; OS events). |
| [`phase3-apolloos-native-sustained-campaign-closeout.md`](phase3-apolloos-native-sustained-campaign-closeout.md) | Sustained campaign 71/71 × 5 first-attempt PASS (timer/asyncio/ARexx/apps). |
| [`phase3-apolloos-native-warm-residual-closeout.md`](phase3-apolloos-native-warm-residual-closeout.md) | Warm residual investigation: functional 74/74×3; cleanup/memory then unresolved. |
| [`phase3-apolloos-native-cleanup-rootcause-closeout.md`](phase3-apolloos-native-cleanup-rootcause-closeout.md) | Staging-lock root cause (RexxMast/program-dir); AppMessage ownership; warm cleanup recovery verified. |
| [`phase3-apolloos-native-warm-runroot-campaign-closeout.md`](phase3-apolloos-native-warm-runroot-campaign-closeout.md) | Warm ×3 with RUN_ROOT ownership/cleanup; no execute-from-RUN_ROOT; normal cleanup 3/3. |
| [`phase3-apolloos-newshell-reclaim-defect.md`](phase3-apolloos-newshell-reclaim-defect.md) | Known failing: NewShell/NewCLI unreclaimed ≈53208 B (retained separately). |
| [`phase3-apolloos-scrollraster-defect.md`](phase3-apolloos-scrollraster-defect.md) | New candidate: `ScrollRaster` destroys offscreen ink (`gfx_scroll_raster`). |
| [`phase3-area-c-option-d-apolloos-standalone-lock-lifecycle-assessment.md`](phase3-area-c-option-d-apolloos-standalone-lock-lifecycle-assessment.md) | Host-only: load-drawer exclusive lock vs lifecycle verification gap (no reboot assumption). |
| [`phase3-area-c-option-d-apolloos-standalone-lock-recovery.md`](phase3-area-c-option-d-apolloos-standalone-lock-recovery.md) | Bounded lock recovery: identify Shell cwd → cd RAM: → EndShell verified → delete staging. |
| [`phase3-area-c-option-d-feasibility.md`](phase3-area-c-option-d-feasibility.md) | C-REQ-3 option D: AmigaOS 3.1 native feasibility **accepted**; daemon integration next; `resource_safe_ready` false. |
| [`phase3-area-c-option-d-apolloos-standalone-harness-proposal.md`](phase3-area-c-option-d-apolloos-standalone-harness-proposal.md) | ApolloOS R10 **standalone** native-harness proposal (next gate; no physical). |
| [`phase3-area-c-option-d-apolloos-standalone-operational-contract.md`](phase3-area-c-option-d-apolloos-standalone-operational-contract.md) | Unissued physical standalone operational contract (digests + recovery). |
| [`phase3-area-c-option-d-apolloos-standalone-physical-acceptance.md`](phase3-area-c-option-d-apolloos-standalone-physical-acceptance.md) | Physical standalone harness **ALL PASS** accepted and **closed** after CLEAN reboot recovery; original cleanup remains failed. |
| [`phase3-area-c-option-d-apolloos-standalone-cleanup-authorisation.md`](phase3-area-c-option-d-apolloos-standalone-cleanup-authorisation.md) | Narrow TLS recovery + owned `RAM:atest-apollo-*` cleanup authorisation (unissued until APPROVED). |
| [`phase3-area-c-option-d-apolloos-objective-standalone-execution.md`](phase3-area-c-option-d-apolloos-objective-standalone-execution.md) | Objective Shell-route execution contract (dock open; executed). |
| [`phase3-area-c-option-d-apolloos-shell-route-recovery-conditional-execution.md`](phase3-area-c-option-d-apolloos-shell-route-recovery-conditional-execution.md) | Recovery observation + conditional Shell-route (executed; STOP). |
| [`phase3-area-c-option-d-r94-protocol-verifier.md`](phase3-area-c-option-d-r94-protocol-verifier.md) | Disposable R94 protocol verifier procedure (collision vs bound-refusal). |
| [`phase3-area-c-option-d-native-run.md`](phase3-area-c-option-d-native-run.md) | Disposable WinUAE A4000Test native harness evidence (not ApolloOS R10). |
| [`phase3-area-c-option-d-apolloos-r10-plan.md`](phase3-area-c-option-d-apolloos-r10-plan.md) | ApolloOS R10 bounded-capture verification plan (no physical execution). |
| [`fixtures/phase3-physical-formal-observation/`](fixtures/phase3-physical-formal-observation/) | Sanitised formal observation rehearsals + physical close-out verification (no entry names). |
| [`fixtures/phase3-isolated-observation/`](fixtures/phase3-isolated-observation/) | Sanitised FakeAmiga lifecycle observation rehearsals (PASS + post-DIR loss; Simulated verification). |
| [`fixtures/developer-usability-distribution/`](fixtures/developer-usability-distribution/) | Installed-package verification reports (Windows, Linux) and ApolloExplorer offline compatibility report. |

---

## 2. Authoritative Reference Baseline (ATestFramework)

Passive inspection was recorded on `docs/phase-2-passive-discovery` (merged as PR #3 at `0fbfb54`). Installed-runtime verification in Section 5.2 was recorded on working branch `docs/phase-2-runtime-verification` from synchronised `main` at that commit. Authoritative constraints were drawn from:

- [`AGENTS.md`](../../AGENTS.md) and [`CONTRIBUTING.md`](../../CONTRIBUTING.md)
- [`docs/CAPABILITY-DISCOVERY.md`](../CAPABILITY-DISCOVERY.md) and [`docs/adr/0009-capability-classification-and-staged-discovery.md`](../adr/0009-capability-classification-and-staged-discovery.md)
- [`docs/ARCHITECTURE.md`](../ARCHITECTURE.md), [`docs/TERMINOLOGY.md`](../TERMINOLOGY.md), and [`docs/adr/0001`](../adr/0001-amigent-independence-and-mcp-abstraction.md) through [`docs/adr/0008`](../adr/0008-failure-classification-separation.md)

---

## 3. Source Inventory and Provenance

### 3.1 Local AmiGent Source Repository *(Independently Verified Observation)*

| Attribute | Verified Value |
| --- | --- |
| Repository identity | `AmanitaHouse/amigent` (fork) with `upstream` remote `akustikrausch/amigent` |
| Checked-out branch | `main` |
| Commit SHA | `fbbecc78e4ae7135fa6b0e29eaff56dd77646642` |
| `git describe` | `v1.5.0-132-gfbbecc7` |
| Working tree state at final verification | No tracked or untracked-but-unignored modifications (only ignored local files such as the virtual environment and local IDE configuration were present) |
| Declared package version (`src/amigent/__init__.py`) | `1.5.0` |
| Build metadata (`pyproject.toml`) | Dynamic version from `amigent.__version__`; requires Python `>=3.10`; dependencies `mcp>=1.2,<2`, `pillow>=10`, `capstone>=5`; optional `pyserial>=3.5` |

### 3.2 Published and Repository Documentation Inspected

All files below were read directly from the `amigent` checkout at commit `fbbecc78e4ae7135fa6b0e29eaff56dd77646642`:

| Document | Scope Inspected |
| --- | --- |
| `README.md` | Product overview, setup/update flows, architecture diagram, performance summary |
| `CHANGELOG.md` (lines 1–200) | Release history through `1.5.0` |
| `docs/GUIDE.md` | User/operator guide, 96-tool summary table, multi-machine support, security switches, Emu68/WinUAE/PiStorm, build notes |
| `docs/PROTOCOL.md` | Wire protocol (versions 1–6), ports (`6801`/`6802`), command opcodes `1`–`48`, hooks, TLS, ARexx port `AMIGENT`, `SETUP` mode |
| `docs/APOLLO_V4_HARDWARE_ACCEPTANCE_1_5_0.md` | Apollo V4-SA acceptance procedure, daemon SHA-256 identities (**A**, **B**, **C**), 2026-11-23 RAM-only Viewer Hear acceptance notes |
| `docs/APOLLO_V4_PACKAGED_APOLLO_STREAM_SAFE.md` | Stream-safe Apollo packaging background |
| `docs/APOLLO_V4_STAGE4_D3_TRACE_INTEGRATION.md` | Apollo D3 POKE hardening, Apollo `TRACE` set refusal, and 30 s POKE deadline integration |
| `docs/EMU68.md`, `docs/FAQ.md`, `docs/PERFORMANCE.md` | Emu68 scope, FAQ constraints, benchmark methodology |
| `.mcp.json.example` | Example stdio MCP entry for `amigent-server` |

### 3.3 Host-Side Source, Native Code, Packaged Binaries, and Tests Inspected

- **MCP server and runtime modules (`src/amigent/`):** `server.py` (all 4,939 lines), `safety.py`, `channel.py`, `amigentd.py`, `amigactl.py`, `sessions.py`, `machines.py`, `roster.py`, `locks.py`, `pack.py`, `tls.py`, `secret.py`, `paths.py`, `net.py`, `power.py`, `client.py`, `files.py`, `errors.py`, `daemons.py`, `system.py`, `memory.py`, `probes.py`, `screentext.py`, `pictures.py`, `screendiff.py`, `watch.py`, `notes.py`, `journal.py`, `uptime.py`, `install.py`, `inventory.py`, `others.py`, `alerts.py`, `hunks.py`, `project.py`, `amigus.py`, `ppc.py`, `graphics.py`, `chipset.py`, `gdb.py`, `emu68.py`, `emu68card.py`, `emu68net.py`, `pistorm.py`, `serial_log.py`, `aminet.py`, `follow.py`, `update.py`, `setup.py`, `doctor.py`, `viewer.py`, `webserver.py`, `fleet.py`, `hrtmon.py`.
- **Amiga-side scripts (`src/amigent/amiga/`):** `amigent-scan`, `amigent-repair`, `amigent-update.rexx`.
- **Packaged Amiga binaries (`src/amigent/amiga/bin/`):** `amigentd`, `amigentd.000`, `amigentd.apollo` (`132,140 B`), `amigent-apollo-probe` (`3,108 B`), `amigent-monitor`, `amigent-monitor.apollo` (`22,804 B`), `amigent-status`, `amigent-levels`, and historical `amigentd.080` (explicitly excluded from wheel/sdist via `pyproject.toml` lines 56–57).
- **Native Amiga/Apollo C sources (`src/native/amiga/`):** `Makefile.apollo`, `apollo/apollo_detect.c`, `apollo/apollo_mmio.c`, and targeted handler inspection in `daemon/amigentd.c` (`c_sysinfo`, `c_exec`, `hooks_start`, `c_poke`, `c_trace`, `c_audio`, `c_audio_stream`, `c_locks`, `c_cpu`, `c_drag`, `main()` / `tool_types`).
- **Tests (`tests/`):** `test_mcp_safety.py`, `test_apollo_packaging.py`.
- **Local editable `.venv` in the `amigent` repository:** Python `3.11.15` (Linux/WSL layout) containing `mcp-1.30.0.dist-info` (inspected `mcp/server/fastmcp/server.py`, `mcp/server/fastmcp/tools/tool_manager.py`, `mcp/server/lowlevel/server.py`), `amigent.egg-info` (`Version: 1.5.0`, editable link to source tree), and stale dist-info `amigent-1.3.1rc2.dist-info`.

### 3.4 Host Installation and MCP Configuration Availability

| Component | Observed Availability | Notes and Limitations |
| --- | --- | --- |
| **ATestFramework workspace MCP config** | **Absent** for AmiGent | Workspace MCP configuration defines only `github-atestframework`; global user MCP configuration defines only `GitLab`. |
| **Sibling AmiGent workspace MCP config** | Present (local, untracked and excluded from AmiGent Git) | *Host-side inspection evidence (Cursor read the configuration file content); not an operator confirmation unless the operator separately confirms it.* The entry named `"amigent"` launches a separate virtual-environment binary inside a WSL2 Linux distribution with `AMIGENT_REQUIRE_TLS=1` and `AMIGENT_READ_ONLY=1` (and does not set `AMIGENT_NO_UPDATE_CHECK` in that file). Distribution name, user name and in-distribution paths are omitted from this repository. |
| **External WSL2 MCP binary** | Inspected under temporary isolation (Section 5.2) | Wheel **`amigent==1.4.0`** / `mcp==1.30.0`; restricted six-tool **Exposed** verified via metadata-only session. Distribution returned to `Stopped` after restoration of `networkingMode=mirrored`. |
| **Windows native host CLIs** | **Absent from `PATH`** | `amigent-server`, `amigent-viewer`, `amigent-setup`, `amigent-doctor`, `amigent-fleet`, `amigent-serial`, and `pipx` were not found on Windows `PATH`. |
| **Host user config directory** | Present (`link.json` only) | User-level `.config/amigent` exists on the Windows host and contains only `link.json` (machine-specific compression telemetry omitted here). No `amigas.json`, keys, or TLS pins exist under the Windows user config directory; `%LOCALAPPDATA%\amigent` does not exist. |

---

## 4. Missing Materials, Access Limitations, and Epistemic Boundary

1. **Source revision ≠ installed runtime:** Documented findings for `fbbecc78` (`1.5.0`, 97 tools) must not be treated as describing the sibling WSL2 install, which is wheel **`amigent==1.4.0`** (79 tool definitions; Section 5.2).
2. **Stale checkout `.venv` metadata warning:** The Windows AmiGent checkout's local `.venv` still contains older dist-info alongside `1.5.0` egg-info and must not be confused with the sibling WSL2 runtime.
3. **Live V4-SA daemon uncertainty:** AmiGent's acceptance notes of 23 November 2026 remain historical documentation only. The physical target's installed `amigentd` revision/flags remain **untested**.
4. **No physical hardware contact / no `tools/call`:** Stage 1 issued no target-directed traffic and invoked no MCP tools.
5. **Interface-exposure limitation (open):** The verified restricted six-tool surface still lacks standalone `SYSINFO`, `VOLUMES`, `STAT`, `CHECKSUM`, `READ`, `PEEK` and screen enumeration. Unrestricted operation is not an acceptable automatic workaround.
6. **Communications-loss limitation (open):** Installed `1.4.0` still implements reconnect/repeat/follow-up and provides **no** disable switch (Section 5.2).

---

## 5. Host-Only Runtime Investigation (2026-12-03)

### 5.1 Initial assessment under mirrored networking (blocker)

Before any temporary networking change, host-only inspection established that starting the sibling distribution under **mirrored** WSL networking would share the host network path to configured targets, with no matching Hyper-V AmiGent/target deny rules. That arrangement was therefore **not** used for MCP metadata retrieval. Sibling MCP configuration content (host-side file inspection, not operator confirmation) sets `AMIGENT_REQUIRE_TLS=1` and `AMIGENT_READ_ONLY=1` and does not set `AMIGENT_NO_UPDATE_CHECK`.

### 5.2 Authorised temporary isolation and installed-runtime verification

The operator later authorised a **temporary** host WSL setting `networkingMode=none`, with exact preservation and restoration of the prior configuration, no permanent firewall changes, and no AmiGent modifications.

| Step | Result |
| --- | --- |
| Unrelated WSL workloads | Only the Windows `wslservice` process was present; the sibling distribution was `Stopped`; no other WSL distributions were running. |
| Temporary isolation | `networkingMode=none` applied; WSL shut down and restarted. Inside the distribution: only `lo`/`127.0.0.1`, empty routing table, empty resolver config, external ping `Network is unreachable`. Windows interop paths remained visible, but Linux sockets had no off-host route. Isolation was treated as adequate for metadata-only work; it was **not** assumed to be a general security boundary. |
| Installed package | Non-editable wheel **`amigent==1.4.0`** in the sibling virtual environment; entry point `amigent.server:main`. **MCP SDK `mcp==1.30.0`**. Not a git checkout of `fbbecc78`; no local source tree was attached to that install. |
| Difference from `fbbecc78` / `1.5.0` | Material: installed **`1.4.0`** vs inspected source **`1.5.0`**. Package defines **79** `@mcp.tool()` functions vs **97** in `fbbecc78`. Same six-name `READ_ONLY_TOOLS` set. Advertised restricted schemas omit the `1.5.0` keyword-only `machine` parameter. No evidence of additional local patches beyond the released `1.4.0` wheel contents (no editable install, no overlay git). |
| Read-only / TLS | `safety.py` still exposes only `AMIGENT_READ_ONLY` and `AMIGENT_REQUIRE_TLS`. Runtime `initialize` instructions under the test env stated only the six read-only tools are offered. |
| Update-check switch | **`AMIGENT_NO_UPDATE_CHECK` is absent** from installed `1.4.0` modules; setting it in the metadata session was therefore inert. Installed `main()` has no `refresh_in_background()` path. |
| Communications-loss behaviour | `_with_ctl` reconnect-and-repeat, screen `_retry`, `amiga_run`→`amiga_status` follow-up, and `amigactld` fallback logic remain present. Grep for disable switches (`NO_RECONNECT`, `AMIGENT_NO_RECONNECT`, etc.) found **none**. **The installed runtime does not already address the communications-loss compatibility problem.** |
| MCP metadata session | Isolated stdio session with `AMIGENT_READ_ONLY=1`, `AMIGENT_REQUIRE_TLS=1`, `AMIGENT_NO_UPDATE_CHECK=1`. Methods only: `initialize`, `notifications/initialized`, `tools/list`, `resources/list`, `resources/templates/list`, `prompts/list`. **No `tools/call`.** |
| Exposed interface | **6 tools:** `amiga_installs`, `amiga_list`, `amiga_loaded`, `amiga_notes`, `amiga_screen_text`, `amiga_tasks` (all with `readOnlyHint=true`). Resources/templates/prompts empty. Matches the documented restricted allowlist. |
| Configuration restoration | Original WSL configuration restored byte-for-byte from the pre-change backup; `networkingMode=mirrored` confirmed; distribution returned to `Stopped`. |

**Exposure scope statement:** The six-tool **Exposed** result applies only to this sibling virtual-environment binary under the environment variables above and under temporary `networkingMode=none`. It is not a claim about mirrored networking, unrestricted mode, `1.5.0`, or any other deployment.

### 5.3 Compatibility assessment (installed runtime)

| Question | Assessment |
| --- | --- |
| Sufficient restricted capabilities for initial target interrogation? | **No.** Verified exposure still lacks standalone identity / volume / file-read / memory / screen-enumeration primitives required for ATestFramework safety checks. |
| Can it prevent automatic reconnection / repeat after communications loss? | **No.** Behaviours remain; no disable mechanism found in `1.4.0`. |
| Further AmiGent enhancement or alternative adapter? | **Yes, still required** for a restricted-but-sufficient surface and for communications-loss compatibility. Retained as discovery findings / potential external capability requests only; no AmiGent change authorised here. |

---

## 6. Prerequisite Separation (R12)

The following prerequisite sets are **independent**. Satisfying one does not satisfy another, and none may circularly require a later stage's outcomes:

| Tier | Purpose | Prerequisites | Explicitly not required / not authorised by this tier |
| --- | --- | --- | --- |
| **P1 — Passive host-runtime inspection** | Read host configuration, registration state, offline store presence, and (when separately authorised and isolated) installed files inside a stopped environment. | Operator authorisation for host inspection; no target contact. | Does **not** require live MCP metadata, Stage 2 target answers, `T:` verification, or EXEC. |
| **P2 — Isolated MCP metadata retrieval** | `initialize`, `notifications/initialized`, `tools/list`, `resources/list`, `resources/templates/list` (if supported), `prompts/list` only; **no** `tools/call`. | P1 knowledge of which binary is under test; **effective isolation** from physical and other configured targets; runtime confirmation that `AMIGENT_READ_ONLY` and `AMIGENT_REQUIRE_TLS` are honoured as configured; restricted configuration as the basis. Treat `AMIGENT_NO_UPDATE_CHECK` as applicable only on runtimes that implement it (absent/inert on installed `1.4.0`). | Does **not** require Stage 2 target interrogation, `T:` destination, daemon baseline on the target, or any tool invocation. Must not be used to "test" isolation by probing targets. |
| **P3 — Live Stage 2 target interrogation** | Assessed read-only target contact under [`CAPABILITY-DISCOVERY.md`](../CAPABILITY-DISCOVERY.md) Stage 2. | Stage 1 review closure or explicit acceptance of open Stage 1 limitations; explicit operator authorisation for Stage 2; per-operation safety assessment ([`stage-2-candidates-and-questions.md`](stage-2-candidates-and-questions.md), Section 3.4); communications-loss compatibility for each chosen operation (`safety-and-mcp-assessment.md`, Section 3.5). Prefer a verified **Exposed** surface from P2 when available, but P3 must not invent exposure findings. | Does **not** require EXEC-dependent probes to answer Stage 2 questions that those probes themselves presuppose. |
| **P4 — Later EXEC-dependent or environment-specific operations** | Operations that write `T:` scratch files, run AmigaDOS via `EXEC`, or depend on Workbench vs CLI-without-Workbench transitions. | P3 baseline as applicable; **independently established** `T:` destination before any EXEC-dependent operation; `RAM:` resource/ownership/cleanup rules even when `T:` maps to `RAM:`; identified daemon revision/flags/hooks; environment transition procedure where relevant. | Must not use EXEC to establish the `T:` destination that EXEC itself requires. |

Circular dependencies removed or refused: establishing `T:` must not depend on `amiga_status`/`amiga_exec`; isolation must not be "proven" by contacting the target; Stage 2 must not be treated as a prerequisite for host-only P1/P2 work.
