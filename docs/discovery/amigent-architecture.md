# AmiGent Architectural Findings (Stage 1 Passive Inspection)

> **Epistemic basis:** All findings below are **Documented**: they are derived from passive inspection of one AmiGent source revision, the local `amigent` repository at commit `fbbecc78e4ae7135fa6b0e29eaff56dd77646642` (`v1.5.0-132-gfbbecc7`, `__version__ = "1.5.0"`), and from AmiGent's own documentation. They describe what that source defines, not what is installed or running:
> - The uninspected WSL2 MCP runtime may differ from this source revision (**Exposed**: `unverified`).
> - The installed `amigentd` on the physical ApolloOS target is **unverified** (revision, protocol, startup flags and hooks are unknown; **Observed**: `untested`).
> - Statements about the target-side daemon (Section 4) are **source-defined behaviours of the daemon source at this commit**; they become target baseline facts only after the installed daemon is identified.
> - Source paths and line numbers cited here refer to the AmiGent repository, not to ATestFramework.

---

## 1. Overall Host-to-Target Topology

AmiGent separates host-side orchestration/tooling (Python `>=3.10`) from target-side execution (`amigentd`, native m68k/68080 C/assembly daemon), plus optional auxiliary out-of-band transports for emulators, classic PiStorm Linux hosts, serial cables, and external HTTP services:

```text
+-----------------------------------------------------------------------------+
|                                HOST SYSTEM                                  |
|                                                                             |
|  MCP Client ----> amigent-server (src/amigent/server.py, FastMCP stdio)     |
|  Browser -------> amigent-viewer (127.0.0.1:6810) / amigent-fleet (:6820)   |
|  Operator CLI --> amigent-setup / amigent-doctor / amigent-serial           |
|                                                                             |
|  Host State & Arbitration:                                                  |
|   - <config>/amigas.json, key-<id>, tls-<id>.pem, link.json, uptime.json    |
|   - <config>/journal/*.jsonl, notes/*.json, installs/*.json, states/*.json  |
|   - <temp>/amigent-<hash>.lock & .screen (cross-process serialisation)      |
+--------+--------------------+---------------------+-------------------------+
         |                    |                     |
         | TCP 6802 (TLS) /   | TCP 6800 (plain,    | Out-of-band host links:
         | TCP 6801 (plain)   | legacy fallback)    | - WinUAE GDB (plain TCP)
         |                    |                     | - PiStorm SSH (BatchMode)
         v                    v                     | - USB Serial (921600 8N1)
+-----------------------------+---------------------+ - PyPI/GitHub/Aminet HTTPS
|                    AMIGA / APOLLOOS TARGET        | - AMIGENT_POWER_CMD shell
|                                                   |
|  C:amigentd (or amigentd.apollo on ApolloOS)      |
|   - 1 Screen Client (shared global frame/input)   |
|   - Up to 4 Command Channels (per-channel process)|
|   - Optional AmiSSL 5 TLS relay -> 127.0.0.1:6801 |
|   - Optional ARexx port AMIGENT (rexxsyslib.lib)  |
|   - Optional global hooks (11 SetFunction LVOs)   |
|   - Aux tools: amigent-monitor, amigent-status,   |
|     amigent-apollo-probe, amigent-levels, scripts |
+---------------------------------------------------+
```

---

## 2. Host-Side Components and Session Model

### 2.1 Entry Points (`pyproject.toml:34-40`)

- **`amigent-server` (`amigent.server:main`):** Stdio MCP server built on `mcp.server.fastmcp.FastMCP`. Registers **97 `@mcp.tool()` functions** (`server.py:343-4917`) and **zero** MCP resources, resource templates, or prompts (`server.py:4854-4862`) *in source*. Under `AMIGENT_READ_ONLY=1`, only **6** tools are registered and executable *in source*; actual runtime exposure is unverified.
- **`amigent-viewer` (`amigent.viewer:main`):** Local browser remote-desktop server (`127.0.0.1:6810` by default) with screen tile streaming, pointer/keyboard control, file upload/download, clipboard sync, connection metrics, and Apollo audio "Hear".
- **`amigent-fleet` (`amigent.fleet:main`):** Multi-machine management (`--add`, `--rename`, `--default`, `--address`, `--list`, `--remove`, `--pi`) and fleet web overview (`127.0.0.1:6820`).
- **`amigent-setup` (`amigent.setup:main`), `amigent-doctor`, `amigent-serial`:** Target provisioning/updates (via `SETUP` mode or `--update`), environment diagnostics, and standalone Emu68 USB-serial recording.

### 2.2 Multi-Machine Session Isolation and Locking (`sessions.py`, `locks.py`, `roster.py`)

- **Target resolution (`server.py:296-336`, `sessions.py:130-152`):** Five tools are untargeted (`amiga_everywhere`, `amiga_machines`, `amiga_aminet_search`, `amiga_aminet_readme`, `amiga_update`). The remaining **92** tools receive an injected keyword-only parameter `machine: str = ""` resolving in order: explicit `machine` -> `AMIGENT_HOST` -> saved default in `amigas.json` -> sole registered machine. Calls run in worker threads (`asyncio.to_thread`) bound via `ContextVar` `amigent_machine` (`sessions.py:88-115`), with per-machine `threading.RLock` (`session.calls`).
- **Cross-process file locks (`locks.py:74-80`, `server.py:366-374`):** Separate exclusive locks serialise command-channel calls (`amigent-<hash>.lock`) and screen-connection calls (`amigent-<hash>.lock.screen`), plus dedicated roster (`amigent-roster-<hash>.lock`, `roster.py:46-47`) and uptime (`amigent-uptime.lock`, `server.py:455`) locks. Having separate command and screen locks allows `amigent-viewer` and command tools to coexist without corrupting sockets, though two MCP processes or an MCP server + CLI sharing a machine still contend on the same lock.

---

## 3. Host-to-Target Transports and Protocols

### 3.1 Primary `amigentd` Transport (`amigentd.py`, `channel.py`, `tls.py`, `docs/PROTOCOL.md`)

`amigentd` multiplexes two logical roles on one listening port (`6801` plain, `6802` TLS when AmiSSL 5 + `S:amigent-tls.pem` are present):

1. **Greeting and authentication (`PROTOCOL.md:77-101`, `channel.py:384-404`, `amigentd.py:166-201`):** Every connection receives an 8-byte hello `AMGT` + `u16 protocol` (`1..6`) + `u16 flags` (`1`: key required, `2`: AmiSSL open, `4`: `TLSONLY` active). If `flags & 1`, the client must send `CMD_AUTH` (`17`) with the key (constant-time comparison in `amigentd`, 1 s penalty pause then disconnect on failure).
2. **Command Channel (`channel.py:356-967`, `PROTOCOL.md:455-511`):** Sending `CMD_CHANNEL` (`20`) transitions the connection into a dedicated AmigaDOS worker process on the target (`MAX 4` simultaneous channels; a fifth evicts the longest-idle channel, or fails with status `1` if all four are busy). Requests use a 10-byte big-endian header (`cmd`, `arg`, `x`, `y`, `w`, `h`) plus payload; replies start with `u8 status` (`0` ok, `1` error with `u16 len` + Latin-1 message ending in `[DOS_ERR]` since 1.3.0, `2` timeout). Commands `EXEC`, `READ`, `WRITE`, `DIR`, `STAT`, `DELETE`, `RENAME`, `MAKEDIR`, `CHECKSUM`, `SYSINFO`, `VOLUMES`, `TEXT`, `WAIT`, `COMPRESS`, `TREE`, `DEBUGLOG`, `NOTE`, `LOADED`, `PEEK`, `TASKS`, `TASKCTL`, `POKE`, `TRACE`, `LOCKS`, `CPU`, `DRAG`, `QUIET`, `EMU68`/`AUDIO` run here, supporting up to 16 pipelined requests (`perform()`, `channel.py:137, 522-561`).
3. **Screen Client (`amigentd.py:129-201`, `PROTOCOL.md:54-75`):** Any command other than `AUTH`/`CHANNEL` claims the single global screen-client slot, immediately disconnecting any previous screen client and releasing its held mouse buttons. Handles `INFO`, `FRAME` (RGB332 64×64 tiles, planar bitplanes, chunky format 2, row-XOR, scroll-delta, optional raw deflate), `FRAME_RGB` (24-bit up to `512×512`), `SCREENS`, `SCREEN_FRONT`, `UITREE`, `MENUS`, `MOVE`, `MOVE_REL`, `BUTTON`, `RAWKEY`, `CHAR`, `PAUSE`, and `SETUP`-only `PUT`/`RUN`/`SETUP_END`. Input commands arriving mid-frame execute between tiles (`PROTOCOL.md:314-319`).
4. **TLS Relay and Pinning (`tls.py:31-265`, `PROTOCOL.md:840-873`):** Certificates are self-signed P-256 EC certs stored in `S:amigent-tls.pem` and pinned locally in `tls-<id>.pem`. `amigentd` polls `S:amigent-tls.pem` every 10 s and relays TLS connections on `PORT+1` (`6802`) locally to `127.0.0.1:PORT` (`6801`). If `TLSONLY` is active, remote non-loopback plain dials receive the 8-byte hello (with flag `4`) and are closed.
5. **Adaptive Deflate Compression (`channel.py:410-500`, `pack.py`, `amigentd.c:4584-4599`):** From protocol 5, the first `SYSINFO` per daemon boot synchronously runs `measure_pack()` to report `deflate_fast`, `deflate_best`, and `inflate` speeds (KB/s). `AmigaChannel.connect()` on protocol >= 5 automatically calls `self.sysinfo()` if the host's compression policy is unknown (`channel.py:414-415`) and persists measured link throughput to host `link.json`.

### 3.2 Legacy `amigactld` Fallback (`channel.py:919-943`, `amigactl.py`)

If `AmigaChannel.connect()` fails on `amigentd` (for reasons other than bad/missing key, `RegistryError`, `AMIGENT_REQUIRE_TLS=1`, or `AMIGENT_READ_ONLY=1`), `Commands.connect()` automatically attempts plaintext TCP port `6800` (`AmigaCtl`). `amigactld` supports basic file operations, `EXEC`, `VOLUMES`, and `CHECKSUM`, but lacks `SYSINFO`, `TEXT`, `WAIT`, `LOADED`, `PEEK`, `TASKS`, `LOCKS`, `CPU`, `DRAG`, `TRACE`, `POKE`, `AUDIO`, `EMU68`, TLS, and authentication. This automatic transport fallback, together with AmiGent's reconnect-and-repeat (`_with_ctl`, `Amigentd._retry`) and post-drop follow-up behaviour, requires assessment against ATestFramework's communications-loss and taint rules ([`safety-and-mcp-assessment.md`](safety-and-mcp-assessment.md), Section 3.5). Those switches can suppress the `amigactld` fallback; they do **not** disable automatic reconnection on the primary path, and a framework-side halt after an MCP return cannot undo reconnect/repeat work already performed inside AmiGent.

### 3.3 Out-of-Band Host Transports (Outside `amigentd` / `amigactld`)

| Tool / Component | Mechanism | Target Requirement |
| --- | --- | --- |
| `amiga_emulator` (`gdb.py`, `server.py:2143-2247`) | WinUAE 6.1+ GDB remote stub over plain TCP + local `winuae64.exe` spawn | Emulated target only (WinUAE) |
| `amiga_pistorm` (`pistorm.py`, `server.py:3164-3204`) | System `ssh -o BatchMode=yes` to Raspberry Pi Linux host | Classic Linux PiStorm only (not Emu68) |
| `amiga_serial_log` (`serial_log.py`, `server.py:3817-3879`) | Host USB-TTL serial (`pyserial`, 921600 baud 8N1) for `"start"`/`"stop"`/`"show"`, plus `amigentd` `WRITE`+`EXEC` for `"narrow"`/`"wide"` | Emu68 Pi debug pin + USB serial adapter |
| `amiga_power` (`power.py`, `server.py:3141-3161`) | Arbitrary host shell command (`AMIGENT_POWER_CMD`) | Configured smart plug / external power switch |
| `amiga_aminet_*`, `amiga_update` | Host HTTPS to Aminet, PyPI, and GitHub Releases | Host internet access |

---

## 4. Target-Side Daemon Architecture (`amigentd`) and System Footprint

Inspection of `src/native/amiga/daemon/amigentd.c` and `docs/PROTOCOL.md` reveals significant target-side state installed by `amigentd` whenever running (even before MCP tools act). These are **baseline characteristics of the target**: the hooks, flags and revision of the installed daemon determine which operations exist and what the target's baseline looks like, and none of them is known for the physical target (see [`safety-and-mcp-assessment.md`](safety-and-mcp-assessment.md), Section 3.6). Behaviours below are those of the inspected source, not of an installed daemon:

1. **Requester suppression (`amigentd.c:10424, 10546`):** `amigentd` sets `pr_WindowPtr = -1` on its process and spawned `EXEC` sub-processes, suppressing AmigaDOS "Insert volume..." requesters (`PROTOCOL.md:522-525`).
2. **Global LVO patching (`amigentd.c:6276-6335`, `PROTOCOL.md:800-813`):** Unless started with `NOTEXT` and `NODEBUG`, `hooks_start()` claims an exec public semaphore (`amigent hooks 1`), pre-allocates `tx_pool` (`256..4096` text records) and a `64 KB` debug ring buffer, and calls `SetFunction` on **11 vectors**:
   - `graphics.library`: `Text`, `RectFill`, `EraseRect`, `SetRast`, `ScrollRaster`, `ScrollRasterBF`, `ClipBlit`, `BltBitMapRastPort`, `FreeBitMap`
   - `layers.library`: `DeleteLayer`
   - `exec.library`: `RawPutChar`
   Patch stubs stay permanently chained in memory even after `amigentd` exits if another program subsequently patches the same LVO, so a successor daemon can reattach via the semaphore.
3. **ARexx control port (`PROTOCOL.md:875-933`):** If `rexxsyslib.library` opens, `amigentd` opens public port `AMIGENT` (or `AMIGENT.<port>`) supporting `STATUS`, `CLIENTS`, `VERSION`, `PAUSE`, `RESUME`, `ACTIVATEWINDOW`, `TYPE`, `KEY`, `BUSY`, `HELP`, and `QUIT`.
4. **Global screen pause (`PROTOCOL.md:142-153`):** `PAUSE` (`opcode 19`) suspends all screen reads globally across every client until cancelled or expired (`max 65535 s`).
5. **Conditional privileged modes (`amigentd.c:10298-10396`):** `SETUP` enables `PUT` (`opcode 8`) and `RUN` (`opcode 9`) directly on the screen socket; `ALLOWPOKE` enables `POKE` (`opcode 42`) into Exec-managed RAM. `TLSONLY` blocks non-loopback plain connections.
6. **External helper sub-modes (`amigentd.c:10391-10400`):** Invoking `amigentd FOLLOW <pipe> TO <file>` or `amigentd EMU68JIT <spec>` runs bounded CLI helpers rather than starting a second daemon.
7. **Target filesystem scripts (`src/amigent/amiga/`):** `amigent-repair` checks `C:`, `S:`, and `S:User-Startup`, runs `SYS:amigent/repair.d/*.repair`, and opens a `RequestChoice` dialog; `amigent-scan` writes `RAM:amigent-inventory.txt`, `RAM:amigent-scan.script`, and `RAM:amigent-scan.done`; `amigent-update.rexx` swaps `C:amigentd.new` via ARexx `QUIT` and records status to `T:amigent-update.done`.

---

## 5. ApolloOS and 68080 Specific Design and Divergences

| Area | Source Evidence | Behaviour and Divergences from Classic Amiga / PiStorm |
| --- | --- | --- |
| **OS and CPU detection** | `src/native/amiga/apollo/apollo_detect.c`, `amigentd.c:4560-4582` | `apollo_os_here()` checks `SysBase->LibNode.lib_Version >= 51` and `AttnFlags & AFF_68080` (`1 << 10`). `amigentd.apollo` reports `cpu=68080`, `os=ApolloOS\|AmigaOS`, `board`, `board_name`, `audio=1`, `trace=0`, `emu68=0` in `SYSINFO`. |
| **Packaged binaries & guardrails** | `daemons.py:50-179, 108-137`, `Makefile.apollo`, `pyproject.toml:56-57` | `amigentd.apollo` (`1.5.0`, `-m68080 -DAMIGENT_APOLLO`, `132,140 B`, SHA-256 `0f1405a1...`), `amigent-apollo-probe` (`-m68000`, `3,108 B`), and `amigent-monitor.apollo` (`-m68080`, `22,804 B`) are packaged. `amigentd.080` is excluded from distributions (`EXPERIMENTAL`). `daemons.py` guards against downgrading an installed Apollo daemon to classic `amigentd`. |
| **Guarded Apollo MMIO windows** | `apollo_mmio.c`, `amigentd.c:7334-7340` | Both `PEEK` and `POKE` check `apollo_mmio_hit(at, n)` and refuse reads/writes touching SAGA (`$DFF1E6..$DFF258`), PIP (`$DFF3B0..$DFF3E4`), VREG (`$DFF3EA..$DFF3FE`), and ARNE (`$DFF400..$DFF500`) ranges where even a read can alter hardware state. |
| **Tracepoints disabled** | `amigentd.c:4606-4610, 7566-7570` | `SYSINFO` sets `trace=0`. `TRACE 1` (set) refuses before patching code or `tc_TrapCode`, returning `"tracepoints are not supported on this Apollo build yet"`. `TRACE 2`/`3` remain callable. |
| **Opcode 48 & 49 divergence** | `channel.py:34-36, 84-134, 805-890`, `amigentd.c:8795-8904` | Protocol 6 assigns opcode `48` to `EMU68` on classic/Pi builds, whereas on `amigentd.apollo` opcode `48` is `AUDIO` (`audio=1` in `SYSINFO`; `arne.audio` AHI mix capture/streaming). Protocol 5 draft map used `38` for `AUDIO`. Opcode `49` (`PIP`) is reserved/unimplemented (`pip=0` assumed false unless advertised). |
| **Live V4-SA revision note** | `docs/APOLLO_V4_HARDWARE_ACCEPTANCE_1_5_0.md` (§§0.2, 5.4.1, 8–9) | As of 23 November 2026, V4-SA disk installation was documented as protocol-5/TLS **A** (`b00fef0e...`), while `1.5.0` candidate **C** (`0f1405a1...`) was only RAM-tested for Viewer Hear and reverted. **Actual live daemon version on the physical target remains unverified in Stage 1.** |
