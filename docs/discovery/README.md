# Phase 2, Stage 1 — Passive Capability Discovery

> **Status and scope:** This directory records the **Stage 1 (Passive Inspection)** findings for **ATestFramework**, conducted strictly without contacting the physical ApolloOS target, connecting to `amigentd` or `amigactld`, or starting or querying any MCP server runtime. Stage 1 remains **open** pending independent review of these documents and the resolution, or explicit operator acceptance, of the outstanding interface-exposure limitations recorded below.
> - **Documented** classifications reflect static inspection of one AmiGent **source revision** and its documentation. They are not statements about any installed or running software.
> - **Exposed** classifications remain **`unverified`** across all entries. `ATestFramework` has no AmiGent MCP server configured, and the runtime referenced by the sibling AmiGent workspace was neither started nor inspected.
> - **Observed** classifications remain **`untested`** across all entries in accordance with Stage 1 constraints ([`CAPABILITY-DISCOVERY.md`](../CAPABILITY-DISCOVERY.md), [`ADR-0009`](../adr/0009-capability-classification-and-staged-discovery.md)).
> - **Technology neutrality:** Markdown is used here solely as a provisional human-readable Stage 1 reporting medium. This does **not** select ATestFramework's eventual capability inventory file format, schema language, storage technology, or implementation technology, and nothing in this directory authorises a modification to AmiGent.
> - **Path convention:** Source paths and line numbers written without a hyperlink (for example `src/amigent/server.py:343`) refer to the AmiGent repository at the inspected commit, not to ATestFramework.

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
5. **Automatic follow-up operations after communications loss require assessment against ATestFramework's taint rules.** AmiGent's source re-issues some commands after a dropped link and `amiga_run` invokes `amiga_status()` after a connection drop. Communications loss taints the target under [`ARCHITECTURE.md`](../ARCHITECTURE.md) (Sections 4.3, 6.3 and 6.4) and [`ADR-0005`](../adr/0005-physical-recovery-and-deferred-automation.md); automatic follow-up traffic and execution are in tension with those rules (`safety-and-mcp-assessment.md`, Section 3.5).
6. **`amigentd` hooks, startup flags and daemon revisions are baseline characteristics.** The daemon patches system vectors, alters the DOS requester window pointer, and behaves differently by revision and flags (`NOTEXT`, `NODEBUG`, `TLSONLY`, `ALLOWPOKE`). These are part of the target baseline and are currently unknown for the physical target (`amigent-architecture.md`, Section 4; `safety-and-mcp-assessment.md`, Section 3.6).
7. **Candidate Stage 2 operations require individual safety assessment** and must not rely solely on the `AMIGENT_READ_ONLY` flag (`stage-2-candidates-and-questions.md`, Section 3).
8. **Potential AmiGent capability gaps are retained as discovery findings or potential external capability requests.** They are not authorised modifications to AmiGent, and no change to AmiGent or any other repository is proposed or implied by this directory (`stage-2-candidates-and-questions.md`, Section 1.1).

### C. Stage 2 gate

No Stage 2 activity has begun. The six prerequisite questions in `stage-2-candidates-and-questions.md` (Section 4) remain open and are preserved in full.

---

## 1. Document Index

| Document | Scope |
| --- | --- |
| [`README.md`](README.md) | Source inventory, provenance, environment/configuration availability, and Stage 1 summary. |
| [`amigent-architecture.md`](amigent-architecture.md) | AmiGent architectural boundaries, host–target transports, `amigentd` internals, out-of-band paths, and ApolloOS/68080 divergences. |
| [`safety-and-mcp-assessment.md`](safety-and-mcp-assessment.md) | MCP metadata retrieval safety assessment, `AMIGENT_READ_ONLY` / `AMIGENT_REQUIRE_TLS` enforcement analysis, side-effect and persistent-write findings, and doc-versus-source conflicts. |
| [`initial-capability-inventory.md`](initial-capability-inventory.md) | Complete 97-tool MCP index and provisional thirteen-field conceptual capability inventory ([`CAPABILITY-DISCOVERY.md`](../CAPABILITY-DISCOVERY.md), Section 5). |
| [`stage-2-candidates-and-questions.md`](stage-2-candidates-and-questions.md) | Identified limitations and capability gaps (retained as discovery findings), host-only versus target-communicating classification of candidate Stage 2 operations (none executed), the individual safety-assessment requirements, the six preserved prerequisite questions, and review-derived assessment items. |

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
| **Sibling AmiGent workspace MCP config** | Present (local, untracked and excluded from AmiGent Git) | *Operator-confirmed by configuration content only, not runtime-verified:* configures an MCP server entry named `"amigent"` that invokes a separate virtual-environment binary inside a WSL2 Linux distribution with `AMIGENT_REQUIRE_TLS=1` and `AMIGENT_READ_ONLY=1`. Distribution name, user name and in-distribution paths are deliberately omitted from this repository. Whether the configured binary honours those variables as the inspected source does is **unverified**. |
| **External WSL2 MCP binary** | **Not started / Not inspected** | The WSL2 distribution's registration state was read once from the host's distribution list and was `Stopped`. Its environment was not launched, modified, or inspected. Its installed package version, any local patches, and its actual `tools/list` output are therefore unknown, and the inspected source revision must not be assumed to match it. |
| **Windows native host CLIs** | **Absent from `PATH`** | `amigent-server`, `amigent-viewer`, `amigent-setup`, `amigent-doctor`, `amigent-fleet`, `amigent-serial`, and `pipx` were not found on Windows `PATH`. |
| **Host user config directory** | Present (`link.json` only) | User-level `.config/amigent` exists on the Windows host and contains only `link.json` (machine-specific compression telemetry omitted here). No `amigas.json`, keys, or TLS pins exist under the Windows user config directory; `%LOCALAPPDATA%\amigent` does not exist. |

---

## 4. Missing Materials, Access Limitations, and Epistemic Boundary

1. **Unverified runtime MCP environment (source revision ≠ runtime):** Because `ATestFramework` has no AmiGent MCP server entry and the sibling workspace's MCP entry executes a separate external virtual-environment binary inside a stopped WSL2 distribution, the exact deployed revision inside that WSL environment and its live `tools/list` output remain **unverified**. Source-level findings (97 registered tools, six-tool read-only allowlist, zero-socket metadata retrieval) describe the inspected commit only.
2. **Stale `.venv` metadata warning:** The local `amigent/.venv` contains an older `amigent-1.3.1rc2.dist-info` alongside `src/amigent.egg-info` (`1.5.0`); version provenance therefore relies on `src/amigent/__init__.py` (`1.5.0`) and Git commit `fbbecc78e4ae7135fa6b0e29eaff56dd77646642`. This `.venv` is a Linux-layout environment inside the AmiGent checkout and must not be confused with the separate WSL2 runtime referenced by the MCP configuration.
3. **Live V4-SA daemon uncertainty (installed daemon ≠ source):** Per AmiGent's `docs/APOLLO_V4_HARDWARE_ACCEPTANCE_1_5_0.md` (Section 9), the physical Apollo V4-SA was documented on 23 November 2026 as having production protocol-5/TLS daemon **A** (`b00fef0e...`) on disk while `1.5.0` candidate **C** (`0f1405a1...`) was only RAM-tested for Viewer Hear and then removed. This is AmiGent documentation of a past state, not an ATestFramework observation. The actual installed and running daemon, its startup flags (`TLSONLY`, `NOTEXT`, `NODEBUG`, `ALLOWPOKE`, `SETUP`, `QUIET`), and its configuration on the physical target remain **untested** and **unknown** until operator-authorised Stage 2 interrogation.
4. **No physical hardware contact:** Neither `amigentd`, `amigactld`, nor the ApolloOS target was contacted in Stage 1, and no target-directed network request was issued.
5. **Interface-exposure limitation (open):** Even once runtime exposure is verified, the restricted interface may lack capabilities required for ATestFramework's safety checks, and unrestricted operation is not an acceptable automatic workaround. This limitation requires resolution or explicit operator acceptance before Stage 1 can close (see Key Findings above and `stage-2-candidates-and-questions.md`).
