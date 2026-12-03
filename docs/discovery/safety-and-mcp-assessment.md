# MCP Metadata Safety and Side-Effect Assessment (Stage 1)

> **Epistemic basis:** Most findings below are **Documented** from AmiGent source `fbbecc78` (`1.5.0`) and that checkout's `mcp` `1.30.0`. Separately, Section 1.3 records **Exposed** verification against the sibling WSL2 installed wheel **`amigent==1.4.0`** / `mcp==1.30.0` under temporary `networkingMode=none` ([`README.md`](README.md), Section 5.2). No MCP `tools/call`, no `amigentd`/`amigactld` connection, and no physical target contact occurred.
>
> **What this document does not establish:** Observed target behaviour remains **`untested`**. Source-level phrases such as "read-only" or "omitted under `AMIGENT_READ_ONLY`" describe the cited revision only unless Section 1.3 explicitly marks runtime exposure. Misleading summary verdicts such as "safe only under `READ_ONLY`" or "safe with caution" are avoided.

---

## 0. Epistemic Separations Applied in This Assessment

| Separation | Source-level statement (this document) | Left open |
| --- | --- | --- |
| Inspected source vs runtime/installed software | Statements cite `fbbecc78` (`1.5.0`) unless Section 1.3 says otherwise. | Installed `amigentd` revision, protocol and flags on the physical target. |
| Source-defined registration vs runtime exposure | 97 tools in `fbbecc78`; six survive `AMIGENT_READ_ONLY=1`. Sibling wheel `1.4.0` defines 79 tools; six exposed under Section 1.3. | Unrestricted-mode exposure; other installs/configurations. |
| Read-only mode vs independently established non-persistent safety | `AMIGENT_READ_ONLY=1` is AmiGent's own allowlist (Section 2.3). | Per-operation target safety, `T:` destination, daemon baseline, communications-loss behaviour. |
| Host-side vs target-side (including indirect) effects | Classified per operation in Section 3 and in [`stage-2-candidates-and-questions.md`](stage-2-candidates-and-questions.md), Section 3. | Whether any indirect effect actually occurs on the target. |
| Source-level metadata safety vs configured-runtime verification | Metadata retrieval opens no `amigentd`/`amigactld` sockets in the inspected source (Section 1). | Section 1.3 verified metadata-only exposure under temporary isolation; not mirrored networking or `tools/call`. |

---

## 1. MCP Metadata Retrieval Safety Assessment

### 1.1 Static Analysis of `amigent.server` Startup and Metadata Discovery

Static inspection of `src/amigent/server.py`, `tests/test_mcp_safety.py`, and `mcp` SDK `1.30.0` (`mcp/server/fastmcp/server.py`, `mcp/server/lowlevel/server.py`) establishes the following for the `1.5.0` source tree:

1. **Module import (`src/amigent/server.py:1-340`):**
   - Instantiates `_Server("amigent", instructions=...)` (`server.py:134`), `Sessions(CTL_PORT, SCREEN_PORT)` (`server.py:136`), `uptime.Seen()`, and `journal.Journal()` (`server.py:411-412`).
   - `Sessions.__init__` (`sessions.py:118-128`) resolves `AMIGENT_HOST` in-memory via `machines.identity()` (reading local `amigas.json` if present, never opening sockets). `MachineSession` is constructed lazily only inside `Sessions.resolve()`, which runs on tool invocation, not at import or metadata listing.
   - `mcp.tool` is wrapped by `_tool_noted` (`server.py:286-340`), registering tool metadata synchronously into FastMCP's in-memory `ToolManager` at import time. When `AMIGENT_READ_ONLY` is set (`safety.py:24-26`), tools outside `READ_ONLY_TOOLS` are skipped from MCP registration (`server.py:294-295`), and the 6 permitted tools receive `ToolAnnotations(readOnlyHint=True)` (`server.py:268-272`).

2. **`main()` entry point (`server.py:4865-4870`):**
   - If `READ_ONLY` is true: calls `read_only_problems()` (`server.py:4848-4862`), which inspects FastMCP's in-memory lists (`FastMCP.list_tools(mcp)`, `mcp.list_resources()`, `mcp.list_resource_templates()`, `mcp.list_prompts()`) and aborts if anything beyond `READ_ONLY_TOOLS` is present. It explicitly **skips** `update.refresh_in_background()` (`server.py:4868`).
   - If `READ_ONLY` is false: calls `update.refresh_in_background()` (`server.py:4869`), spawning a daemon thread that (unless `AMIGENT_NO_UPDATE_CHECK=1` or updated within 24 hours) queries PyPI and GitHub over HTTPS and writes host-local `<config>/update.json`. It still opens **no** sockets to `amigentd`, `amigactld`, or `amigas.json` hosts.

3. **MCP protocol handshake and metadata queries (`initialize`, `notifications/initialized`, `tools/list`, `resources/list`, `prompts/list`):**
   - Verified in `mcp/server/fastmcp/server.py` and `tests/test_mcp_safety.py:884-1030`: FastMCP serves `initialize`, `tools/list`, `resources/list`, and `prompts/list` purely from in-memory Pydantic/FastMCP tool registries without invoking any tool handler or touching `sessions.resolve()`.
   - Even `amiga_machines` (`server.py:343-364`) — which sends TLS or plain `AMGT` greetings to every entry in `amigas.json` — executes **only** when called via `tools/call`, never during `tools/list`.

### 1.2 Stage 1 Verification Verdict and Operational Boundary

| Question | Stage 1 Conclusion |
| --- | --- |
| Does `amigent` `1.5.0` **source** startup or MCP metadata retrieval (`initialize`, `tools/list`) contact the target or `amigentd`? | **No, in the inspected source (Documented, source-level only).** Zero target/daemon sockets are created during startup, `initialize`, `tools/list`, `resources/list`, or `prompts/list` under either mode (and zero PyPI HTTPS checks occur when `AMIGENT_READ_ONLY=1`). This is **not** a verification of the configured runtime: the same guarantee holds there only if that runtime is built from equivalent source and unpatched, which is unknown. |
| Was any live AmiGent MCP server launched or queried in Stage 1? | **Metadata only**, under Section 1.3: an isolated stdio session against the sibling `1.4.0` binary (no `tools/call`). `ATestFramework` itself still configures no AmiGent MCP server. |
| Status of **Exposed** capability classification | For the sibling install under Section 1.3: the six restricted tools are **Exposed (verified)**. All other tools/configurations remain **`unverified`**. |
| Does the restricted (`AMIGENT_READ_ONLY=1`) interface expose what ATestFramework's safety checks need? | **No (open limitation), including after runtime verification.** Standalone `SYSINFO`, `VOLUMES`, `STAT`, `CHECKSUM`, `READ`, `PEEK` and screen enumeration remain absent. |
| Is unrestricted mode an acceptable way to obtain the missing primitives? | **No, not automatically.** Unrestricted mode registers the full tool surface with no read-only annotations. Its use requires explicit operator authorisation and individual operation assessment (Section 2.3). |

### 1.3 Runtime metadata verification (sibling WSL2 install, 2026-12-03)

Under operator-authorised temporary `networkingMode=none` isolation ([`README.md`](README.md), Section 5.2):

| Fact | Verified value |
| --- | --- |
| Package | Wheel `amigent==1.4.0` (not editable `fbbecc78`) |
| MCP SDK | `mcp==1.30.0` |
| Environment | `AMIGENT_READ_ONLY=1`, `AMIGENT_REQUIRE_TLS=1`, `AMIGENT_NO_UPDATE_CHECK=1` (the last is **inert** on `1.4.0`) |
| Methods | `initialize`, `notifications/initialized`, `tools/list`, `resources/list`, `resources/templates/list`, `prompts/list` only |
| Exposed tools | `amiga_installs`, `amiga_list`, `amiga_loaded`, `amiga_notes`, `amiga_screen_text`, `amiga_tasks` |
| Resources / prompts | Empty |
| Communications-loss disable switch | **None** found in installed modules |

This verifies interface **exposure** for that configuration only. It does not verify network or target operation.

---

## 2. Safety Gateways (`AMIGENT_READ_ONLY` and `AMIGENT_REQUIRE_TLS`)

### 2.1 `AMIGENT_READ_ONLY=1` Enforcement Scope (`safety.py`, `server.py`, `channel.py`, `amigentd.py`)

When set (`server.py:93-132`, `test_mcp_safety.py:685-880`):
- **Offer surface:** Reduced strictly from 97 tools to **6 tools**: `amiga_list`, `amiga_screen_text`, `amiga_tasks`, `amiga_loaded`, `amiga_notes`, `amiga_installs`.
- **Behavioural modifications inside the 6 tools:**
  - `amiga_list(recursive=True)` is refused before sending any `DIR` (`server.py:2268-2270`).
  - `amiga_tasks` omits `_ppc_task_section()` because WarpOS `stat`/`Version`/`CPU` would run `EXEC` (`server.py:1114`).
  - `_note()` suppresses `NOTE` packets to `amigent-monitor`, `diary.add()` skips writing host `journal/*.jsonl`, and `main()` skips `update.refresh_in_background()` (`server.py:163, 250, 4868`).
- **Transport enforcement:** `AmigaChannel._allow()` (`channel.py:62-82, 438-441`) restricts wire opcodes to `{CMD_AUTH=17, CMD_CHANNEL=20, COMPRESS=34, SYSINFO=30, DIR=24, TEXT=32}` plus `{40, 41}` on protocol 5 (`LOADED`/`TASKS` legacy map) or `{LOADED=38, TASKS=40}` on protocol `>=6`. `Amigentd.connect()` refuses screen connections (`amigentd.py:160-161`), and `Commands.connect()` blocks `amigactld` fallback (`channel.py:931`).
- **Limitations for ATestFramework:** `AMIGENT_READ_ONLY=1` strips out `amiga_machines`, `amiga_status` (no standalone `SYSINFO` or `VOLUMES` tool exists), `amiga_read_text`, `amiga_memory`, `amiga_where`, `amiga_screens`, `amiga_ui_tree`, `amiga_menus`, `amiga_locks`, `amiga_gurus`, `amiga_screenshot`, and `amiga_listen`. Conversely, running **without** `AMIGENT_READ_ONLY=1` exposes all 91 remaining tools including `amiga_delete`, `amiga_power`, `amiga_restart`, `amiga_memory_write`, and `amiga_emu68_update`.

### 2.2 `AMIGENT_REQUIRE_TLS=1` Enforcement Scope (`safety.py`, `tls.py`, `machines.py`, `others.py`)

When set (`tls.py:86-175`, `test_mcp_safety.py:415-680`):
- Every connection to `amigentd` must authenticate against a pre-existing pinned certificate (`tls-<id>.pem`) over port `PORT+1` (`6802`); absence of pin, `AMIGENT_TLS=off`, wrong certificate, or `amigactld` fallback fails closed before sending credentials or plaintext traffic.
- Disables `_why_tls_refused` plain-port hello inspection, `machines.relocate()` `/24` LAN port sweeps, and `others.scan()` TCP port probes (`7846`, `2345`).
- **Explicit gaps (`docs/GUIDE.md:904-909`):** Does **not** apply to WinUAE GDB TCP (`amiga_emulator`), SSH (`amiga_pistorm`), local USB serial (`amiga_serial_log`), PyPI/Aminet/GitHub HTTPS, or separate `amigent-viewer` / `amigent-fleet` / `amigent-setup` processes unless the environment variable is also passed to them.

### 2.3 `AMIGENT_READ_ONLY=1` Is Not an Independently Established Safety Verdict

`AMIGENT_READ_ONLY=1` is AmiGent's own design control (an MCP offer-surface allowlist plus a wire-opcode allowlist). It is useful evidence about AmiGent's *intent*, and ATestFramework may treat it as one defence-in-depth layer. It is **not**, by itself, ATestFramework's determination that an operation is non-persistent, resource-bounded, cleanup-free, or compatible with the taint rules, for the following reasons:

1. **Source-level, not runtime-verified.** The flag's effect is established only from the inspected source and its tests. Whether the configured runtime honours it identically is unverified.
2. **Allowed operations still have side effects.** Within the six permitted tools, source analysis identifies: a connection handshake and, on protocol 5 and later, an initial `SYSINFO` that runs a synchronous CPU compression benchmark once per daemon boot and writes host `link.json` (Section 3.1, `amiga_link`); a global dependence of `amiga_screen_text` on the daemon's `SetFunction` hooks being installed (Section 3.6); and, for `amiga_list`, `DIR` traffic that exposes target directory names to the host and model context.
3. **It does not address the target baseline.** The flag cannot change which `amigentd` revision, hooks or startup flags exist on the target (Section 3.6).
4. **It does not address communications loss.** Reconnection and follow-up behaviour (Section 3.5) is a separate concern from the tool allowlist.
5. **It is not an ATestFramework safety classification.** ATestFramework's gatekeeper must classify each operation itself ([`ADR-0003`](../adr/0003-ram-confinement-and-non-persistent-scope.md), [`ADR-0009`](../adr/0009-capability-classification-and-staged-discovery.md)); unknown or unclassified persistent-write behaviour is blocked under the initial safety profile ([`ARCHITECTURE.md`](../ARCHITECTURE.md), Section 1.1).
6. **The restricted surface is narrow in ways that matter.** The six tools exclude `SYSINFO`/`VOLUMES` (so no direct `T:` or volume verification), `READ` (so no inspection of `S:Startup-Sequence` or `S:User-Startup`), `PEEK`, screen enumeration, and machine reachability. The restricted interface **may therefore not expose all capabilities required for ATestFramework's safety checks.**
7. **Unrestricted mode is not an automatic workaround.** Dropping the flag to reach those primitives registers all 97 tools, including `amiga_exec`, `amiga_delete`, `amiga_write_text`, `amiga_restart`, `amiga_power` and `amiga_memory_write`, with no read-only annotations and with host journal writes and `NOTE` packets enabled. It must not be selected automatically; it requires explicit operator authorisation, `AMIGENT_REQUIRE_TLS=1`, individual per-call assessment, and — only on runtimes that implement it — `AMIGENT_NO_UPDATE_CHECK=1` (absent/inert on installed `1.4.0`). Even then it remains an unverified-runtime, unclassified-operation risk until each call has been assessed.

**Consequence:** every candidate Stage 2 operation requires its own safety assessment (see [`stage-2-candidates-and-questions.md`](stage-2-candidates-and-questions.md), Section 3.4). Resolution options for the interface gap (a restricted-but-sufficient interface, a thin wrapper, or an external capability request to AmiGent's maintainers) are **proposals only** and are not selected here; no technology choice is made and no AmiGent modification is authorised.

---

## 3. Target-Side and Host-Side Side-Effect Analysis

### 3.1 "Read-Like" Tools with Target Execution or Write Side Effects (Unrestricted Mode)

Under `ADR-0003` (`RAM:` confinement) and `CAPABILITY-DISCOVERY.md` (Stage 2 read-only interrogation rules), tools advertised or named as status/read tools **cannot** be assumed free of target-side execution or writes:

| Tool | Source Location | Hidden Target / Network / Host Side Effects | Stage 2 Risk |
| --- | --- | --- | --- |
| **`amiga_status`** | `server.py:426-558` | Runs `EXEC` (`Version`, `CPU`, `Version FILE` on `68040/68060/powerpc/ppc.library`, `Search >NIL: S:User-Startup ...`, `List >NIL: ...` for `amiagent`/`amiga-bridge`); `c_exec` writes and removes `T:amigentd-exec-<n>`. Also triggers PyPI HTTPS update check (`_update_note()`) and writes host `uptime.json` (plus `link.json` on first `SYSINFO`). | **Excluded from Stage 2** (`EXEC` + `T:` scratch writes) |
| **`amiga_tasks`** | `server.py:1107-1144` | Under `AMIGENT_READ_ONLY=1`, `_ppc_task_section()` is omitted (`server.py:1114`), so the WarpOS `Version`/`CPU`/`showinfo`/`stat` `EXEC` path is not taken and only the `TASKS` wire opcode runs. Without that flag, unrestricted mode **introduces** those `EXEC` side effects (`T:` scratch files). | **Source-conditioned side-effect omission:** WarpOS `EXEC` path omitted only when the read-only flag is set; not an independently established Stage 2 safety verdict |
| **`amiga_rexx_ports`** | `server.py:777-780` | Calls `amiga_arexx("say show('P',, '0a'x)")`, which **writes `RAM:amigent.rexx`** (never deleted) and executes `rx RAM:amigent.rexx` via `EXEC`. | **Deferred to Stage 3** |
| **`amiga_audio_levels`** | `server.py:1352-1380` | Copies `amigent-levels` binary to **`T:amigent-levels`** (never deleted) and runs it via `EXEC`. | **Deferred to Stage 3 / Excluded if `T:` persistent** |
| **`amiga_graphics`** | `server.py:1398-1409` | Runs `EXEC` (`Version FILE LIBS:Warp3D.library` / `minigl.library` / `Picasso96API.library`) plus recursive `DIR`. | **Excluded from Stage 2** (`EXEC`) |
| **`amiga_ppc`** (`status` / `tasks` / `dismiss`) | `server.py:1274-1310` | `status`/`tasks` invoke `_system_facts()` and `EXEC` (`showinfo`, `stat`, `Search`); `dismiss` clicks screen gadgets! | **Excluded from Stage 2** |
| **`amiga_inventory`** | `server.py:2341-2378` | Runs `Execute SYS:amigent/amigent-scan`, writing `RAM:amigent-scan.script`, `RAM:amigent-inventory.txt`, `RAM:amigent-scan.done`, scanning `SYS:` volumes, and saving host JSON. | **Deferred / Long-running** |
| **`amiga_start`** | `server.py:662-684` | Calls `_clear_hold()`, which may inject `esc` keypress or release the right mouse button (`server.py:600-606`), and checks `_window_ids()` via screen socket before `Run >NIL:`. | **Stage 3/4** |
| **`amiga_find`** (empty `address`) | `server.py:621-644` | Broadcasts `/24` LAN TCP port probes (unless `AMIGENT_REQUIRE_TLS=1`) and updates `amigas.json`. | **Host/LAN scan** |
| **`amiga_link`** | `server.py:3475-3497` | Calls `sysinfo()` if policy unknown (triggers `measure_pack()` on first daemon boot); writes `<config>/link.json` if `compress` given or policy learnt. | **Side effect: `measure_pack()` + `link.json`** |
| **`amiga_cpu`** | `server.py:1500-1518` | Raises target `amigentd` channel task priority to **30** for `1..60 s` and quiets `amigent-monitor`. | **Timing/scheduling perturbation** |
| **`amiga_ui_tree`** | `server.py:2683-2735` | **Active graphical operation**, not ordinary non-persistent telemetry: opens the screen socket (`Amigentd`), displacing any active screen client such as `amigent-viewer`; `amigentd` probes Intuition hold via `ScreenToFront` on a helper process (`PROTOCOL.md:390-392`); `pictures=True` captures gadget bitmaps. Distinct from arbitrary memory inspection (`PEEK`) and from passive hooked-text reads (`TEXT`). | **Active graphical effects (screen-client takeover + `ScreenToFront` probe); not auto-qualified as Stage 2** |

### 3.2 The `T:` Assignment Concern (`amigentd.c:4862`, `ADR-0003`)

Every `EXEC` request on `amigentd` redirects output/errors to a scratch file named `T:amigentd-exec-<n>` (`amigentd.c:4862`) and deletes it after reading. Under AmigaOS/ApolloOS, `T:` is conventionally assigned to `RAM:T`, **but it can be assigned to a hard-disk directory** depending on `S:Startup-Sequence` / `S:User-Startup`. Until `T:` is independently verified to reside on `RAM:` on the target ApolloOS system, any tool invoking `EXEC` (or writing `T:amigent-levels`) cannot be guaranteed free of persistent disk writes ([`ADR-0003`](../adr/0003-ram-confinement-and-non-persistent-scope.md)).

**Required finding:** the actual destination of `T:` must be established before any `EXEC`-dependent operation is permitted. The `T:` assignment is currently **unknown** (not Documented for the target, not Observed). Establishing it is itself constrained: the restricted interface offers no tool that reads `S:Startup-Sequence`, `S:User-Startup` or the assignment table, and `amiga_status` and `amiga_exec` cannot be used to ask because they are themselves `EXEC`-dependent. Resolving this is an open prerequisite question ([`stage-2-candidates-and-questions.md`](stage-2-candidates-and-questions.md), Section 4, question 3) and an interface-exposure limitation (Section 2.3).

#### 3.2.1 `RAM:`-Resolved Scratch Files Are Still Governed

A `RAM:` destination for `T:` would remove only the *persistent-write* concern. Scratch and staging files that resolve to `RAM:` remain subject to the following ATestFramework requirements ([`ADR-0003`](../adr/0003-ram-confinement-and-non-persistent-scope.md), [`ARCHITECTURE.md`](../ARCHITECTURE.md), Sections 4.4, 6.1 and 6.2):

- **Resource protection:** scratch files consume Fast/Chip RAM. `EXEC` output is held entirely in `T:` until the command ends (`PROTOCOL.md:513-529`), so an unbounded command can consume memory without a framework-side budget. Pre-execution memory-reserve checks and runtime resource protection apply to AmiGent-initiated files as they do to test-generated files.
- **Ownership:** files are created by AmiGent components (`T:amigentd-exec-<n>` by `amigentd`; `RAM:amigent-job-<n>.*`, `RAM:amigent.rexx`, `RAM:amigent-run`, `RAM:amigent-scan.*` and `T:amigent-levels` by `amigent-server` or its helpers), not by an ATestFramework-controlled step. ATestFramework must be able to attribute each artefact to a known operation, and must not delete or overwrite files it does not own or cannot attribute.
- **Cleanup:** `amigentd` removes `T:amigentd-exec-<n>` after reading it, but a timed-out command that ignores `Ctrl-C` keeps running with its output lost (`PROTOCOL.md:526-529`), and whether a dropped channel or daemon exit would then leave the scratch file behind is not established from the source reviewed (an **open question**, not a finding). `RAM:amigent.rexx` and `T:amigent-levels` are documented as never deleted (Section 3.1). Cleanup is attempted only where its safety can be established, and cleanup verification and taint rules apply ([`ARCHITECTURE.md`](../ARCHITECTURE.md), Sections 4.3 and 4.4).
- **Baseline interaction:** such artefacts alter the volatile baseline that lifecycle stage 3 and stage 8 compare, and may collide with test-generated names if both ever use the same locations.

### 3.3 Persistent-Write and High-Hazard Operations (Excluded from Stages 2–3)

- **Target disk/configuration writes:** `amiga_write_text`, `amiga_put`, `amiga_mkdir`, `amiga_move`, `amiga_delete`, `amiga_screen_modes` (`on`/`off`/`undo` writing `DEVS:Picasso96Settings*`), `amiga_install_begin`/`end`/`undo` (copying backups, apps, and `.repair` modules into `SYS:amigent` or `AMIGENT_AMIGA_DIR`), `amiga_aminet_install` (stages archives in `T:`, unpacks to target directory), `amiga_create_project`/`amiga_build` (writes into `AMIGENT_AMIGA_DIR/projects` unless pointed at `RAM:`), `amiga_pi_network` (`setup`/`undo` writes `DEVS:NetInterfaces` and `repair.d`), `amiga_emu68_option`/`kickstart`/`undo`/`update` and `amiga_emu68_card(write_test=True)` (writes SD boot partition).
- **Direct memory/code/hardware hazards:** `amiga_memory_write` (`POKE`, blocked unless `ALLOWPOKE`), `amiga_trace(action="set")` (patches `TRAP #15` and `tc_TrapCode`; refused on `amigentd.apollo`), `amiga_hrtmon` (entering halts CPU/network), `amiga_task` (changes task priority `-128..127` or sends break signals), `amiga_restart`, `amiga_power`, `amiga_key` (`ctrl+lamiga+ramiga` triggers `ColdReboot()` on `amigentd`), `amiga_serial_log("narrow"/"wide")` (writes `RAM:amigent-emu68dbg` and executes privileged Emu68 `MOVEC`, crashing non-Emu68 CPUs if misdetected), `amiga_emulator` / `amiga_pistorm` (external host/hypervisor control).

### 3.4 Host-Side Persistence (`secret.FOLDER` / `<config>`)

Whenever the unrestricted MCP server executes targeted tools, `_noted` (`server.py:239-261`) automatically dispatches `NOTE` to `amigent-monitor` and appends JSON lines to `<config>/journal/<id>.jsonl` (except for tools listed in `UNJOURNALED`, `server.py:414-419`). Additional host files updated during normal usage include `link.json`, `uptime.json`, `update.json`, `amigas.json`, `notes/<id>.json`, `installs/<id>/*.json`, `inventory/<id>/*.json`, `states/<id>-*.json`, `screens/<id>/*.png`, `checkpoints/<id>/*.uss`, `follow/<id>/*.log`, and `serial/<id>.log`. This aligns well in principle with host evidence preservation ([`ADR-0004`](../adr/0004-progressive-evidence-and-host-persistence.md)), provided ATestFramework isolates its own evidence store rather than relying solely on AmiGent's rolling 40-entry journal (`journal.py:16`). These are **host-side** writes; they are classified separately from target-side effects (Section 3.7).

### 3.5 Automatic Follow-Up Operations After Communications Loss (Taint Assessment Required)

Under ATestFramework's rules, communications loss at any lifecycle stage leaves the target in an unknown state, taints it, and suspends further target interaction until operator assessment and recovery verification ([`ARCHITECTURE.md`](../ARCHITECTURE.md), Sections 4.3, 6.3 and 6.4; [`ADR-0005`](../adr/0005-physical-recovery-and-deferred-automation.md); [`ADR-0007`](../adr/0007-sequential-test-execution-default.md)). Source inspection shows AmiGent performing follow-up actions on its own initiative after a dropped link. These are **Documented** source behaviours; none has been Observed, and the configured runtime's behaviour is unverified.

#### 3.5.1 Framework-Side Halt Is Insufficient Against AmiGent-Internal Behaviour

ATestFramework cannot treat "stop issuing further MCP `tools/call` requests after a communications-loss indication returns" as sufficient enforcement. In the inspected source, reconnect, repeat, transport change and post-drop follow-up can already have occurred **inside** AmiGent before the MCP call returns to the client:

- `_with_ctl()` (`server.py:377-399`) closes the dropped link, reconnects, and **repeats** `fn()` before returning.
- Screen-socket traffic uses `Amigentd._retry()` (`amigentd.py:496-512`), which reconnects once and repeats the request; `_with_screen()` (`server.py:402-405`) relies on that client-side reconnect.
- `amiga_run` (`server.py:3977-3983`), after a drop, waits 5 s and invokes `amiga_status()` (further `EXEC` and probes) as part of the same tool call's return path.
- `Commands.connect()` (`channel.py:919-943`) may change transport to plaintext `amigactld` on some failures.

Any of those steps contacts a potentially tainted target before the framework observes the tool result. **Operations whose internal communications-loss behaviour cannot be reconciled with ATestFramework's accepted safety requirements must remain blocked**, even when their happy-path wire opcodes look read-only.

#### 3.5.2 `AMIGENT_READ_ONLY` and `AMIGENT_REQUIRE_TLS` Do Not Disable Automatic Reconnection

Do **not** assume that `AMIGENT_READ_ONLY=1` or `AMIGENT_REQUIRE_TLS=1` disables automatic reconnection:

| Switch | What it does change (source-level) | What it does **not** disable |
| --- | --- | --- |
| `AMIGENT_READ_ONLY=1` | Restricts the MCP offer surface and wire opcodes; suppresses `amigactld` fallback together with `REQUIRE_TLS` in `Commands.connect()` (`channel.py:929-932`); omits some `EXEC` paths (for example `_ppc_task_section`). | `_with_ctl()` reconnect-and-repeat for allowed opcodes; `Amigentd._retry()` screen reconnect; any reconnect that occurs before a tool returns. |
| `AMIGENT_REQUIRE_TLS=1` | Forces pinned TLS to `amigentd`; blocks plain-port hello inspection, LAN sweeps and `amigactld` fallback in the cases above. | The same reconnect-and-repeat helpers on the TLS path; post-drop `amiga_status()` inside `amiga_run` (that tool is outside the read-only surface, but the pattern shows TLS alone is not a reconnection off-switch). |

#### 3.5.3 Source Behaviours Requiring Assessment

| Source behaviour | Location (`fbbecc78`) | Tension with taint rules |
| --- | --- | --- |
| `_with_ctl()` wraps `amigentd` / `amigactld` command traffic (including paths used by `amiga_exec` and `amiga_run`) | `server.py:377-399` | A reconnect and repeat is an automatic follow-up interaction with a target whose state is unknown. For non-idempotent operations (any `EXEC`, write, delete) a repeat may act twice. Under `AMIGENT_READ_ONLY=1` only allowlisted read opcodes are offered, but the reconnect itself still contacts a potentially tainted target and can complete before the MCP result returns. |
| Screen-socket client reconnects via `_retry()` | `server.py:402-405`, `amigentd.py:496-512` | Same concern for screen-socket traffic; reconnect and request repeat occur inside the client before return. |
| After a dropped connection during `amiga_run`, the tool waits 5 s and calls `amiga_status()`, which runs several `EXEC` commands (`T:` scratch), TCP port probes (unless `AMIGENT_REQUIRE_TLS=1`), and a PyPI check (unless `AMIGENT_NO_UPDATE_CHECK=1`). | `server.py:3977-3983` | Target-directed `EXEC` immediately after communications loss conflicts directly with halt-on-taint ([`ADR-0005`](../adr/0005-physical-recovery-and-deferred-automation.md)): no automatic assessment or recovery probe is permitted before operator assessment. |
| `amiga_follow` continues polling after disconnection and records the disconnect time. | `server.py:3566-3568` | Continued polling may contact a tainted target; the polling policy is unverified. |
| `Commands.connect()` falls back from `amigentd` to plaintext `amigactld` (port `6800`) for most connection failures, except bad or missing key, `RegistryError`, `AMIGENT_REQUIRE_TLS=1` and `AMIGENT_READ_ONLY=1`. | `channel.py:919-943` | A fallback is a transport change the framework did not choose; suppression of that fallback still leaves reconnect-and-repeat on the primary transport. |

**Assessment required:** before any Stage 2 or later operation, each of these behaviours must be assessed against the taint rules. Until then ATestFramework must not rely on AmiGent's reconnect or follow-up behaviour; a framework-side halt after an MCP return cannot undo actions already taken inside AmiGent; and operations that cannot be reconciled with those rules remain blocked. This is recorded as a discovery finding; no change to AmiGent is proposed here.

### 3.6 `amigentd` Hooks, Startup Flags and Daemon Revisions as Baseline Characteristics

The target-side daemon is part of the target baseline against which ATestFramework's baseline and cleanup verification operate ([`ARCHITECTURE.md`](../ARCHITECTURE.md), Section 4.1). From source ([`amigent-architecture.md`](amigent-architecture.md), Section 4), `amigentd` while running:

- sets `pr_WindowPtr = -1` (suppressing DOS requesters) for its process and `EXEC` children;
- unless started with both `NOTEXT` and `NODEBUG`, installs `SetFunction` patches on 11 `graphics.library`, `layers.library` and `exec.library` vectors, pre-allocates a text pool and a 64 KB debug ring, and claims a public semaphore (patch stubs may remain chained after the daemon exits);
- opens an ARexx port `AMIGENT` if `rexxsyslib.library` opens, and may relay TLS from `PORT+1`;
- enables `SETUP` (`PUT`/`RUN`) or `ALLOWPOKE` (`POKE`) only when started with those flags, and `TLSONLY` changes accepted transports.

Therefore the **startup flags** (`TLSONLY`, `NOTEXT`, `NODEBUG`, `ALLOWPOKE`, `SETUP`, `QUIET`), **hooks state**, **daemon revision and protocol** (documented history: protocol-5/TLS **A** `b00fef0e...` versus protocol-6 **C** `0f1405a1...`), and **how the daemon is started** (if it is launched from a startup script, that is an existing persistent configuration of the target outside ATestFramework's scope to modify, but relevant to record) are baseline characteristics that must be recorded as target profile information. They determine which operations exist (protocol 5 lacks several protocol-6 opcodes), which text and debug capabilities are available (`NOTEXT`/`NODEBUG`), and whether hazardous modes are enabled. All are currently **unknown** for the physical target and not inferable from the source revision.

### 3.7 Host-Side Versus Target-Side Effects, Including Indirect Effects

Every effect must be attributed to the side on which it occurs *and* to any indirect consequence on the other side.

| Class | Meaning | Examples (inspected source) |
| --- | --- | --- |
| **Host-only** | No traffic to the target or any network | `amiga_notes`, `amiga_installs` (reading host JSON). |
| **Host-initiated, target-directed or target-affecting** | Invoked on the host, but sends network traffic to a target address or can change or load the target indirectly | `amiga_machines` (greeting traffic to every saved address); `amiga_find` (LAN sweep); `amiga_viewer` (claims the single screen-client slot); `amiga_power` (host shell command that cuts or cycles power); `amiga_update(apply=True)` (replaces target `C:amigentd`); a connection's first `SYSINFO` (benchmark load on the target, then host `link.json` write). |
| **Target-communicating, target read-only** (source claim) | Wire traffic to `amigentd`; no target file write claimed | `amiga_list`, `amiga_tasks`, `amiga_loaded`, `amiga_screen_text` (under `AMIGENT_READ_ONLY=1`). Even these load the daemon, depend on its baseline, and fall under Section 3.5. |
| **Target-communicating, target-writing or executing** | Writes, deletes, or runs commands on the target | `EXEC`-dependent and write tools (Sections 3.1 and 3.3). |
| **Host network, non-target** | HTTPS to external services | `amiga_aminet_search`, `amiga_aminet_readme`, the PyPI/GitHub update check. |

Host-side persistence (Section 3.4) and host network requests must be distinguished from target traffic when applying the constraint against target-directed network requests; none of these was performed in Stage 1.

---

## 4. Documented vs Source Conflicts and Discrepancies

Passive inspection identified the following conflicts between AmiGent's documentation and its `1.5.0` implementation:

| Conflict / Gap | Documentation Claim | Actual Source Code (`fbbecc78` / `1.5.0`) |
| --- | --- | --- |
| **Apollo daemon naming (`PROTOCOL.md:30-35` vs `daemons.py` / `pyproject.toml`)** | `PROTOCOL.md` states a Vampire uses `bin/amigentd.080` built by vbcc (`CPU 68080`) or `bin/amigentd`, omitting `amigentd.apollo`. | `amigentd.080` is excluded from distributions (`pyproject.toml:56-57`); `daemons.py:55` packages `amigentd.apollo` (`-m68080 -DAMIGENT_APOLLO`) built with ApolloCrossDev GCC 6.5. |
| **Missing `ALLOWPOKE` in CLI summary (`PROTOCOL.md:10`)** | The CLI syntax synopsis at line 10 lists `[PORT <n>] [SETUP] [KEY <file>] [QUIET] [TLSONLY] [NOTEXT] [NODEBUG]` and omits `ALLOWPOKE`. | `amigentd.c:10385-10386` `ReadArgs` template includes `ALLOWPOKE/S` and `EMU68JIT/K` (and `PROTOCOL.md:631` and `GUIDE.md:852` mention `ALLOWPOKE`). |
| **`amiga_listen` and `amiga_machines` missing from tool table (`GUIDE.md:227-291`)** | The tool overview table in `GUIDE.md` lists 95 tools (`amiga_machines` appears only in prose at line 122, and `amiga_listen` is not mentioned in `GUIDE.md`). | `server.py` registers **97** `@mcp.tool()` functions, including `amiga_machines` (`343`) and `amiga_listen` (`4916`). |
| **"Read only" docstrings vs `AMIGENT_READ_ONLY` & `EXEC` (`GUIDE.md`, `server.py`)** | `GUIDE.md` and docstrings label `amiga_status`, `amiga_ppc`, `amiga_graphics`, `amiga_amigus_status`, `amiga_audio_levels`, `amiga_emu68`, `amiga_emu68_card`, `amiga_memory`, `amiga_read_text`, and `amiga_tasks` as "read only" or passive inspection. | Under `AMIGENT_READ_ONLY=1`, **only 6** tools exist (`amiga_list`, `amiga_screen_text`, `amiga_tasks`, `amiga_loaded`, `amiga_notes`, `amiga_installs`). Several doc-labelled "read only" tools (`amiga_ppc`, `amiga_graphics`, `amiga_audio_levels`, `amiga_status`) execute AmigaDOS commands via `EXEC` or write `T:amigent-levels`. |
| **Protocol 5 vs Protocol 6 Apollo opcode map (`channel.py:84-120`)** | `PROTOCOL.md:505` documents only protocol 6 (`AUDIO` = `48`, `LOADED` = `38`). | `channel.py:84-120` supports both protocol 6 (`AUDIO=48`, `PIP=49`, `LOADED=38`, `TASKS=40`) and protocol 5 AmanitaHouse extensions (`AUDIO=38`, `PIP=39`, `LOADED=40`, `TASKS=41`) gated by `SYSINFO` capability flags. |
