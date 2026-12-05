# ApolloOS R10 — autonomous Shell-route standalone contract (unissued)

> **Unissued.** Human role = **authorisation only**. No classic `amiga_exec`
> exception. Host output clamps are **not** a native runtime storage bound.
>
> Preferred invoke path: **existing AmiGent remote-operator route** (RAM
> staging + verified Shell + one typed absolute-path invoke + observe /
> READ evidence). Approved harness/writer binaries **unchanged**.
> Prior `HALT-PRESTAGE` / `NOT_EXECUTED` evidence retained.
>
> **Do not execute** until explicit operator `APPROVED` of this issued digest.
> `resource_safe_ready()` stays **false**. General EXEC stays **blocked**.
> Daemon feature development stays **frozen**. No Area C merge. No unrestricted
> MCP tool forwarding. AmiGent PRs #32/#33 stay **draft**.

## 0. Bindings (unchanged tip)

| Item | Value |
| --- | --- |
| Source revision | `a5a002b816421ae74c437ac0cd745fa21dab4fc9` |
| Harness SHA-256 / size | `78496be6b19d31738dfa6effc9f214910a75c27a9e7be58aafffbeb3ef9cf507` / 18408 |
| Writer SHA-256 / size | `823f88e43e4d0ec115817fda0504a8557ef3486c587413417c8678860b0755f7` / 2072 |
| Manifest | host `sa-approved` (sibling of binaries) |
| Target | `apollo-v4-sa-phys-1` / roster `amiga-38581fb312185f6b85f1ab249458af36` |
| Load | `RAM:atest-apollo-load/` |
| Namespace | `RAM:atest-apollo-standalone/` (harness-owned) |
| Absolute invoke | `RAM:atest-apollo-load/bounded_output_physical_standalone_harness ATTEST_RAM` |
| Result file (Shell redirect) | `RAM:atest-apollo-load/sa-harness-out` |

Host tip paths (reuse; do not rebuild):

- `…/physical-enablement/disposable-r92-a4000/DH1/Harness/bounded_output_physical_standalone_harness`
- `…/physical-enablement/disposable-r92-a4000/DH1/Harness/bounded_flood_writer`
- `…/physical-enablement/disposable-r92-a4000/DH1/Harness/sa-approved`

## 1. Offline assessment of the existing remote-operator route

### 1.1 RAM staging — existing, no EXEC

| Tool | Wire | Hidden EXEC? | Notes |
| --- | --- | --- | --- |
| `amiga_mkdir` | `MAKEDIR` (+ `STAT` on exist) | **No** | In AmiGent `TESTING_TOOLS` |
| `amiga_put` | `WRITE` / `STAT` / `CHECKSUM` / `DIR` | **No** | In `TESTING_TOOLS`; CRC skip is idempotent |
| `amiga_delete` | `DELETE` | **No** | In `TESTING_TOOLS`; empty-dir / single file only |
| `amiga_list` | `DIR` | **No** | Already ATF-admitted (exact `RAM:` / non-recursive) |
| `amiga_read_text` / `amiga_get` | `READ` | **No** | In `TESTING_TOOLS`; use for result file |

Under `AMIGENT_TESTING=1`, `_with_ctl` **does not** reconnect/repeat (fail-closed /
hold). Required for ATF communications policy.

### 1.2 Observation / input — existing primitives, constraints

| Tool | Path | Hidden EXEC? | Screen socket? | In `TESTING_TOOLS`? |
| --- | --- | --- | --- | --- |
| `amiga_screen_text` | channel `TEXT` | **No** | **No** (does not claim screen client) | **Yes** — physical defaults-only **Observed** |
| `amiga_ui_tree` | screen `UITREE` (+ optional frame) | **No** | **Yes** — displaces other screen client | **No** |
| `amiga_type` | screen `CHAR` / `RAWKEY` | **No** | **Yes** | **No** |
| `amiga_key` | screen `RAWKEY` | **No** | **Yes** | **No** |
| `amiga_click` / `amiga_menus` / `amiga_wait_window` | screen | **No** | **Yes** | **No** |

`amiga_type` / `amiga_key` implementations call Amigentd `type_text` / `press`,
which use **`_retry`** (reconnect **and repeat** the keystroke batch) unless
`AMIGENT_TESTING`. Non-repeatable screen helpers (`_once`) exist but are **not**
used for type/key today.

### 1.3 Preferred autonomous sequence (capability-first)

1. **P0** `amiga_list` `RAM:` — halt if `atest-apollo-load` or `atest-apollo-standalone` present.
2. **S1–S4** `amiga_mkdir` + three `amiga_put` into exact load paths; host verifies size/SHA before put.
3. **U0** Claim screen session once; `amiga_ui_tree` — identify Workbench / existing Shell **by returned window title/id**; **no** keystrokes yet.
4. **U1** If no verified Shell: open New Shell only via an **exact** admitted gesture (e.g. verified menu path or `amiga_key('lamiga+n')` **after** Workbench front confirmed). Re-run `amiga_ui_tree` / filtered `amiga_screen_text` until a Shell window is **positively identified** and **active**. If not identified → **STOP** (no typing).
5. **U2** Activate that Shell if needed via **named** `amiga_ui_tree` window id / title click — never coordinate guessing alone.
6. **I1** One `amiga_type` of the **exact** frozen line (single Return at end), e.g.  
   `RAM:atest-apollo-load/bounded_output_physical_standalone_harness ATTEST_RAM >RAM:atest-apollo-load/sa-harness-out`  
   Redirect keeps the oracle off classic EXEC capture and reduces reliance on hooked CON: text.
7. **O1** Poll with **bounded** `amiga_screen_text` / settle observation and/or `amiga_read_text` on `sa-harness-out` until `ALL PASS` / fail-stop / timeout. Timeout or unreadable evidence → **STOP** (uncertain). **No retry invoke.**
8. **C1** Harness owns namespace cleanup on success; host `amiga_list` / deletes only owned load artefacts; verify load + namespace absent.

### 1.4 G-UI closure (minimal; reuse `_retry` under testing)

| ID | Closure |
| --- | --- |
| **G-UI-1** | `amiga_ui_tree`, `amiga_type`, `amiga_key` added to AmiGent `TESTING_TOOLS` only |
| **G-UI-2** | Reuse existing `_retry()` behaviour: under `AMIGENT_TESTING` it already suppresses reconnect/repeat (confirmed by focused interrupted-input test). No `_once` rewrite |
| **CHAR acks** | `type_text` checks each batch acknowledgement; non-zero → refuse |
| **Return** | Type exact command **without** newline; observe via `amiga_screen_text`; then **one** `amiga_key('return')` |

### 1.5 Disposable rehearsal (passed — not physical)

Loopback WinUAE only (`127.0.0.1:16801`). Host AmiGent staged tip binaries into
`RAM:atest-apollo-load/`, identified Shell `ATEST`, typed invoke, verified on
screen, Return once, read `sa-harness-out` (837 bytes ≤ 2048 budget), cleaned
load, listed absence. Outcome **`ALL_PASS`**. No human console or file
transfer. No classic `amiga_exec`. Evidence:
`physical-enablement/disposable-r92-a4000/evidence/shell-route-rehearsal/REHEARSAL_RESULT.json`.

Physical mint still requires operator `APPROVED` of this contract digest.
Do **not** fall back to classic `amiga_exec`. Do **not** use unrestricted MCP.
Do **not** perform blind keyboard input.

## 2. Exact operation admission (when G-UI closed + approved)

Sealed single-use allowlist only — **not** unrestricted MCP. Machine selector
bound to the roster id above.

| # | Op | Exact constraint |
| --- | --- | --- |
| P0 | `amiga_list` | `path=RAM:`, `recursive=False` |
| S1 | `amiga_mkdir` | `path=RAM:atest-apollo-load` only |
| S2–S4 | `amiga_put` | only the three §0 destinations; local sources = tip artefacts |
| U0 | `amiga_ui_tree` | `pictures=False` (default sheet off unless required to disambiguate); front screen |
| U1 | `amiga_key` **or** `amiga_menus` | **one** frozen open-Shell gesture admitted in the sealed approval — not both families |
| U2 | activate | click/activate **only** the window id/title returned by U0/U1 verification |
| I1 | `amiga_type` | **one** frozen command string + single trailing newline; `settle` bounded; no second invoke line |
| O1a | `amiga_screen_text` | optional filtered `window=` = verified Shell title fragment only |
| O1b | `amiga_read_text` | `RAM:atest-apollo-load/sa-harness-out` only |
| C2 | `amiga_delete` | owned load files/dir only after success |
| C3 | `amiga_list` | confirm absence |

**Refused in this contract:** `amiga_exec`, `amiga_run`, `amiga_start`/`amiga_job`,
`amiga_status`, unrestricted tool lists, coordinate-only typing, second Return
invoke, automatic reconnect repeat, daemon replace.

Provider env for the session: `AMIGENT_TESTING=1`, `AMIGENT_REQUIRE_TLS=1`,
dedicated config; **not** `AMIGENT_READ_ONLY` (staging/UI need write/input), with
enforcement by **this exact allowlist** — never by exposing the full unrestricted
tool surface to the agent.

## 3. Success / stop

| Class | Criterion |
| --- | --- |
| Success | `sa-harness-out` contains harness `ALL PASS` + `cleanup ok: namespace absent`; load removed; list confirms absence |
| Fail-stop | Harness fail-stop / collision / digest refuse lines — retain transcript; no retry |
| Uncertain-halt | Shell not verified; typed line not confirmed; result file missing/unreadable; live uncertain handler rules from prior harness contract; comms hold | **STOP** — human authorisation for recovery only |

## 4. Engineering bound if this contract is later approved **and** G-UI is closed

1. Exact ATF admission + single-use lease for §2 (reuse formal-observation patterns).
2. Thin host runner calling only §2 ops.
3. Evidence under `physical-enablement/physical-standalone-execution-*/`.

**Out of scope:** classic EXEC unlock, `resource_safe_ready` flip, Area C merge,
daemon feature work, rediscovery, port scanning, binary rebuild.

## 5. Operator approval block

```text
APPROVED: ApolloOS R10 autonomous Shell-route standalone contract

contract_sha256: <issued zero-masked digest>
source_revision: a5a002b816421ae74c437ac0cd745fa21dab4fc9
binary_harness_sha256: 78496be6b19d31738dfa6effc9f214910a75c27a9e7be58aafffbeb3ef9cf507
binary_writer_sha256: 823f88e43e4d0ec115817fda0504a8557ef3486c587413417c8678860b0755f7
framework_target: apollo-v4-sa-phys-1
route: RAM mkdir/put + verified Shell type + READ/screen_text evidence
classic_amiga_exec: forbidden
g_ui_testing_tools: amiga_ui_tree,amiga_type,amiga_key
g_ui_retry_protection: AMIGENT_TESTING
disposable_rehearsal: ALL_PASS
human_role: authorisation only
resource_safe_ready: false
general_exec: blocked
daemon_frozen: true
operator: <name>
date: <YYYY-MM-DD>
```
