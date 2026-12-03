# Phase 2, Stage 1 — Passive Capability Discovery

> **Status and scope:** This directory records the **Stage 1 (Passive Inspection)** findings for **ATestFramework**, conducted without contacting the physical ApolloOS target, connecting to `amigentd` or `amigactld`, or starting an AmiGent MCP session. Stage 1 remains **open** pending review closure and the resolution, or explicit operator acceptance, of the outstanding interface-exposure and isolation limitations recorded below.
> - **Documented** classifications reflect static inspection of one AmiGent **source revision** and its documentation. They are not statements about any installed or running software.
> - **Exposed** classifications remain **`unverified`** across all entries. `ATestFramework` has no AmiGent MCP server configured. Host-only inspection of the sibling workspace MCP configuration and WSL registration state was performed; the sibling WSL2 distribution was **not** started because effective isolation from configured targets could not be established without further operator action (Section 5). No live `tools/list` was obtained.
> - **Observed** classifications remain **`untested`** across all entries in accordance with Stage 1 constraints ([`CAPABILITY-DISCOVERY.md`](../CAPABILITY-DISCOVERY.md), [`ADR-0009`](../adr/0009-capability-classification-and-staged-discovery.md)).
> - **Technology neutrality:** Markdown is used here solely as a provisional human-readable Stage 1 reporting medium. This does **not** select ATestFramework's eventual capability inventory file format, schema language, storage technology, or implementation technology, and nothing in this directory authorises a modification to AmiGent.
> - **Path convention:** Source paths and line numbers written without a hyperlink (for example `src/amigent/server.py:343`) refer to the AmiGent repository at the inspected commit, not to ATestFramework. Private host paths, distribution names, credentials and target addresses are omitted from version control.

---

## Key Findings and Epistemic Boundaries

### A. Five distinctions that every reader must preserve

| # | Distinction | Established in Stage 1 *(source inspection)* | Not established in Stage 1 |
| --- | --- | --- | --- |
| 1 | **Inspected source revision vs runtime and installed software** | AmiGent source at commit `fbbecc78e4ae7135fa6b0e29eaff56dd77646642` (`1.5.0`, `v1.5.0-132-gfbbecc7`) was read directly (Section 3.1). | The uninspected, stopped WSL2 runtime (its installed package, any local patches, its actual `tools/list` output) and the **unverified installed `amigentd` daemon** on the physical target (revision, protocol, startup flags, hooks). The source revision must not be presumed to describe either. |
| 2 | **Source-defined MCP tool registration vs actual runtime interface exposure** | `server.py` defines 97 `@mcp.tool()` functions and, under `AMIGENT_READ_ONLY=1`, a six-tool allowlist (**Documented**). | What a configured MCP client would actually be offered (**Exposed** = `unverified`), and whether a runtime build matches that source. |
| 3 | **AmiGent's read-only mode vs independently established non-persistent operation safety** | `AMIGENT_READ_ONLY=1` is a source-level *tool-surface and wire-opcode allowlist* with documented behavioural reductions. | That any operation is non-persistent on the actual target. The flag is an AmiGent design choice, not an ATestFramework safety verdict; it does not establish `T:` or `RAM:` destinations, resource impact, side effects of connecting, or daemon baseline effects. Each candidate operation requires its own assessment. |
| 4 | **Host-side vs target-side operations, including indirect effects** | Each operation's host-side writes, host network traffic, and target-directed traffic were identified from source. | Observed behaviour. Host-side operations can have indirect target consequences (for example a connection that triggers a daemon benchmark, a screen-client takeover, or an automatic follow-up command). See `stage-2-candidates-and-questions.md`, Section 3. |
| 5 | **Source-level MCP metadata safety findings vs verification of the actual configured runtime** | In the inspected source, startup and metadata retrieval (`initialize`, `tools/list`, `resources/list`, `prompts/list`) open no sockets to `amigentd` or `amigactld` (**Documented**). | That the configured runtime behaves the same way. The finding applies to the source revision only until a host-only runtime check is separately authorised and performed. |

### B. Findings recorded prominently

1. **The restricted MCP interface may not expose all capabilities required by ATestFramework's safety checks.** `AMIGENT_READ_ONLY=1` offers six tools. It omits standalone `SYSINFO`, `VOLUMES`, `STAT`, `CHECKSUM`, `READ`, `PEEK`, and screen enumeration, which are the primitives most relevant to target identity, environment discrimination, and `T:` verification (`safety-and-mcp-assessment.md`, Section 2.1; `stage-2-candidates-and-questions.md`, Section 1).
2. **Unrestricted MCP operation is not an acceptable automatic workaround.** Unrestricted mode offers all 97 tools, including persistent writes, deletion, `EXEC`, reboot and power tools. Selecting it merely to reach a missing read-only primitive is not endorsed. Any use requires explicit operator authorisation and individual operation assessment.
3. **The actual destination of `T:` must be established before any `EXEC`-dependent operation is permitted.** `amigentd` `EXEC` creates scratch files in `T:`, and `T:` may or may not resolve to `RAM:`. This is unknown until independently determined (`safety-and-mcp-assessment.md`, Section 3.2).
4. **Even `RAM:`-resolved scratch files remain subject to resource protection, ownership and cleanup requirements.** A `RAM:` destination removes the persistent-write concern only; it does not remove memory-reserve checks, the question of which component owns and removes each file, or cleanup verification. Some AmiGent artefacts are documented as never deleted (`safety-and-mcp-assessment.md`, Section 3.2).
5. **Automatic follow-up operations after communications loss require assessment against ATestFramework's taint rules, and a framework-side halt after an MCP return is insufficient.** AmiGent's source may already have reconnected, repeated an operation, changed transport or executed follow-up work inside a tool call before the client sees the result. `AMIGENT_READ_ONLY` and `AMIGENT_REQUIRE_TLS` do not disable automatic reconnection. Operations whose internal communications-loss behaviour cannot be reconciled with ATestFramework's accepted safety requirements must remain blocked (`safety-and-mcp-assessment.md`, Section 3.5).
6. **`amigentd` hooks, startup flags and daemon revisions are baseline characteristics.** The daemon patches system vectors, alters the DOS requester window pointer, and behaves differently by revision and flags (`NOTEXT`, `NODEBUG`, `TLSONLY`, `ALLOWPOKE`). These are part of the target baseline and are currently unknown for the physical target (`amigent-architecture.md`, Section 4; `safety-and-mcp-assessment.md`, Section 3.6).
7. **Candidate Stage 2 operations require individual safety assessment** and must not rely solely on the `AMIGENT_READ_ONLY` flag (`stage-2-candidates-and-questions.md`, Section 3).
8. **Potential AmiGent capability gaps are retained as discovery findings or potential external capability requests.** They are not authorised modifications to AmiGent, and no change to AmiGent or any other repository is proposed or implied by this directory (`stage-2-candidates-and-questions.md`, Section 1.1).

### C. Stage 2 gate

No Stage 2 activity has begun. The six prerequisite questions in `stage-2-candidates-and-questions.md` (Section 4) remain open and are preserved in full.

---

## 1. Document Index

| Document | Scope |
| --- | --- |
| [`README.md`](README.md) | Source inventory, provenance, host-only runtime/isolation status, P1–P4 prerequisite separation, and Stage 1 summary. |
| [`amigent-architecture.md`](amigent-architecture.md) | AmiGent architectural boundaries, host–target transports, `amigentd` internals, out-of-band paths, and ApolloOS/68080 divergences. |
| [`safety-and-mcp-assessment.md`](safety-and-mcp-assessment.md) | MCP metadata retrieval safety assessment, `AMIGENT_READ_ONLY` / `AMIGENT_REQUIRE_TLS` enforcement analysis, side-effect findings with precise omit/introduce conditions, communications-loss compatibility (including insufficiency of post-return halts), and doc-versus-source conflicts. |
| [`initial-capability-inventory.md`](initial-capability-inventory.md) | Complete 97-tool MCP index and provisional thirteen-field conceptual capability inventory ([`CAPABILITY-DISCOVERY.md`](../CAPABILITY-DISCOVERY.md), Section 5). |
| [`stage-2-candidates-and-questions.md`](stage-2-candidates-and-questions.md) | Identified limitations and capability gaps (retained as discovery findings), host-only versus target-communicating classification of candidate Stage 2 operations (none executed), individual safety-assessment requirements, separated prerequisite questions, and review-derived assessment items. |

---

## 2. Authoritative Reference Baseline (ATestFramework)

All Stage 1 discovery work was carried out on working branch `docs/phase-2-passive-discovery`, created from synchronised `main` (`708f575c4d3705e04146a3fb57a874ed339ca813`, PR #2 squash-merge). Authoritative constraints were drawn from:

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
| **Sibling AmiGent workspace MCP config** | Present (local, untracked and excluded from AmiGent Git) | *Host-side inspection evidence (Cursor read the configuration file content); not an operator confirmation unless the operator separately confirms it.* The entry named `"amigent"` launches a separate virtual-environment binary inside a WSL2 Linux distribution with `AMIGENT_REQUIRE_TLS=1` and `AMIGENT_READ_ONLY=1` (and does not set `AMIGENT_NO_UPDATE_CHECK` in that file). Distribution name, user name and in-distribution paths are omitted from this repository. Whether the configured binary honours those variables as the inspected source does remains **unverified**. |
| **External WSL2 MCP binary** | **Not started / filesystem not inspected** | The WSL2 distribution's registration state was read from the host and was `Stopped`. Host-only isolation assessment concluded that starting it under the current mirrored WSL networking arrangement would share the host network path to configured targets, with no ATestFramework-authorised network-none start and no matching Hyper-V firewall deny rules for AmiGent/target ports. The distribution was therefore left unstarted; installed package version, local patches, startup services and actual `tools/list` remain unknown. |
| **Windows native host CLIs** | **Absent from `PATH`** | `amigent-server`, `amigent-viewer`, `amigent-setup`, `amigent-doctor`, `amigent-fleet`, `amigent-serial`, and `pipx` were not found on Windows `PATH`. |
| **Host user config directory** | Present (`link.json` only) | User-level `.config/amigent` exists on the Windows host and contains only `link.json` (machine-specific compression telemetry omitted here). No `amigas.json`, keys, or TLS pins exist under the Windows user config directory; `%LOCALAPPDATA%\amigent` does not exist. |

---

## 4. Missing Materials, Access Limitations, and Epistemic Boundary

1. **Unverified runtime MCP environment (source revision ≠ runtime):** Because `ATestFramework` has no AmiGent MCP server entry and the sibling workspace's MCP entry executes a separate external virtual-environment binary inside a stopped WSL2 distribution that was not started, the exact deployed revision inside that WSL environment and its live `tools/list` output remain **unverified**. Source-level findings (97 registered tools, six-tool read-only allowlist, zero-socket metadata retrieval) describe the inspected commit only.
2. **Stale `.venv` metadata warning:** The local `amigent/.venv` contains an older `amigent-1.3.1rc2.dist-info` alongside `src/amigent.egg-info` (`1.5.0`); version provenance therefore relies on `src/amigent/__init__.py` (`1.5.0`) and Git commit `fbbecc78e4ae7135fa6b0e29eaff56dd77646642`. This `.venv` is a Linux-layout environment inside the AmiGent checkout and must not be confused with the separate WSL2 runtime referenced by the MCP configuration.
3. **Live V4-SA daemon uncertainty (installed daemon ≠ source):** Per AmiGent's `docs/APOLLO_V4_HARDWARE_ACCEPTANCE_1_5_0.md` (Section 9), the physical Apollo V4-SA was documented on 23 November 2026 as having production protocol-5/TLS daemon **A** (`b00fef0e...`) on disk while `1.5.0` candidate **C** (`0f1405a1...`) was only RAM-tested for Viewer Hear and then removed. This is AmiGent documentation of a past state, not an ATestFramework observation. The actual installed and running daemon, its startup flags (`TLSONLY`, `NOTEXT`, `NODEBUG`, `ALLOWPOKE`, `SETUP`, `QUIET`), and its configuration on the physical target remain **untested** and **unknown** until operator-authorised Stage 2 interrogation.
4. **No physical hardware contact:** Neither `amigentd`, `amigactld`, nor the ApolloOS target was contacted in Stage 1, and no target-directed network request was issued.
5. **Interface-exposure limitation (open):** Even once runtime exposure is verified, the restricted interface may lack capabilities required for ATestFramework's safety checks, and unrestricted operation is not an acceptable automatic workaround. This limitation requires resolution or explicit operator acceptance before Stage 1 can close (see Key Findings above and `stage-2-candidates-and-questions.md`).
6. **WSL isolation blocker (open):** Host-only assessment of the sibling WSL2 runtime is recorded in Section 5. Isolated MCP metadata retrieval remains blocked until the operator provides an isolation arrangement that does not require unauthorised host networking or security changes.

---

## 5. Host-Only Runtime Investigation and Isolation Blocker (2026-12-03)

Operator direction authorised host-only investigation of the existing sibling WSL2 MCP runtime, including starting that environment **only if** effective isolation from the physical ApolloOS target and other configured targets could first be established. The following was performed **without** starting the distribution, without mounting its filesystem, without modifying AmiGent, WSL settings, host firewall rules or networking, and without any MCP session:

| Check | Result |
| --- | --- |
| Sibling MCP configuration content | Host-side file inspection: stdio launch via `wsl.exe` into a stopped distribution; environment includes `AMIGENT_REQUIRE_TLS=1` and `AMIGENT_READ_ONLY=1`; `AMIGENT_NO_UPDATE_CHECK` is **not** set in that file. This is configuration-content evidence, not operator confirmation. |
| Distribution registration state | Reported `Stopped` (WSL2). No `amigent*` process was running on the Windows host. |
| Offline disk store | A WSL2 virtual hard disk for that distribution exists on the host; its internal filesystem was **not** mounted or read (mounting would engage WSL infrastructure under the same networking mode). |
| Host WSL networking mode | Current user WSL2 settings use **mirrored** networking with the WSL Hyper-V firewall feature enabled. No Hyper-V firewall rules matching AmiGent/target ports were found. Under mirrored networking, starting the distribution shares the host network path to whatever addresses the host can reach. |
| Source-level startup claim | Inspected source (`fbbecc78`) still documents zero `amigentd`/`amigactld` sockets during import and MCP metadata listing when `AMIGENT_READ_ONLY=1`. That claim was **not** verified against the installed runtime binary. |

**Isolation decision:** Effective isolation could **not** be established without additional operator action or configuration changes (for example an operator-approved network-none / offline start, an operator-confirmed temporary network cut that leaves the physical target unreachable, or operator-authored firewall rules). Per the authorised brief, the distribution was **not** started, and no isolated stdio MCP metadata session (`initialize` / `tools/list` / …) was attempted. **Exposed** classifications therefore remain `unverified`; unverified source-level classifications are preserved.

**Not generalised:** Nothing below is claimed about other deployments, unrestricted mode, or any configuration other than the sibling workspace MCP entry described above.

---

## 6. Prerequisite Separation (R12)

The following prerequisite sets are **independent**. Satisfying one does not satisfy another, and none may circularly require a later stage's outcomes:

| Tier | Purpose | Prerequisites | Explicitly not required / not authorised by this tier |
| --- | --- | --- | --- |
| **P1 — Passive host-runtime inspection** | Read host configuration, registration state, offline store presence, and (when separately authorised and isolated) installed files inside a stopped environment. | Operator authorisation for host inspection; no target contact. | Does **not** require live MCP metadata, Stage 2 target answers, `T:` verification, or EXEC. |
| **P2 — Isolated MCP metadata retrieval** | `initialize`, `notifications/initialized`, `tools/list`, `resources/list`, `resources/templates/list` (if supported), `prompts/list` only; **no** `tools/call`. | P1 knowledge of which binary is under test; **effective isolation** from physical and other configured targets; runtime confirmation that `AMIGENT_READ_ONLY`, `AMIGENT_REQUIRE_TLS` and `AMIGENT_NO_UPDATE_CHECK` are honoured as configured; restricted configuration as the basis. | Does **not** require Stage 2 target interrogation, `T:` destination, daemon baseline on the target, or any tool invocation. Must not be used to "test" isolation by probing targets. |
| **P3 — Live Stage 2 target interrogation** | Assessed read-only target contact under [`CAPABILITY-DISCOVERY.md`](../CAPABILITY-DISCOVERY.md) Stage 2. | Stage 1 review closure or explicit acceptance of open Stage 1 limitations; explicit operator authorisation for Stage 2; per-operation safety assessment ([`stage-2-candidates-and-questions.md`](stage-2-candidates-and-questions.md), Section 3.4); communications-loss compatibility for each chosen operation (`safety-and-mcp-assessment.md`, Section 3.5). Prefer a verified **Exposed** surface from P2 when available, but P3 must not invent exposure findings. | Does **not** require EXEC-dependent probes to answer Stage 2 questions that those probes themselves presuppose. |
| **P4 — Later EXEC-dependent or environment-specific operations** | Operations that write `T:` scratch files, run AmigaDOS via `EXEC`, or depend on Workbench vs CLI-without-Workbench transitions. | P3 baseline as applicable; **independently established** `T:` destination before any EXEC-dependent operation; `RAM:` resource/ownership/cleanup rules even when `T:` maps to `RAM:`; identified daemon revision/flags/hooks; environment transition procedure where relevant. | Must not use EXEC to establish the `T:` destination that EXEC itself requires. |

Circular dependencies removed or refused: establishing `T:` must not depend on `amiga_status`/`amiga_exec`; isolation must not be "proven" by contacting the target; Stage 2 must not be treated as a prerequisite for host-only P1/P2 work.
