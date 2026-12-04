# Initial Conceptual Capability Inventory (Stage 1 Passive Inspection)

> **Provisional reporting medium notice:** In accordance with [`CAPABILITY-DISCOVERY.md`](../CAPABILITY-DISCOVERY.md) (Section 5) and [`ADR-0009`](../adr/0009-capability-classification-and-staged-discovery.md), Markdown is used here solely as a provisional human-readable Stage 1 reporting medium. This does **not** select ATestFramework's eventual capability inventory file format, schema language, or storage technology.
>
> **Classification discipline (Stage 1 exit state):**
> - **Documented:** Established from passive inspection of `amigent` commit `fbbecc78e4ae7135fa6b0e29eaff56dd77646642` (`v1.5.0-132-gfbbecc7`, `__version__ = "1.5.0"`, 97 tools).
> - **Exposed:** **Verified** only for the six restricted tools against the sibling installed wheel **`amigent==1.4.0`** under the isolated configuration in [`README.md`](README.md) Section 5.2 (`amiga_list`, `amiga_screen_text`, `amiga_tasks`, `amiga_loaded`, `amiga_notes`, `amiga_installs`). All other tools remain **`unverified`**. The sibling install is not `fbbecc78`; table rows below that cite `1.5.0` source registration remain Documented evidence, not 1.4.0 exposure.
> - **Observed:** Stage 1 left every entry **`untested`**. Later Stage 2 physical work (separate from this Stage 1 document’s original scope) established Observed `amiga_baseline`, Observed non-recursive `amiga_list` on `RAM:`, and Observed defaults-only `amiga_screen_text` for the authorised ApolloOS target — see [`amigent-capability-integration.md`](amigent-capability-integration.md), [`stage2-ram-list-closeout.md`](stage2-ram-list-closeout.md), [`stage2-screen-text-closeout.md`](stage2-screen-text-closeout.md), and [`stage2-discovery-review.md`](stage2-discovery-review.md). All other inventory entries remain **`untested`** unless a specific field below says otherwise. Verified operational baseline is **not** claimed.
>
> **Safety-column discipline:** The "`AMIGENT_READ_ONLY=1`" and "Target Write / Exec Risk" columns and every "Safety classification" field record (a) what AmiGent's own source allowlists or claims and (b) hazards deduced from source. They are **not** independently established non-persistent safety verdicts, are not ATestFramework safety classifications under [`ADR-0003`](../adr/0003-ram-confinement-and-non-persistent-scope.md), and must not be used as a substitute for per-operation safety assessment ([`safety-and-mcp-assessment.md`](safety-and-mcp-assessment.md), Section 2.3). Dependencies on the unknown `T:` destination, the unverified installed `amigentd` revision and flags, and communications-loss follow-up behaviour ([`safety-and-mcp-assessment.md`](safety-and-mcp-assessment.md), Sections 3.2, 3.5 and 3.6) apply to every target-communicating entry. Where an entry records a gap or limitation of AmiGent, it is a **discovery finding** (a potential external capability request at most) and not an authorised modification of AmiGent.

---

## 1. Complete AmiGent 1.5.0 MCP Tool Index (97 Registered Tools)

Inspection of `src/amigent/server.py` (lines `343`–`4917`) at `fbbecc78` identifies exactly **97 `@mcp.tool()` functions** in source (**92** targeted tools receiving injected keyword-only `machine: str = ""`, and **5** untargeted tools). Zero MCP resources, resource templates, or prompts are registered in that source. Under `AMIGENT_READ_ONLY=1`, the source registers **only 6 tools** (`READ_ONLY_TOOLS`). The sibling installed wheel `1.4.0` instead contains **79** tool definitions; isolated `tools/list` under read-only mode exposed the same six names ([`README.md`](README.md), Section 5.2). The six-tool surface is AmiGent's allowlist, not an independently established safety boundary, and remains insufficient for ATestFramework's safety-check primitives.

| Capability ID | Tool Name(s) (`server.py` Line) | Target Param | `AMIGENT_READ_ONLY=1` | Wire / Mechanism | Target Write / Exec Risk |
| --- | --- | --- | --- | --- | --- |
| `CAP-DISC-01` | `amiga_machines` (`343`) | Untargeted | No | `tls.greet` / `net.greet` (`6802`/`6801`) | Probe only (`AMGT` hello); no target state change |
| `CAP-DISC-01` | `amiga_find` (`621`) | `machine` | No | Optional `/24` LAN port sweep + `AUTH`/TLS | LAN scan + host `amigas.json` update |
| `CAP-DISC-02` | `amiga_status` (`426`) | `machine` | No | `SYSINFO`, `VOLUMES`, `EXEC`, port probes, PyPI | **Target `EXEC`** (`T:` scratch) + host `uptime.json`/`link.json` |
| `CAP-DISC-03` | `amiga_list` (`2265`) | `machine` | **Yes** (non-recursive only) | `DIR` (single or pipelined `walk`) | Read-only (first connect runs `SYSINFO` + `link.json` on proto `5+`) |
| `CAP-DISC-04` | `amiga_read_text` (`2277`), `amiga_get` (`2312`) | `machine` | No | `READ`, `STAT`, `DIR`, `CHECKSUM` | Read-only on target; `amiga_get` writes host filesystem |
| `CAP-DISC-05` | `amiga_write_text` (`2283`), `amiga_put` (`2290`), `amiga_mkdir` (`2321`), `amiga_move` (`2328`), `amiga_delete` (`2335`) | `machine` | No | `WRITE`, `MAKEDIR`, `RENAME`, `DELETE`, `CHECKSUM` | **Direct target filesystem writes / deletes** |
| `CAP-DISC-06` | `amiga_exec` (`646`) | `machine` | No | `EXEC` | **Arbitrary command execution** + `T:amigentd-exec-*` scratch |
| `CAP-DISC-07` | `amiga_job` (`845`), `amiga_jobs` (`935`), `amiga_job_output` (`966`), `amiga_start` (`663`), `amiga_break` (`707`), `amiga_follow` (`3557`) | `machine` | No | `WRITE` (`RAM:amigent-job-*`), `EXEC` (`Run`/`Execute`/`Break`/`Delete`), `PIPE:`, `READ`, `UITREE`, `DEBUGLOG` | **`RAM:` staging + background `EXEC`** (`amiga_start` may inject `esc`/RMB via `_clear_hold()`; `amiga_follow` reads `DEBUGLOG`/files) |
| `CAP-DISC-08` | `amiga_run` (`3931`), `amiga_create_project` (`1892`), `amiga_build` (`1955`) | `machine` | No | `WRITE`/`PUT` (`RAM:amigent-run` or project dir), `EXEC` (`Protect`, `vbcc`, binary), `DEBUGLOG`, `UITREE` | **Target writes + arbitrary native execution** |
| `CAP-DISC-09` | `amiga_loaded` (`997`) | `machine` | **Yes** | `LOADED` (`38` on proto `6`, `40` on proto `5`) | Read-only Exec list traversal (`Forbid`) |
| `CAP-DISC-09` | `amiga_tasks` (`1107`) | `machine` | **Yes** (skips PPC `EXEC`) | `TASKS` (`40` on proto `6`, `41` on proto `5`); unrestricted also runs WarpOS `EXEC` | Read-only under `READ_ONLY=1`; **`EXEC` in unrestricted mode** |
| `CAP-DISC-09` | `amiga_where` (`1011`), `amiga_memory` (`1024`), `amiga_wait_task` (`1221`), `amiga_locks` (`1487`), `amiga_cpu` (`1500`), `amiga_state` (`1820`), `amiga_gurus` (`2027`), `amiga_debug_log` (`3502`) | `machine` | No | `LOADED`, `PEEK`, `TASKS`, `LOCKS`, `CPU`, `SYSINFO`, `READ`, `DEBUGLOG` | Read-only memory/task inspection (`amiga_cpu` boosts priority to 30; `amiga_state` writes host JSON) |
| `CAP-DISC-09` | `amiga_task` (`1147`) | `machine` | No | `TASKS`, `PEEK`, `TASKCTL` | Read-only with `stack=N` only; **mutates task priority/signals if given** |
| `CAP-DISC-10` | `amiga_screen_text` (`3222`) | `machine` | **Yes** | `TEXT` (`32`) | Read-only hooked text log (depends on `SetFunction` hooks) |
| `CAP-DISC-10` | `amiga_screens` (`2622`), `amiga_screen_front` (`2648`), `amiga_wait_text` (`3310`), `amiga_pause_screen` (`2595`), `amiga_quiet_monitor` (`1727`) | `machine` | No | `SCREENS`, `SCREEN_FRONT`, `WAIT`, `PAUSE`, `QUIET` | Screen switching / global pause / monitor suppression |
| `CAP-DISC-11` | `amiga_screenshot` (`2380`), `amiga_screenshot_color` (`2560`), `amiga_screen_diff` (`1851`), `amiga_wait_change` (`2574`) | `machine` | No | `FRAME`, `FRAME_RGB`, `SCREEN_FRONT(arg=1)`, `SCREENS` | Read-only screen pixel capture (`Amigentd` screen socket takeover; `screen_diff` writes host PNG) |
| `CAP-DISC-12` | `amiga_ui_tree` (`2683`), `amiga_menus` (`2871`), `amiga_ui_click` (`2825`), `amiga_click_text` (`3242`), `amiga_menu_select` (`2883`), `amiga_click` (`2926`), `amiga_mouse_move` (`2940`), `amiga_mouse_relative` (`2658`), `amiga_button` (`2947`), `amiga_drag` (`2965`), `amiga_drag_measure` (`1740`), `amiga_type` (`3031`), `amiga_key` (`3062`), `amiga_do` (`3430`), `amiga_wait_window` (`3297`), `amiga_software_failure` (`2760`), `amiga_clipboard` (`4036`) | `machine` | No | Screen socket (`UITREE`, `MENUS`, `MOVE`, `BUTTON`, `RAWKEY`, `CHAR`), `WAIT`, `DRAG`, `CLIPS:` `READ`/`WRITE` | **UI input injection** (`amiga_key` can send `ColdReboot` chord; `clipboard(text=...)` writes `CLIPS:0`) |
| `CAP-DISC-13` | `amiga_rexx_ports` (`777`), `amiga_arexx` (`750`) | `machine` | No | `WRITE` (`RAM:amigent.rexx`) + `EXEC` (`rx`) | **`RAM:` script write + ARexx execution** |
| `CAP-DISC-14` | `amiga_listen` (`4916`), `amiga_amigus_status` (`1255`), `amiga_audio_levels` (`1352`), `amiga_graphics` (`1398`), `amiga_screen_modes` (`1420`), `amiga_ppc` (`1274`) | `machine` | No | `AUDIO` (`48`), `PEEK`, `EXEC`, `DIR`, `READ`/`WRITE` | `amiga_listen`/`amigus_status` read-only; `audio_levels`/`graphics`/`ppc` run **`EXEC`** (`T:amigent-levels`); `screen_modes` edits **`DEVS:Picasso96Settings`** |
| `CAP-DISC-15` | `amiga_notes` (`4056`), `amiga_installs` (`4458`) | `machine` | **Yes** | Local host JSON files only | Zero target contact |
| `CAP-DISC-15` | `amiga_note` (`4076`), `amiga_inventory` (`2343`), `amiga_link` (`3475`), `amiga_viewer` (`3090`), `amiga_update` (`4598`), `amiga_aminet_search` (`4471`), `amiga_aminet_readme` (`4483`) | Mixed (`amiga_update`, `aminet_*` untargeted) | No | Host JSON, `EXEC` (`amigent-scan`), `RAM:`, local HTTP/WS viewer, PyPI/GitHub/Aminet HTTPS, `pipx` | Host-side updates/persistence (`inventory` runs long `EXEC` + `RAM:`; `link` may run `sysinfo()`; `viewer` opens screen socket) |
| `CAP-DISC-16` | `amiga_install_begin` (`4174`), `amiga_install_end` (`4341`), `amiga_install_undo` (`4400`), `amiga_aminet_install` (`4500`), `amiga_memory_write` (`1771`), `amiga_trace` (`1786`), `amiga_hrtmon` (`3070`), `amiga_restart` (`3106`), `amiga_power` (`3141`), `amiga_everywhere` (`2006`), `amiga_emulator` (`2143`), `amiga_pistorm` (`3164`), `amiga_emu68` (`1571`), `amiga_emu68_jit` (`1593`), `amiga_emu68_card` (`4672`), `amiga_emu68_option` (`4691`), `amiga_emu68_kickstart` (`4720`), `amiga_emu68_undo` (`4744`), `amiga_emu68_update` (`4770`), `amiga_pi_network` (`3758`), `amiga_serial_log` (`3817`) | Mixed (`amiga_everywhere` untargeted) | No | Persistent storage writes, `POKE`, `TRACE`, `Reboot`, `POWER_CMD`, WinUAE GDB, SSH, USB serial, Emu68 `MOVEC` | **Persistent modifications, memory/hardware hazards, or non-Apollo platforms** |

---

## 2. Thirteen-Field Conceptual Capability Inventory

Every record below populates all thirteen conceptual fields defined in [`CAPABILITY-DISCOVERY.md`](../CAPABILITY-DISCOVERY.md) (Section 5). Fields `4` (`Exposed`), `8` (`Observed`), `9` (`Resource implications` — empirical part), `10` (`Error and timeout behaviour` — empirical part), and `11` (`Supporting evidence references` — live captures) explicitly distinguish verified static source evidence from unverified/untested runtime states.

### `CAP-DISC-01` — Saved Target Registry & Reachability Probing

1. **Stable capability identifier:** `CAP-DISC-01`
2. **Description:** Enumerate saved Amiga targets with stable IDs, names, addresses, and TLS/plain reachability (`amiga_machines`), or locate/update a saved machine's network address (`amiga_find`).
3. **Documentation and source references (Documented):** `src/amigent/server.py:343-364, 621-644`; `src/amigent/machines.py:31-131`; `src/amigent/roster.py`; `src/amigent/tls.py:178-189`; `src/amigent/net.py:20-29`; `docs/GUIDE.md:122, 152-165, 886-887`.
4. **Exposed interface and schema:** **Exposed: `unverified`** (absent from the restricted six-tool `tools/list` of sibling `1.4.0`; see [`README.md`](README.md) Section 5.2). *Documented Python signatures:* `amiga_machines() -> str` (untargeted); `amiga_find(address: str = "", *, machine: str = "") -> str`. Blocked under `AMIGENT_READ_ONLY=1`.
5. **Target environment:** Cross-cutting target daemon availability (independent of whether Workbench is running once `amigentd` has started).
6. **Preconditions:** Host `<config>/amigas.json` populated; for `amiga_machines` under `AMIGENT_REQUIRE_TLS=1`, pinned `tls-<id>.pem` required; `amiga_find("")` requires `AMIGENT_REQUIRE_TLS` off to sweep local `/24`.
7. **Safety classification:** `amiga_machines` is network-greeting only (reads 8-byte `AMGT` hello on `6802` TLS or `6801` plain, no credentials sent, no target writes). `amiga_find()` without `address` sends `/24` LAN scans and `AUTH` keys (blocked by `AMIGENT_REQUIRE_TLS=1`) and mutates host `amigas.json`.
8. **Observed behaviour:** **Observed: `untested`** (no target or daemon contacted in Stage 1).
9. **Resource implications:** *Documented:* Spawns up to 16 threads (`amiga_machines`) or 64 threads for `/24` sweep (`machines.scan()`); `2 s` connect/read timeout per saved machine. *Observed:* `untested`.
10. **Error and timeout behaviour:** *Documented:* Missing/conflicting pins or duplicate addresses mark `online: false` with `conflicts` listed (`server.py:353-362`). Damaged `amigas.json` raises `RegistryError`. *Observed:* `untested`.
11. **Supporting evidence references:** Stage 1 static inspection of `server.py:343-364` and `test_mcp_safety.py:540-568`. Live evidence: none (`untested`).
12. **Limitations and unresolved matters:** `amiga_machines` is excluded by `AMIGENT_READ_ONLY=1` (`test_mcp_safety.py:53`); `amiga_machines` is omitted from the `GUIDE.md` tool summary table.
13. **Relevant version and configuration information:** Inspected against `amigent` `1.5.0` (`fbbecc78`); live target daemon/OS unknown (`untested`).

### `CAP-DISC-02` — Passive System Telemetry & Environment Identity (`amiga_status` vs Protocol `SYSINFO`/`VOLUMES`)

1. **Stable capability identifier:** `CAP-DISC-02`
2. **Description:** Query target memory pools, OS/Exec/Kickstart/bsdsocket/graphics versions, CPU/AttnFlags, ApolloOS/board identifiers, mounted volumes, uptime, last Guru alert, and active daemon capabilities.
3. **Documentation and source references (Documented):** `src/amigent/server.py:426-558`; `src/amigent/channel.py:665-703`; `src/native/amiga/daemon/amigentd.c:4523-4626`; `src/native/amiga/apollo/apollo_detect.c`; `docs/PROTOCOL.md:550-594`; `docs/GUIDE.md:253`.
4. **Exposed interface and schema:** **Exposed: `unverified`**. *Documented Python signature:* `amiga_status(*, machine: str = "") -> str`. Blocked under `AMIGENT_READ_ONLY=1`. No standalone MCP tool exposes `SYSINFO` or `VOLUMES` independently.
5. **Target environment:** Cross-cutting OS / `amigentd` service (independent of Workbench); `ports` and `tasks` fields in `SYSINFO` reflect active OS processes/ports.
6. **Preconditions:** Authenticated `amigentd` command channel (`amigactld` lacks `SYSINFO` and throws `AttributeError` / degraded facts).
7. **Safety classification:** **`amiga_status` is UNSAFE for pure read-only Stage 2** because it executes target commands via `EXEC` (`Version`, `CPU`, `Version FILE`, `List >NIL:`, `Search >NIL: S:User-Startup`), writing/deleting `T:amigentd-exec-*` (`amigentd.c:4862`), runs TCP port probes if `AMIGENT_REQUIRE_TLS` is off (`others.scan()`), spawns a PyPI HTTPS check unless `AMIGENT_NO_UPDATE_CHECK=1`, and writes host `uptime.json`/`link.json`. Wire `SYSINFO` and `VOLUMES` themselves perform no filesystem writes (`SYSINFO` runs synchronous `measure_pack()` CPU micro-benchmark once per daemon boot, `amigentd.c:4584-4599`).
8. **Observed behaviour:** **Observed: `untested`**.
9. **Resource implications:** *Documented:* First `SYSINFO` per daemon boot measures `deflate_fast`, `deflate_best`, and `inflate`; `amiga_status` runs multiple sequential `EXEC` commands on initial session call (`_system_facts()`). *Observed:* `untested`.
10. **Error and timeout behaviour:** *Documented:* On failure, appends local USB serial log tail if recorded (`server.py:438-442`); protocol errors raise `AmigaError`. *Observed:* `untested`.
11. **Supporting evidence references:** Stage 1 static inspection of `server.py:426-558`, `amigentd.c:4523-4626`, `others.py:94-121`. Live evidence: none (`untested`).
12. **Limitations and unresolved matters:** Critical Phase 2 gap: ATestFramework needs safe `SYSINFO` and `VOLUMES` telemetry (including `T:` assignment verification) without triggering `EXEC`, port scans, or PyPI requests.
13. **Relevant version and configuration information:** `amigent` `1.5.0` (`fbbecc78`); Apollo-specific `SYSINFO` keys (`os=ApolloOS`, `board`, `board_name`, `audio=1`, `trace=0`) exist only in `amigentd.apollo` (`AMIGENT_APOLLO`).

### `CAP-DISC-03` — Directory Listing & Stat Inspection (`amiga_list`)

1. **Stable capability identifier:** `CAP-DISC-03`
2. **Description:** List entries (type, size, protection bits, datestamp) of an Amiga directory (`VOLUME:path`), non-recursively or recursively.
3. **Documentation and source references (Documented):** `src/amigent/server.py:2265-2275`; `src/amigent/channel.py:565-600`; `docs/PROTOCOL.md:478-479, 543-546`.
4. **Exposed interface and schema:** **Exposed: verified** for sibling `amigent==1.4.0` under [`README.md`](README.md) Section 5.2 (`tools/list` name + inputSchema with `readOnlyHint=true`; `1.4.0` schema has `path`/`recursive` and **no** `machine` parameter). *Documented Python signature (source `1.5.0`):* `amiga_list(path: str, recursive: bool = False, *, machine: str = "") -> str`. **Present in `READ_ONLY_TOOLS`**; `recursive=True` is refused under `AMIGENT_READ_ONLY=1`.
5. **Target environment:** Cross-cutting AmigaDOS / filesystem handlers.
6. **Preconditions:** Authenticated `amigentd` command channel (or `amigactld` in unrestricted mode); valid `VOLUME:path`.
7. **Safety classification:** Target filesystem read-only (`DIR` does not write target files). Note that first `AmigaChannel.connect()` on protocol `5+` sends `SYSINFO` (triggering `measure_pack()` once per boot and updating host `link.json`).
8. **Observed behaviour:** **Observed (restricted):** one authorised non-recursive `amiga_list(path="RAM:", recursive=False)` under `readonly_discovery` on the physical ApolloOS Stage 2 target (protocol-5 daemon). Successful collection; directory entry names retained **local-only**. Does **not** establish RAM: write usability, `T:` assignment, cleanup safety, verified operational baseline, or EXEC readiness. Other paths / recursive listing remain **`untested`**.
9. **Resource implications:** *Documented:* Single-directory `DIR` uses one pipelined request; `recursive=True` pipelines level-by-level `DIR` batches (`walk()`, `channel.py:570-595`). *Observed (RAM: non-recursive):* connect residuals already characterised for this target; listing completed within the contracted operation budget; no automatic recovery actions.
10. **Error and timeout behaviour:** *Documented:* Refuses `recursive=True` locally under `AMIGENT_READ_ONLY=1` (`server.py:2268`); DOS errors return code + `[errno]`. *Observed (framework path):* second list in-session refused; communications-loss path remains as previously characterised for the restricted adapter (no physical loss event in the successful list session).
11. **Supporting evidence references:** `server.py:2265-2275`, `test_mcp_safety.py:804-856`. Live: sanitised close-out [`stage2-ram-list-closeout.md`](stage2-ram-list-closeout.md); operational raw/normalised listing local-only.
12. **Limitations and unresolved matters:** `STAT` and `CHECKSUM` exist on `AmigaChannel` (`channel.py:597-644`) but have no dedicated MCP tool (`STAT` is used indirectly via `amiga_get` / `amiga_clipboard`). Soft links are reported as files (`PROTOCOL.md:545`). Observed RAM: listing does not generalise to other volumes. Separately, the host formal runner completed Simulated (PR #21), isolated FakeAmiga (PR #23), and one physical formal smoke (run `8dcc16da-…`; close-out [`phase3-physical-formal-observation-closeout.md`](phase3-physical-formal-observation-closeout.md)) for `observe_directory_listing` — lifecycle / request association only; **not** an independent RAM: inventory oracle; **not** a verified operational baseline. Do not repeat the smoke merely to refresh evidence.
13. **Relevant version and configuration information:** `amigent` `1.5.0` (`fbbecc78`); physical observation used the dedicated Stage 2 candidate runtime / protocol-5 daemon already retained from baseline (revision still unavailable).

### `CAP-DISC-04` — File Reading & Checksum Retrieval (`amiga_read_text`, `amiga_get`)

1. **Stable capability identifier:** `CAP-DISC-04`
2. **Description:** Read a Latin-1 text file from the target (`amiga_read_text`) or retrieve a file/directory tree to the host filesystem with CRC-32 skip optimisation (`amiga_get`).
3. **Documentation and source references (Documented):** `src/amigent/server.py:2277-2281, 2312-2318`; `src/amigent/files.py`; `src/amigent/channel.py:602-664`; `docs/PROTOCOL.md:476, 483, 530-533, 549`.
4. **Exposed interface and schema:** **Exposed: `unverified`**. *Documented Python signatures:* `amiga_read_text(path: str, *, machine: str = "") -> str`; `amiga_get(amiga_path: str, local_path: str, *, machine: str = "") -> str`. **Both excluded under `AMIGENT_READ_ONLY=1`**.
5. **Target environment:** Cross-cutting AmigaDOS / filesystem handlers.
6. **Preconditions:** Unrestricted server mode; authenticated command channel; readable target path.
7. **Safety classification:** Target-side read-only (`READ`, `STAT`, `DIR`, `CHECKSUM` write nothing on target; `amiga_get` writes `local_path` on the host). Excluded from `AMIGENT_READ_ONLY=1` to protect target file confidentiality (`GUIDE.md:903`). Requires operator authorisation outside `AMIGENT_READ_ONLY=1` before use in Stage 2/3.
8. **Observed behaviour:** **Observed: `untested`**.
9. **Resource implications:** *Documented:* `READ` supports offset resume (`arg=1`, `readfrom=1`) and optional deflate compression (`COMPRESS`); `CHECKSUM` reads at `~50 KB/s` budget on 68000 (`CRC_RATE`). `amiga_read_text` decodes entire file as `iso-8859-1` into MCP text response. *Observed:* `untested`.
10. **Error and timeout behaviour:** *Documented:* Open-for-writing error (`[202]`) reports AmigaDOS lock hint (`channel.py:235-237`). Mid-stream read error after size header closes the command channel (`PROTOCOL.md:530-533`). *Observed:* `untested`.
11. **Supporting evidence references:** `server.py:2277-2318`, `channel.py:234-247, 602-664`. Live evidence: none (`untested`).
12. **Limitations and unresolved matters:** Absence from `READ_ONLY_TOOLS` blocks automated read-only inspection of `T:` assignment (`S:Startup-Sequence` / `S:User-Startup`) or evidence files under `AMIGENT_READ_ONLY=1`.
13. **Relevant version and configuration information:** `amigent` `1.5.0` (`fbbecc78`).

### `CAP-DISC-05` — Volatile File Staging, Creation & Deletion (`amiga_write_text`, `amiga_put`, `amiga_mkdir`, `amiga_move`, `amiga_delete`)

1. **Stable capability identifier:** `CAP-DISC-05`
2. **Description:** Write text or binary files/trees to the target, create nested directories, rename/move within a volume, or delete files/empty directories.
3. **Documentation and source references (Documented):** `src/amigent/server.py:2283-2340`; `src/amigent/files.py`; `src/amigent/channel.py:611-640`; `docs/PROTOCOL.md:477-482, 534-548`.
4. **Exposed interface and schema:** **Exposed: `unverified`**. *Documented Python signatures:* `amiga_write_text(path: str, text: str, *, machine: str = "") -> str`; `amiga_put(local_path: str, amiga_path: str, *, machine: str = "") -> str`; `amiga_mkdir(path: str, *, machine: str = "") -> str`; `amiga_move(source: str, dest: str, *, machine: str = "") -> str`; `amiga_delete(path: str, *, machine: str = "") -> str`. Excluded under `AMIGENT_READ_ONLY=1`.
5. **Target environment:** Cross-cutting AmigaDOS / filesystem handlers.
6. **Preconditions:** Unrestricted server mode; writable target volume (`RAM:` for ATestFramework Stage 3).
7. **Safety classification:** **Destructive / Write capable (`RAM:` confinement mandatory per `ADR-0003`)**. AmiGent itself imposes **no path confinement** — any volume (`SYS:`, `S:`, `DEVS:`) is writable/deletable if unrestricted mode is used. `amiga_put` triggers `_install_guard()` if an installation record is open (`server.py:2301-2307`). `WRITE` uses temp-file + rename in the destination directory (`PROTOCOL.md:535-538`).
8. **Observed behaviour:** **Observed: `untested`**.
9. **Resource implications:** *Documented:* `amiga_put` skips unchanged files matching size + CRC-32; files `>=512 B` may be deflate-compressed (`PACK_WRITE_MIN`, `channel.py:42, 461-466`). `RAM:` writes consume target Fast/Chip RAM. *Observed:* `untested`.
10. **Error and timeout behaviour:** *Documented:* Refuses overwriting a directory; falls back to in-place overwrite if locked file cannot be deleted/renamed (`PROTOCOL.md:538-542`). `amiga_delete` removes one file or empty directory with no undo (`server.py:2337`). *Observed:* `untested`.
11. **Supporting evidence references:** `server.py:2283-2340`, `PROTOCOL.md:534-548`. Live evidence: none (`untested`).
12. **Limitations and unresolved matters:** Host safety gatekeeper must strictly enforce `RAM:` path prefixes before delegating any write/mkdir/move/delete operation to AmiGent.
13. **Relevant version and configuration information:** `amigent` `1.5.0` (`fbbecc78`).

### `CAP-DISC-06` — Synchronous Short Command Execution (`amiga_exec`)

1. **Stable capability identifier:** `CAP-DISC-06`
2. **Description:** Execute a short AmigaDOS command line synchronously via `SystemTags` and return its return code (`rc`) and captured output.
3. **Documentation and source references (Documented):** `src/amigent/server.py:646-656`; `src/native/amiga/daemon/amigentd.c:4831-4920`; `docs/PROTOCOL.md:475, 513-529`.
4. **Exposed interface and schema:** **Exposed: `unverified`**. *Documented Python signature:* `amiga_exec(command: str, cd: str = "", timeout: float = 30, *, machine: str = "") -> str`. Excluded under `AMIGENT_READ_ONLY=1`.
5. **Target environment:** Cross-cutting AmigaDOS Shell execution (`CLI without Workbench running` or `Workbench`); inherits `Path` from daemon startup environment (`PROTOCOL.md:515-521`).
6. **Preconditions:** Unrestricted server mode; `T:` writable on target.
7. **Safety classification:** **High-impact execution + `T:` scratch write**. Blocks that command channel until completion; rejects `SLOW_COMMAND` regex (`list|search|dir ... ALL`, `server.py:42, 653-654`). Internally `amigentd` creates and removes `T:amigentd-exec-<n>` (`amigentd.c:4862`). Under `ADR-0003`, **`T:` must be confirmed assigned to `RAM:`** before `amiga_exec` can be treated as non-persistent.
8. **Observed behaviour:** **Observed: `untested`**.
9. **Resource implications:** *Documented:* Spawns a temporary AmigaDOS process with `pr_WindowPtr = -1`, holds all stdout/stderr in `T:` until exit, then transfers output in bulk (optionally compressed). *Observed:* `untested`.
10. **Error and timeout behaviour:** *Documented:* On timeout, `amigentd` sends `Ctrl-C` and replies status `2` (`timeout`), though commands ignoring break keep running with output lost (`PROTOCOL.md:526-529`); client treats `TimeoutError` as non-retriable (`server.py:388-391`). *Observed:* `untested`.
11. **Supporting evidence references:** `server.py:646-656`, `amigentd.c:4831-4870`. Live evidence: none (`untested`).
12. **Limitations and unresolved matters:** Cannot stream incremental output or be broken cleanly via `amiga_break`; `T:` target mapping must be verified prior to Stage 3.
13. **Relevant version and configuration information:** `amigent` `1.5.0` (`fbbecc78`).

### `CAP-DISC-07` — Asynchronous Background Job Execution, Process Launch & Log Streaming (`amiga_job`, `amiga_jobs`, `amiga_job_output`, `amiga_start`, `amiga_break`, `amiga_follow`)

1. **Stable capability identifier:** `CAP-DISC-07`
2. **Description:** Execute long or multi-line AmigaDOS commands asynchronously at priority `-5` staged in `RAM:amigent-job-<n>.*`, launch fire-and-forget background programs (`amiga_start`), inspect job status/output, send Ctrl-C/D/E/F breaks, or continuously tail debug/file logs to the host (`amiga_follow`).
3. **Documentation and source references (Documented):** `src/amigent/server.py:663-684, 686-748, 785-987, 3557-3600`; `src/amigent/follow.py`; `src/native/amiga/daemon/amigentd.c:10310-10371`; `docs/PROTOCOL.md:726-741`.
4. **Exposed interface and schema:** **Exposed: `unverified`**. *Documented Python signatures:* `amiga_job(command: str, wait: float = 600, *, machine: str = "") -> str`; `amiga_jobs(clear_finished: bool = False, *, machine: str = "") -> str`; `amiga_job_output(job: int, last: int = 4000, *, machine: str = "") -> str`; `amiga_start(command: str, unique: bool = False, *, machine: str = "") -> str`; `amiga_break(command: str = "", signal: str = "C", job: int = 0, *, machine: str = "") -> str`; `amiga_follow(source: str = "debug", local_path: str = "", stop: bool = False, every: float = 1.0, *, machine: str = "") -> str`. All excluded under `AMIGENT_READ_ONLY=1`.
5. **Target environment:** Cross-cutting AmigaDOS; live job output streaming requires `SYSINFO self=` (`1.4.0+`) **and `PIPE:` mounted** (`server.py:821-843`); `amiga_start` also opens the screen socket (`_clear_hold()` and `_window_ids()`).
6. **Preconditions:** Unrestricted server mode; `RAM:` writable; for `amiga_follow`, dedicated command channel slot available (out of 4 max!).
7. **Safety classification:** Stages job files solely in `RAM:amigent-job-<n>.{cmd,lines,script,out,cli,rc,done}` (`server.py:785-790`), plus `EXEC` (`T:` scratch). `amiga_jobs(clear_finished=True)` cleans finished `RAM:amigent-job-*` artefacts. **Caution (`amiga_start`):** calls `_clear_hold()` (`server.py:600-606`), which can send `esc` or release RMB via the screen socket before invoking `Run >NIL:`. `amiga_follow` writes host `<config>/follow/<id>/*.log`.
8. **Observed behaviour:** **Observed: `untested`**.
9. **Resource implications:** *Documented:* Runs jobs at `ChangeTaskPri -5`; when `PIPE:` is available, spawns `amigentd FOLLOW PIPE:... TO RAM:...`; `amiga_follow` consumes **1 of 4** `amigentd` command channels continuously while active (`server.py:3586-3599`). *Observed:* `untested`.
10. **Error and timeout behaviour:** *Documented:* Jobs exceeding `wait` stay running and return job number (`server.py:857-859`). On older daemons / absent `PIPE:`, Shell holds `.out` locked (`[202]`) until exit (`server.py:972-975`). `amiga_follow` continues polling and marks disconnect timestamp in host log (`server.py:3566-3568`). *Observed:* `untested`.
11. **Supporting evidence references:** `server.py:785-987, 3557-3600`, `PROTOCOL.md:726-741`. Live evidence: none (`untested`).
12. **Limitations and unresolved matters:** `PIPE:` availability on ApolloOS needs Stage 2/3 verification; running multiple `amiga_follow` streams could saturate `amigentd`'s 4-channel cap (`PROTOCOL.md:460-462`).
13. **Relevant version and configuration information:** `amigent` `1.5.0` (`fbbecc78`).

### `CAP-DISC-08` — Native Test Executable Staging, Build & Crash-Aware Execution (`amiga_run`, `amiga_create_project`, `amiga_build`)

1. **Stable capability identifier:** `CAP-DISC-08`
2. **Description:** Upload a host-built executable to `RAM:amigent-run` (with FPU/WarpOS pre-checks) and execute it while capturing `rc`, stdout, incremental `DEBUGLOG`, new window titles, crash/Guru analysis, and post-drop `amiga_status` (`amiga_run`); or scaffold and vbcc-compile C test programs on the target (`amiga_create_project`, `amiga_build`).
3. **Documentation and source references (Documented):** `src/amigent/server.py:1880-2003, 3882-4027`; `src/amigent/hunks.py`; `src/amigent/project.py`.
4. **Exposed interface and schema:** **Exposed: `unverified`**. *Documented Python signatures:* `amiga_run(program: str, args: str = "", timeout: float = 60, cd: str = "", check_fpu: bool = True, *, machine: str = "") -> str`; `amiga_create_project(name: str, folder: str = "", kind: str = "shell", cpu: str = "68000", devpack: str = "", *, machine: str = "") -> str`; `amiga_build(folder: str, cpu: str = "", devpack: str = "", fpu: str = "", target: str = "", *, machine: str = "") -> str`. All excluded under `AMIGENT_READ_ONLY=1`.
5. **Target environment:** `CLI without Workbench running` or `Workbench` (requires Intuition/screen socket for `windows_before`/crash window inspection).
6. **Preconditions:** Unrestricted server mode; for `amiga_create_project`/`amiga_build`, `vbcc` + `NDK 3.9` installed on target; for `amiga_run` local uploads, host-compiled m68k/68080 binary (e.g. via ApolloCrossDev) and `RAM:` writable.
7. **Safety classification:** **`amiga_run` confines uploads to `RAM:amigent-run`** (`server.py:3882, 3953-3957`) and adds FPU hunk safety check (`_fpu_check()`). **Caution:** On connection drop (`e.code is None`), `amiga_run` waits 5 s and invokes `amiga_status()` (`server.py:3977-3983`), triggering `EXEC` and `others.scan()` — conflicting with ATestFramework's taint/stop rule (`ADR-0005`, `ADR-0007`)! `amiga_create_project` defaults to `SYS:amigent/projects/<name>` (persistent disk!) unless `folder="RAM:..."` is passed explicitly.
8. **Observed behaviour:** **Observed: `untested`**.
9. **Resource implications:** *Documented:* `_fpu_check` reads up to `1 MB` from target if program path is remote (`server.py:3887`); captures `DEBUGLOG` watermark before/after run. *Observed:* `untested`.
10. **Error and timeout behaviour:** *Documented:* Refuses launching FPU-instruction binaries when target lacks FPU (`check_fpu=True`); detects new crash windows (`Software Failure`, `Guru`, `PowerPC Exception`) via `UITREE`/`TEXT`. *Observed:* `untested`.
11. **Supporting evidence references:** `server.py:1892-2003, 3882-4008`. Live evidence: none (`untested`).
12. **Limitations and unresolved matters:** `amiga_run` auto-reconnecting via `amiga_status()` after a drop conflicts with ATestFramework's operator-verified recovery policy (`ADR-0005`); `check_fpu` targets classic 68k/FPU flags (`_read_fpu`) and its interaction with 68080 `AttnFlags` on ApolloOS needs verification.
13. **Relevant version and configuration information:** `amigent` `1.5.0` (`fbbecc78`).

### `CAP-DISC-09` — Exec Memory, Loaded Modules, Tasks, Locks, CPU & Debug Inspection

1. **Stable capability identifier:** `CAP-DISC-09`
2. **Description:** Inspect loaded libraries/devices/resources/program hunks/residents (`amiga_loaded`), tasks/stacks/signals (`amiga_tasks`, `amiga_task`, `amiga_wait_task`), safe Exec-RAM/ROM memory dumps & 68k disassembly (`amiga_memory`, `amiga_where`), Intuition/Graphics layer locks (`amiga_locks`), sampled CPU load (`amiga_cpu`), leak snapshots (`amiga_state`), Guru logs (`amiga_gurus`), and `RawPutChar` debug ring (`amiga_debug_log`).
3. **Documentation and source references (Documented):** `src/amigent/server.py:989-1252, 1487-1518, 1820-1848, 2027-2066, 3502-3554`; `src/amigent/memory.py`; `src/amigent/probes.py`; `src/amigent/states.py`; `src/amigent/alerts.py`; `src/native/amiga/apollo/apollo_mmio.c`; `docs/PROTOCOL.md:595-680`.
4. **Exposed interface and schema:** **Exposed: verified** for `amiga_loaded` and `amiga_tasks` on sibling `1.4.0` under [`README.md`](README.md) Section 5.2; remaining tools in this capability remain **`unverified`**. *Documented:* Only those two are in `READ_ONLY_TOOLS` (`server.py:94-95`). `amiga_where`, `amiga_memory`, `amiga_task`, `amiga_wait_task`, `amiga_locks`, `amiga_cpu`, `amiga_state`, `amiga_gurus`, and `amiga_debug_log` exist only in unrestricted mode.
5. **Target environment:** Cross-cutting Exec / Intuition / Graphics inspection (`amiga_locks` targets a specific Intuition screen; `amiga_debug_log` depends on `RawPutChar` hook unless `NODEBUG`).
6. **Preconditions:** `amigentd` protocol `>=6` (`1.4.0+`) for `LOADED`, `TASKS`, `PEEK`, `LOCKS`, `CPU`; `1.3.0+` (`protocol >=5`) for `DEBUGLOG`; for `amiga_task(priority=...)`/`signal=...`, unrestricted mutation.
7. **Safety classification (source-conditioned side effects, not summary "safe" verdicts):**
   - **Non-persistent inspection on target (with stated conditions):** `amiga_loaded`; `amiga_tasks` when `AMIGENT_READ_ONLY=1` so `_ppc_task_section` (WarpOS `EXEC`) is omitted; `amiga_where`; `amiga_memory` (capped `<=64 KB`, Exec RAM/ROM only, Apollo MMIO-guarded — **arbitrary memory inspection**, not ordinary telemetry); `amiga_wait_task`; `amiga_locks` (`Forbid` only, no lock taken); `amiga_gurus`; `amiga_debug_log` (buffer read only); `amiga_state` (no target write claimed; writes `<config>/states/*.json` on host). Unrestricted `amiga_tasks` **introduces** the WarpOS `EXEC` path.
   - **Intrusive / mutating:** `amiga_cpu` raises task priority to **30** and silences `amigent-monitor`; `amiga_task` mutates target priority or sends Break signals when `priority`/`signal` are passed. Omitting those parameters leaves stack inspection only; that is a call-parameter condition, not an independent safety verdict.
8. **Observed behaviour:** **Observed: `untested`**.
9. **Resource implications:** *Documented:* `amiga_memory` caps reads at `65,536 B`; `amiga_cpu` runs at priority 30 for `1..60 s`; `amiga_debug_log` reads `64 KB` ring (`DBG_SIZE`); `amiga_memory(..., show="code")` uses host `capstone` (max 68060 mode, falling back to `68040` for `68080`, `server.py:1073-1074`). *Observed:* `untested`.
10. **Error and timeout behaviour:** *Documented:* Apollo `PEEK` touching `$DFF1E6..$DFF500` guarded windows refuses cleanly (`apollo_mmio_hit`); Enforcer/MuForce may log hits if low vectors `<$400` are read (`PROTOCOL.md:598-599`). *Observed:* `untested`.
11. **Supporting evidence references:** `server.py:989-1252, 1487-1518, 1820-1848, 2027-2066, 3502-3554`, `apollo_mmio.c`, `test_mcp_safety.py:779-784`. Live evidence: none (`untested`).
12. **Limitations and unresolved matters:** `amiga_memory`, `amiga_where`, `amiga_locks`, `amiga_gurus`, and `amiga_debug_log` are **unavailable under `AMIGENT_READ_ONLY=1`** despite performing no target modifications; `amiga_state` skips `LOADED`/`TASKS` silently if protocol `<6`; `capstone` has no native `68080` disassembly profile (`server.py:1074`).
13. **Relevant version and configuration information:** `amigent` `1.5.0` (`fbbecc78`). Protocol `>=6` required for most tools (`A` baseline `b00fef0e` is documented as protocol `5` — see [`stage-2-candidates-and-questions.md`](stage-2-candidates-and-questions.md)).

### `CAP-DISC-10` — Screen Enumeration & Hooked Text Extraction

1. **Stable capability identifier:** `CAP-DISC-10`
2. **Description:** Read visible text drawn via `graphics.library/Text` (plus `ClipBlit`/`BltBitMapRastPort` off-screen text since `1.5.0`) per window with screen coordinates (`amiga_screen_text`), enumerate screens (`amiga_screens`), switch front screen (`amiga_screen_front`), wait for text (`amiga_wait_text`), pause background screen reading (`amiga_pause_screen`), or quiet `amigent-monitor` (`amiga_quiet_monitor`).
3. **Documentation and source references (Documented):** `src/amigent/server.py:1727-1737, 2595-2656, 3213-3240, 3310-3317`; `src/amigent/screentext.py`; `src/native/amiga/daemon/amigentd.c:6276-6335`; `docs/PROTOCOL.md:322-352, 753-813`.
4. **Exposed interface and schema:** **Exposed: verified** for `amiga_screen_text` on sibling `1.4.0` under [`README.md`](README.md) Section 5.2; other tools in this capability remain **`unverified`**. *Documented:* Only `amiga_screen_text` is in `READ_ONLY_TOOLS` (`server.py:94-95`). `amiga_screens`, `amiga_screen_front`, `amiga_wait_text`, `amiga_pause_screen`, and `amiga_quiet_monitor` exist only in unrestricted mode.
5. **Target environment:** `Workbench` or graphical Intuition screens (plus CLI/Shell windows drawn on front screen). Requires `amigentd` without `NOTEXT` for `TEXT` and `WAIT` text.
6. **Preconditions:** For `amiga_screen_text`, `amigentd` `1.3.0+` (`TEXT` opcode `32`) without `NOTEXT`; for `amiga_screens` display flags (`0x8000` / `ActiView`), `1.5.0`.
7. **Safety classification (distinguish telemetry vs active graphical effects):** `amiga_screen_text` is hooked-text telemetry (`TEXT`) dependent on daemon text hooks. `amiga_screens` and `amiga_wait_text` are not ordinary passive telemetry alone: `amiga_screens` opens the single screen socket and displaces any active screen client (for example `amigent-viewer`). `amiga_screen_front`, `amiga_pause_screen`, and `amiga_quiet_monitor` change UI/daemon runtime state. Active graphical operations and screen-client takeover are **not** automatically Stage 2 candidates.
8. **Observed behaviour:** **Observed (restricted):** one authorised defaults-only `amiga_screen_text` under `readonly_discovery` on the physical ApolloOS Stage 2 target (protocol-5 daemon). Collection `successful_non_empty`; public counts only (window_header/row/note/char). Screen bodies retained **local-only**. Does **not** establish Workbench/OS/`T:` identity, verified operational baseline, or EXEC readiness. Filtered arguments remain **`untested`**.
9. **Resource implications:** *Documented:* `amiga_screen_text` transfers hundreds of bytes instead of frame tiles; however, `amigentd`'s text capture requires 10 `graphics.library`/`layers.library` `SetFunction` hooks globally active (`hooks_start()`). *Simulated verification:* TEXT opcode 32 rehearsed under Increment 4 isolation. *Observed:* completed inside the contracted operation budget (~0.8 s host op time); no automatic recovery actions.
10. **Error and timeout behaviour:** *Documented:* Windows opened prior to `amigentd` launch are flagged `o` ("old") and may omit pre-existing text until redrawn (`PROTOCOL.md:762-763`). Text drawn via custom pixel routines bypassing `Text()` is invisible to `amiga_screen_text`. *Host path:* unsupported/NOTEXT classified unsuccessful (hold); communications loss → conservative hold; second op refused. *Observed success path:* second screen-text in-session refused; provider verified exited.
11. **Supporting evidence references:** `server.py:2622-2656, 3222-3240`, `PROTOCOL.md:322-352, 753-813`; assessment [`stage2-next-amiga-screen-text-assessment.md`](stage2-next-amiga-screen-text-assessment.md); fixture `physical_screen_text_verify.json` (bodies redacted); sanitised close-out [`stage2-screen-text-closeout.md`](stage2-screen-text-closeout.md). Live screen bodies: local operational evidence only.
12. **Limitations and unresolved matters:** `amiga_screens` is excluded from `AMIGENT_READ_ONLY=1` because it uses the screen socket (even though listing screens makes no state change); `amiga_screen_text` cannot read screens behind the frontmost screen (`server.py:2481`). Observed defaults-only capture does not generalise to filtered find/window/region arguments.
13. **Relevant version and configuration information:** `amigent` `1.5.0` (`fbbecc78`); physical observation used the dedicated Stage 2 candidate runtime / protocol-5 daemon already retained from baseline (revision still unavailable).

### `CAP-DISC-11` — Pixel Screen Capture & Visual Regression

1. **Stable capability identifier:** `CAP-DISC-11`
2. **Description:** Capture whole screens, regions, behind-front screens (`screen=...`), or changed tiles in 256-colour (`amiga_screenshot`), full 24-bit colour region up to `512×512` (`amiga_screenshot_color`), baseline comparison (`amiga_screen_diff`), or pixel-change wait (`amiga_wait_change`).
3. **Documentation and source references (Documented):** `src/amigent/server.py:1851-1878, 2380-2593, 3320-3381`; `src/amigent/amigentd.py:129-500`; `src/amigent/screendiff.py`; `src/amigent/watch.py`; `docs/PROTOCOL.md:155-312, 354-368`.
4. **Exposed interface and schema:** **Exposed: `unverified`**. *Documented Python signatures:* `amiga_screenshot(...)`, `amiga_screenshot_color(...)`, `amiga_screen_diff(...)`, `amiga_wait_change(...)` (all excluded under `AMIGENT_READ_ONLY=1`).
5. **Target environment:** `Workbench` or graphical screens (`CLI without Workbench running` may show only boot/CLI screen if one exists).
6. **Preconditions:** Unrestricted server mode; screen socket connection (`Amigentd`, refused when `AMIGENT_READ_ONLY=1`).
7. **Safety classification:** Read-only on target pixels (`FRAME`/`FRAME_RGB` make no target disk/config writes); takes over the single screen client slot (disconnecting `amigent-viewer`). `amiga_screen_diff("save", ...)` persists PNG baselines on host under `<config>/screens/<id>/`.
8. **Observed behaviour:** **Observed: `untested`**.
9. **Resource implications:** *Documented:* `FRAME` uses 64×64 tile caching/XOR/deflate/planar formats; `FRAME_RGB` allocates `w*h*3` up to `512×512` (`262,144` pixels) on target; `FRAME` also runs background `-1` priority tile polling on non-planar displays (`PROTOCOL.md:190-196`). *Observed:* `untested`.
10. **Error and timeout behaviour:** *Documented:* Returns note instead of image when region unchanged within `120 s` (`SAME_SHOT`) or screen paused (`PAUSE`); returns `0×0` on out-of-memory classic screens (`PROTOCOL.md:42-46`). *Observed:* `untested`.
11. **Supporting evidence references:** `server.py:2380-2593`, `amigentd.py:159-189`, `PROTOCOL.md:155-368`. Live evidence: none (`untested`).
12. **Limitations and unresolved matters:** Unavailable under `AMIGENT_READ_ONLY=1`; `amiga_screenshot` with `text=True` embeds `amiga_screen_text`; SAGA RTG / Apollo pixel format handling via `amigentd.apollo` has not yet been observed in Stage 1/2.
13. **Relevant version and configuration information:** `amigent` `1.5.0` (`fbbecc78`).

### `CAP-DISC-12` — Intuition UI Tree, Menus & Graphical/Input Automation

1. **Stable capability identifier:** `CAP-DISC-12`
2. **Description:** Inspect Intuition windows/gadgets (`amiga_ui_tree`) and active window menus (`amiga_menus`), wait for windows (`amiga_wait_window`), read/dismiss crash requesters (`amiga_software_failure`), inject mouse/keyboard events (`amiga_ui_click`, `amiga_click_text`, `amiga_menu_select`, `amiga_click`, `amiga_mouse_move`, `amiga_mouse_relative`, `amiga_button`, `amiga_drag`, `amiga_drag_measure`, `amiga_type`, `amiga_key`, `amiga_do`), and read/write Amiga clipboard text (`amiga_clipboard`).
3. **Documentation and source references (Documented):** `src/amigent/server.py:1740-1759, 2658-3068, 3242-3471, 4036-4053`; `docs/PROTOCOL.md:370-453, 680-689`.
4. **Exposed interface and schema:** **Exposed: `unverified`**. *Documented:* All 17 tools exist only in unrestricted mode (`amigentd` screen socket + `WAIT`/`DRAG`/`CLIPS:`).
5. **Target environment:** `Workbench` and `Installed applications` (graphical UI; `amiga_type`/`amiga_key` also work in Shell windows).
6. **Preconditions:** Unrestricted mode; Intuition active on front screen; for `amiga_ui_click` / `amiga_menu_select` / `amiga_drag_measure`, target windows/menus must follow standard Intuition structures (not RMBTRAP custom menus or hardware-register mouse games).
7. **Safety classification:**
   - **Read-only inspection:** `amiga_ui_tree`, `amiga_menus`, `amiga_wait_window`, `amiga_software_failure(action="show")`, `amiga_clipboard(text=None)` (though `UITREE` invokes `ScreenToFront` on front screen to detect held Intuition!).
   - **UI/state mutation (Stage 4 + app persistent-write review required):** All click/type/key/drag/menu/dismiss/clipboard-set tools. **`amiga_key('ctrl+lamiga+ramiga')` triggers `ColdReboot()` on protocol `>=1.4.0`** (`PROTOCOL.md:441-443`).
8. **Observed behaviour:** **Observed: `untested`**.
9. **Resource implications:** *Documented:* `amiga_ui_tree(pictures=True)` captures and cuts out composite gadget PNG sheets for unlabelled GadTools/MUI/BOOPSI/ReAction gadgets (`server.py:2726-2735`); `amiga_do` batches up to 50 sequential steps in one MCP call; `amiga_drag_measure` elevates drag priority to **21** above `input.device`. *Observed:* `untested`.
10. **Error and timeout behaviour:** *Documented:* `amiga_ui_tree` reports `held='m'` (menu open) or `held='h'` (popup blocking windows, e.g. short right-click on DOpus); `amiga_software_failure('dismiss')` explicitly avoids `Reboot`/`Reset` buttons (`server.py:2754-2818`). *Observed:* `untested`.
11. **Supporting evidence references:** `server.py:2658-3068, 3242-3471`, `PROTOCOL.md:370-453`. Live evidence: none (`untested`).
12. **Limitations and unresolved matters:** Requesters are not listed in `UITREE` (`PROTOCOL.md:408`); GadTools buttons/MUI/ReAction lack text labels in `UITREE` (requiring `screen_text` fallback or cropped gadget pictures); hardware-polled mouse buttons (`$BFE001` / `POTGO`) ignore injected `BUTTON` events (`server.py:2953-2957`).
13. **Relevant version and configuration information:** `amigent` `1.5.0` (`fbbecc78`).

### `CAP-DISC-13` — ARexx Port Discovery & Scripting (`amiga_rexx_ports`, `amiga_arexx`)

1. **Stable capability identifier:** `CAP-DISC-13`
2. **Description:** Enumerate public Exec/ARexx message ports (`amiga_rexx_ports`) and run ARexx scripts or send commands to an application's ARexx port (`amiga_arexx`).
3. **Documentation and source references (Documented):** `src/amigent/server.py:750-780`; `docs/GUIDE.md:251, 650-666`; `docs/PROTOCOL.md:875-933`.
4. **Exposed interface and schema:** **Exposed: `unverified`**. *Documented Python signatures:* `amiga_arexx(program: str, port: str = "", *, machine: str = "") -> str`; `amiga_rexx_ports(*, machine: str = "") -> str`. Excluded under `AMIGENT_READ_ONLY=1`.
5. **Target environment:** `Workbench`, `Installed applications`, or `CLI without Workbench running` (requires `rexxsyslib.library` / RexxMast / `rx` in search path; note `amigentd`'s own `AMIGENT` ARexx port requires `rexxsyslib.library` without needing RexxMast, `PROTOCOL.md:876-878`).
6. **Preconditions:** Unrestricted server mode; `rx` command available on target; `RAM:` writable.
7. **Safety classification:** **Both tools write `RAM:amigent.rexx`** (never deleted) and invoke `EXEC rx RAM:amigent.rexx` (`T:` scratch write). Note that `SYSINFO` already returns `ports=` pipe-delimited without writing `RAM:` or running `rx` (`amigentd.c:4623`), though `amiga_status` currently discards `ports` unless matching `KNOWN` competitor agents!
8. **Observed behaviour:** **Observed: `untested`**.
9. **Resource implications:** *Documented:* Pipelined `WRITE` + `EXEC` (`60 s` timeout, Latin-1 script encoding). *Observed:* `untested`.
10. **Error and timeout behaviour:** *Documented:* Returns `rc=` and captured stdout; if target lacks `rx` or RexxMast is not running, `rx` fails at AmigaDOS level. *Observed:* `untested`.
11. **Supporting evidence references:** `server.py:750-780`, `amigentd.c:4623`. Live evidence: none (`untested`).
12. **Limitations and unresolved matters:** `amiga_rexx_ports` should not be executed in Stage 2 read-only discovery because it writes `RAM:amigent.rexx` and uses `EXEC`; availability of `rx` / RexxMast on ApolloOS is unverified.
13. **Relevant version and configuration information:** `amigent` `1.5.0` (`fbbecc78`).

### `CAP-DISC-14` — ApolloOS Audio & Subsystem Inspection (`amiga_listen`, `amiga_graphics`, `amiga_screen_modes`, `amiga_amigus_status`, `amiga_audio_levels`, `amiga_ppc`)

1. **Stable capability identifier:** `CAP-DISC-14`
2. **Description:** Capture short AHI/ARNE audio mix clips on ApolloOS (`amiga_listen`), inspect graphics cards/drivers/screen modes (`amiga_graphics`, `amiga_screen_modes`), inspect AmiGUS sound card reservations/levels (`amiga_amigus_status`, `amiga_audio_levels`), or inspect PowerPC boards/tasks (`amiga_ppc`).
3. **Documentation and source references (Documented):** `src/amigent/server.py:1255-1485, 4872-4936`; `src/amigent/channel.py:84-179, 840-887`; `src/native/amiga/daemon/amigentd.c:8795-8904`; `docs/APOLLO_V4_HARDWARE_ACCEPTANCE_1_5_0.md` (§5.4).
4. **Exposed interface and schema:** **Exposed: `unverified`**. *Documented:* All 6 tools excluded under `AMIGENT_READ_ONLY=1`. `amiga_listen` (`seconds: float = 1.0`, `0.2..2.0`) is omitted from `docs/GUIDE.md`.
5. **Target environment:** Hardware/subsystem-dependent on `ApolloOS` (`amiga_listen` requires `amigentd.apollo` with `audio=1` and active `arne.audio` AHI playback; `amiga_graphics` checks Picasso96/CyberGraphX/SAGA; `amiga_amigus_*` checks AmiGUS Zorro card; `amiga_ppc` checks CyberStorm/Blizzard PPC).
6. **Preconditions:** Unrestricted mode; specific subsystem/daemon build (`audio=1` in `SYSINFO` for `amiga_listen`).
7. **Safety classification:**
   - **Read-only on target:** `amiga_listen` (`opcode 48` / `38` read-only capture), `amiga_amigus_status` (`PEEK` on `amigus.library`), `amiga_screen_modes(action="list")` (`READ` on `DEVS:Picasso96Settings`).
   - **Unsafe for Stage 2:** `amiga_graphics` (runs `EXEC Version FILE` + recursive `DIR`), `amiga_ppc` (`status`/`tasks` run `EXEC`, `dismiss` clicks gadgets), `amiga_audio_levels` (writes `T:amigent-levels` + runs `EXEC`), `amiga_screen_modes(action="on"|"off"|"undo", confirm=True)` (**persists edits to `DEVS:Picasso96Settings`** + `.amigent-undo`/`.amigent-orig`).
8. **Observed behaviour:** **Observed: `untested`** (historical 23 Nov 2026 RAM acceptance note in `APOLLO_V4_HARDWARE_ACCEPTANCE_1_5_0.md` covers Viewer Hear streaming only, not ATestFramework observation or `amiga_listen` MCP calls).
9. **Resource implications:** *Documented:* `amiga_listen` polls `audio(200)` (`<=48 KB` buffer per daemon call) up to `seconds * 48000 * 4` bytes, converted to WAV on host (`pcm_wav`). *Observed:* `untested`.
10. **Error and timeout behaviour:** *Documented:* `amiga_listen` returns explanatory text if `amigactld`, `audio != "1"`, or silence (`"nothing is playing through AHI"`). *Observed:* `untested`.
11. **Supporting evidence references:** `server.py:1255-1485, 4872-4936`, `amigentd.c:8885-8904`. Live evidence: none (`untested`).
12. **Limitations and unresolved matters:** `amiga_listen` works only when audio goes through AHI/`arne.audio` (direct Paula/ARNE hardware registers are not captured); `amiga_screen_modes` refuses CyberGraphX configurations.
13. **Relevant version and configuration information:** `amigent` `1.5.0` (`fbbecc78`); `amigentd.apollo` (`0f1405a1...`) required for protocol-6 `audio=1`.

### `CAP-DISC-15` — Host-Local Metadata, Saved Inventory, Viewer & Transport Policy Control

1. **Stable capability identifier:** `CAP-DISC-15`
2. **Description:** Read/write host per-Amiga usage notes (`amiga_notes`, `amiga_note`), list host installation records (`amiga_installs`), scan installed Amiga software and versions into host JSON (`amiga_inventory`), configure wire compression (`amiga_link`), launch local remote desktop (`amiga_viewer`), check/apply AmiGent updates (`amiga_update`), and search/read Aminet (`amiga_aminet_search`, `amiga_aminet_readme`).
3. **Documentation and source references (Documented):** `src/amigent/server.py:2343-2378, 3090-3103, 3475-3497, 4056-4093, 4458-4490, 4598-4636`; `src/amigent/notes.py`; `src/amigent/inventory.py`; `src/amigent/amiga/amigent-scan`; `src/amigent/pack.py`; `src/amigent/viewer.py`; `src/amigent/update.py`; `src/amigent/aminet.py`.
4. **Exposed interface and schema:** **Exposed: verified** for `amiga_notes` and `amiga_installs` on sibling `1.4.0` under [`README.md`](README.md) Section 5.2; remaining tools in this capability remain **`unverified`**. *Documented:* those two are in `READ_ONLY_TOOLS` (`readOnlyHint=True` when `AMIGENT_READ_ONLY=1`); the remaining 7 tools (including `amiga_inventory(max_wait: float = 1800, *, machine: str = "")`) are excluded under `AMIGENT_READ_ONLY=1`.
5. **Target environment:** Primarily host-side, except `amiga_inventory` (executes `amigent-scan` on target), `amiga_link` (calls `sysinfo()` if rates unknown), `amiga_viewer` (opens target screen socket), and `amiga_update(apply=True)` (updates targets via `amigent-setup --update`).
6. **Preconditions:** Host filesystem permissions in `<config>`; target `SYS:amigent/amigent-scan` + `RAM:` for `amiga_inventory`; internet HTTPS access for `amiga_update` / `amiga_aminet_*`.
7. **Safety classification:** `amiga_notes` and `amiga_installs` perform **zero target or network contact**. `amiga_inventory` runs `Run >NIL: Execute SYS:amigent/amigent-scan` (`EXEC` + `T:` scratch), writes `RAM:amigent-scan.script`, `RAM:amigent-inventory.txt`, and `RAM:amigent-scan.done`, reads `SYS:` volumes, and writes host `<config>/inventory/*.json`. `amiga_link` writes `<config>/link.json` and may trigger `SYSINFO`/`measure_pack()`. `amiga_viewer` claims the target screen slot on `127.0.0.1:6810`. `amiga_update(apply=True)` modifies host packages **and target `C:amigentd`**, which is prohibited under both ATestFramework persistent-write rules and AmiGent's Apollo maintenance warning (`APOLLO_V4_HARDWARE_ACCEPTANCE_1_5_0.md` lines 7–11).
8. **Observed behaviour:** **Observed: `untested`**.
9. **Resource implications:** *Documented:* `amiga_notes`/`amiga_installs` are host-only; `amiga_inventory` polls `STAT` every `10 s` for up to `max_wait = 1800 s` while `amigent-scan` traverses volumes; `amiga_viewer` streams screen tiles (`~2–10 %` target CPU); `amiga_update` invokes `pipx` + `amigent-setup`. *Observed:* `untested`.
10. **Error and timeout behaviour:** *Documented:* Network-offline Aminet/PyPI errors raise `AmigaError` or report unknown release. *Observed:* `untested`.
11. **Supporting evidence references:** `server.py:3090-3103, 3475-3497, 4056-4093, 4458-4490, 4598-4636`. Live evidence: none (`untested`).
12. **Limitations and unresolved matters:** `amiga_notes` and `amiga_installs` provide useful host-side context in `AMIGENT_READ_ONLY=1` but yield no target telemetry.
13. **Relevant version and configuration information:** `amigent` `1.5.0` (`fbbecc78`).

### `CAP-DISC-16` — Out-of-Scope / Persistent-Modification / High-Hazard Operations

1. **Stable capability identifier:** `CAP-DISC-16`
2. **Description:** Target software installation/undo (`amiga_install_begin`, `amiga_install_end`, `amiga_install_undo`, `amiga_aminet_install`), direct memory patching (`amiga_memory_write`), instruction trap tracepoints (`amiga_trace`), halt-mode monitor loading (`amiga_hrtmon`), reboot/power cycling (`amiga_restart`, `amiga_power`), fleet-wide command broadcast (`amiga_everywhere`), emulator control (`amiga_emulator`), and Raspberry Pi / Emu68 / PiStorm operations (`amiga_pistorm`, `amiga_emu68`, `amiga_emu68_jit`, `amiga_emu68_card`, `amiga_emu68_option`, `amiga_emu68_kickstart`, `amiga_emu68_undo`, `amiga_emu68_update`, `amiga_pi_network`, `amiga_serial_log`).
3. **Documentation and source references (Documented):** `src/amigent/server.py:1571-1724, 1771-1818, 2006-2021, 2143-2247, 3070-3205, 3758-3879, 4174-4455, 4500-4595, 4672-4826`; `src/native/amiga/daemon/amigentd.c:7298-7615`.
4. **Exposed interface and schema:** **Exposed: `unverified`**. *Documented:* All 21 tools exist only in unrestricted mode (excluded under `AMIGENT_READ_ONLY=1`).
5. **Target environment:** Heterogeneous: persistent ApolloOS filesystem/boot operations (`install_*`, `aminet_install`, `restart`), hardware/kernel mutation (`memory_write`, `trace`, `hrtmon`, `power`), WinUAE emulator only (`amiga_emulator`), or PiStorm/Emu68 only (`amiga_pistorm`, `amiga_emu68*`, `amiga_pi_network`, `amiga_serial_log`).
6. **Preconditions:** Explicitly prohibited under initial ATestFramework non-persistent scope (`ADR-0003`, `ADR-0005`) or hardware-inapplicable on FPGA Vampire V4-SA (`emu68`/`pistorm`/`emulator`).
7. **Safety classification:** **Excluded / Prohibited in Stages 2–4** under initial ATestFramework safety profile:
   - Persistent writes to `SYS:amigent`, `C:`, `S:`, `DEVS:`, `LIBS:`, or SD boot partitions (`install_*`, `aminet_install`, `pi_network`, `emu68_option/kickstart/undo/update`, `emu68_card(write_test=True)`).
   - Target power/reboot hazards (`restart`, `power`, `hrtmon`).
   - Direct RAM modification / code patching (`memory_write` disabled unless `ALLOWPOKE`; `trace` set refused on `amigentd.apollo` with `"tracepoints are not supported on this Apollo build yet"`).
   - Wrong hardware platform (`emu68*`, `pistorm`, `emulator`). Note: `amiga_emu68` on Apollo returns `"not Emu68"`, whereas `amiga_serial_log("narrow"/"wide")` executes privileged Emu68 `MOVEC` instructions (gated by `devicetree.resource` check).
8. **Observed behaviour:** **Observed: `untested`**.
9. **Resource implications:** *Documented:* `install_begin` spawns full directory snapshots + `Copy ALL CLONE` jobs into `SYS:amigent/undo/`; `amiga_everywhere` hits every host in `amigas.json` concurrently; `amiga_emulator` spawns/terminates `winuae64.exe`. *Observed:* `untested`.
10. **Error and timeout behaviour:** *Documented:* Apollo `TRACE 1` refuses before patching (`amigentd.c:7566-7570`); `POKE` enforces `30 s` fragment/total wall-clock deadline (`POKE_DEADLINE_MS`) and refuses `ALLOWPOKE`-less builds and guarded Apollo MMIO ranges (`amigentd.c:7332-7340`). *Observed:* `untested`.
11. **Supporting evidence references:** `server.py`, `amigentd.c:7298-7615`, `docs/APOLLO_V4_STAGE4_D3_TRACE_INTEGRATION.md`. Live evidence: none (`untested`).
12. **Limitations and unresolved matters:** `amiga_restart` / `amiga_power` remain out of scope for initial ATestFramework physical recovery ([`ADR-0005`](../adr/0005-physical-recovery-and-deferred-automation.md)); Emu68/WinUAE tools are out of scope for ApolloOS hardware testing (`ADR-0002`, Phase 5 parity only if emulated targets are later added).
13. **Relevant version and configuration information:** `amigent` `1.5.0` (`fbbecc78`).

### `CAP-DISC-17` — Non-MCP Protocol, ARexx & Auxiliary Target Capabilities (Reference Only)

1. **Stable capability identifier:** `CAP-DISC-17`
2. **Description:** Capabilities implemented in `amigentd`, `AmigaChannel`, or auxiliary binaries that have **no** standalone MCP tool wrapper in `server.py` (wire `STAT`, wire `CHECKSUM`, wire `TREE`, direct `SYSINFO`, direct `VOLUMES`, streaming `AUDIO` `arg=1`/`2`, `amigentd` ARexx port `AMIGENT` commands `STATUS`/`CLIENTS`/`VERSION`/`PAUSE`/`RESUME`/`ACTIVATEWINDOW`/`TYPE`/`KEY`/`BUSY`/`HELP`/`QUIT`, `amigent-apollo-probe`, and `amigent-repair`).
3. **Documentation and source references (Documented):** `src/amigent/channel.py:597-644, 867-887`; `src/native/amiga/apollo/apollo_detect.c`; `src/amigent/amiga/amigent-repair`; `docs/PROTOCOL.md:875-933`; `docs/APOLLO_V4_HARDWARE_ACCEPTANCE_1_5_0.md` (§§1.3, 5.2).
4. **Exposed interface and schema:** **Exposed: `unverified` (not exposed as standalone MCP tools)**.
5. **Target environment:** Cross-cutting `amigentd` service / AmigaShell.
6. **Preconditions:** Direct Python `AmigaChannel` client, Viewer HTTP/WS, or Amiga-side ARexx/Shell execution.
7. **Safety classification:** Mixed: `SYSINFO`, `VOLUMES`, `STAT`, `CHECKSUM`, `TREE`, `AUDIO` stream, and ARexx `STATUS`/`CLIENTS`/`VERSION`/`BUSY`/`HELP` are read-only; `amigent-repair` writes `C:`, `S:`, and `S:User-Startup` and displays `RequestChoice`; ARexx `QUIT` terminates `amigentd`.
8. **Observed behaviour:** **Observed: `untested`**.
9. **Resource implications:** *Documented:* `amigent-apollo-probe` (`3,108 B`) requires `ApolloOS` (`Exec >= 51`) and `68080`; `TREE` scans up to `50,000` entries per batch. *Observed:* `untested`.
10. **Error and timeout behaviour:** *Documented:* ARexx unknown commands return `rc=10`; `ACTIVATEWINDOW`/`TYPE` return `rc=5` on mismatch/busy/unmappable character. *Observed:* `untested`.
11. **Supporting evidence references:** `channel.py`, `PROTOCOL.md:875-933`, `APOLLO_V4_HARDWARE_ACCEPTANCE_1_5_0.md`. Live evidence: none (`untested`).
12. **Limitations and unresolved matters:** Highlights the gap between AmiGent's rich internal `AmigaChannel` primitives (`SYSINFO`, `VOLUMES`, `STAT`, `CHECKSUM`, `READ`) and the MCP server's coarse tool surface (`amiga_status` bundling `EXEC` + port scans; `AMIGENT_READ_ONLY=1` omitting `SYSINFO`/`VOLUMES`/`READ`).
13. **Relevant version and configuration information:** `amigent` `1.5.0` (`fbbecc78`).

---

## 3. Contact Classification of the Source-Registered Read-Only Surface (Source-Level)

This section distinguishes **host-only** operations from those that require **physical target communication**, and records indirect effects, for the six tools that AmiGent's source registers under `AMIGENT_READ_ONLY=1`. It is a source-level classification: it is not Observed, and it is not an independently established safety verdict ([`safety-and-mcp-assessment.md`](safety-and-mcp-assessment.md), Sections 2.3 and 3.7). The full per-candidate classification for Stage 2 is in [`stage-2-candidates-and-questions.md`](stage-2-candidates-and-questions.md), Section 3.

| Tool | Capability ID | Contact class (source-level) | Indirect or dependent effects |
| --- | --- | --- | --- |
| `amiga_notes` | `CAP-DISC-15` | **Host-only** (reads host JSON; no target or network traffic) | None on the target. |
| `amiga_installs` | `CAP-DISC-15` | **Host-only** (reads host JSON; no target or network traffic) | None on the target. |
| `amiga_list` (non-recursive) | `CAP-DISC-03` | **Requires target communication** (`amigentd` connection, `AUTH`/`CHANNEL`, `DIR`) | First connect on protocol 5 and later may send `SYSINFO` (daemon-side compression benchmark once per boot) and writes host `link.json`; subject to communications-loss behaviour. |
| `amiga_tasks` | `CAP-DISC-09` | **Requires target communication** (`TASKS`) | Depends on daemon protocol (6, or 5 with `tasklist`); PPC `EXEC` section is skipped under the read-only flag only. |
| `amiga_loaded` | `CAP-DISC-09` | **Requires target communication** (`LOADED`) | Depends on daemon protocol; traverses Exec lists under `Forbid` on the target. |
| `amiga_screen_text` | `CAP-DISC-10` | **Requires target communication** (`TEXT`) | Depends on the daemon's `SetFunction` text hooks being active (absent if started with `NOTEXT`). |

Tools outside this set are not host-only merely because they are named as inspection or status tools: for example `amiga_machines` and `amiga_find` send network traffic to target addresses, `amiga_status` runs `EXEC` on the target, and `amiga_viewer` claims the target's screen-client slot (`CAP-DISC-01`, `CAP-DISC-02`, `CAP-DISC-15`).
