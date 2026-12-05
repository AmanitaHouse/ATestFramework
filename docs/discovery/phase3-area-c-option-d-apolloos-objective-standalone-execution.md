# ApolloOS R10 — Objective-based autonomous standalone execution (unissued)

> **Unissued.** One operator approval authorises the complete objective below.
> Prior physical `UNCERTAIN-HALT` and recovery `STOP` evidence remain **retained**
> (not rewritten as success; disposition not auto-cleared).
>
> No classic `amiga_exec`. No blind input. No automatic retries.
> No unrestricted MCP. No persistent `C:`/`S:`/SYS writes. No daemon replace.
> No emulator re-rehearsal and no new development unless a concrete technical
> blocker is recorded and the objective cannot proceed with existing bindings.
> `resource_safe_ready()` stays **false**. General EXEC stays **blocked**.
> Daemon feature freeze unchanged. Human role = **authorisation only**.

## 0. Objective

**Execute the existing approved standalone harness on ApolloOS
(`apollo-v4-sa-phys-1`) and collect the result.**

Success means: harness runs once via Shell-route; host retrieves
`sa-harness-out` (≤ 2048 bytes); load artefacts cleaned; outcome recorded.
Failure or uncertainty means: **STOP**, retain evidence, no retry invoke.

## 1. Retained evidence and recovery

| Item | Value |
| --- | --- |
| Prior Shell-route halt | `UNCERTAIN-HALT` — empty titles; `lamiga+n` did not yield titled Shell |
| Recovery conditional | `STOP` — Workbench desktop active; dock Shell shortcut observed; no open idle Shell |
| Evidence roots | `physical-enablement/physical-standalone-execution-2026-12-05/physical-shell-route-run/` |
| Recovery requirement | Prior halt/STOP files remain on host; this approval does **not** clear them |

This approval **is** the recovery authorisation to continue toward the objective
with **bounded Workbench interaction** that the prior recovery contract forbade
(opening Shell). It does not erase prior outcomes.

## 2. Bindings (unchanged tip + accepted rehearsal)

| Item | Value |
| --- | --- |
| Source revision | `a5a002b816421ae74c437ac0cd745fa21dab4fc9` |
| Harness SHA-256 / size | `78496be6b19d31738dfa6effc9f214910a75c27a9e7be58aafffbeb3ef9cf507` / 18408 |
| Writer SHA-256 / size | `823f88e43e4d0ec115817fda0504a8557ef3486c587413417c8678860b0755f7` / 2072 |
| Target | `apollo-v4-sa-phys-1` / roster `amiga-38581fb312185f6b85f1ab249458af36` |
| Endpoint | `10.20.20.199:6801` (TLS via pin; `AMIGENT_TESTING=1`) |
| Disposable rehearsal | `ALL_PASS` (loopback Shell-route; retained) |
| Tip binaries | `…/disposable-r92-a4000/DH1/Harness/{bounded_output_physical_standalone_harness,bounded_flood_writer,sa-approved}` |

## 3. Capability scope (existing AmiGent only)

Host runner uses the tip AmiGent Python API under `AMIGENT_TESTING=1` (same
class of path as prior physical Shell-route runs). Operations admitted for
this objective:

| Capability | Use |
| --- | --- |
| `ui_tree` / `amiga_ui_tree` | Screens/windows; geometry |
| `screen_text` / `amiga_screen_text` | Content ID; typed-command verify |
| `screenshot` / `capture` | Visual ID of dock Shell shortcut and Shell console (bounded) |
| `click` (Amigentd pointer click) | Activate **visually identified** Shell dock control only |
| `type_text` / `amiga_type` | Exact invoke string **without** Return |
| `press` / `amiga_key` | **`return` once** after screen verify; optional single `esc` only to clear an unintended hold that blocks the objective |
| `list` / `mkdir` / `put` / `delete` / `read_file` | RAM staging, evidence, owned cleanup |

**Not** admitted: classic `amiga_exec` / `amiga_run` / `amiga_start` / jobs,
unrestricted MCP, `lamiga+n` as primary open path, blind clicks/types,
persistent SYS writes, daemon replace, automatic full-sequence retries.

## 4. Visually identified Workbench control (Shell open)

Retained recovery screenshot showed a bottom dock whose **leftmost** control
is the Shell shortcut (CLI/`1>` style glyph). At execution time the agent
**must re-identify** that control from a fresh screenshot and/or ui_tree
geometry of the dock window — **not** reuse stale pixel coordinates blindly.

| Rule | Requirement |
| --- | --- |
| Bind | Click only the re-identified Shell dock control (single left click, or double only if a single click fails to produce a Shell and a second visual confirm still shows the same control) |
| Confirm | After click: `ui_tree` + `screen_text` and, if needed, **one** Shell-window screenshot |
| Idle Shell | Active (or clearly front) console with AmigaDOS/Shell prompt cue; not Workbench chrome alone; not a busy/running banner |
| Fail | If Shell cannot be content/visually confirmed idle → **STOP** (no staging, no type) |

`lamiga+n` is **not** the authorised open gesture for this objective (dock
shortcut is). Menu paths are out of scope unless the dock path is blocked by
a concrete Intuition hold; then one `esc` to clear hold, re-identify dock,
retry open **once**.

## 5. Authorised sequence (one approval; conditional decisions in scope)

After APPROVED, execute once toward the objective. **No intermediate approval
requests.** Conditional branches below are pre-authorised.

### W — Workbench / Shell establish

| Step | Action | Branch |
| --- | --- | --- |
| W0 | Read-only `ui_tree` + `screen_text`; screenshot dock/Shell region if needed | Always |
| W1 | If idle Shell already content-identified → skip open | Conditional |
| W2 | Else re-identify dock Shell shortcut → `click` once (optional second click only per §4) | Conditional |
| W3 | Confirm idle Shell (§4) | Pass → S; Fail → **STOP** |

### S — Stage (existing load path)

| Step | Op |
| --- | --- |
| P0 | `amiga_list` `RAM:` non-recursive; refuse load/namespace collision |
| S1–S4 | `mkdir` / `put` ×3 exact tip artefacts into `RAM:atest-apollo-load/` |

### I — Invoke once (verified)

| Step | Op |
| --- | --- |
| I1 | `amiga_type` exact command **without** Return; `settle=0` |
| I2 | `amiga_screen_text` confirms typed command visible |
| I3 | `amiga_key('return')` **once only** |

Invoke command (unchanged):

```text
RAM:atest-apollo-load/bounded_output_physical_standalone_harness ATTEST_RAM >RAM:atest-apollo-load/sa-harness-out
```

### O / C — Evidence and cleanup

| Step | Op |
| --- | --- |
| O1 | `amiga_read_text` `RAM:atest-apollo-load/sa-harness-out` (≤ 2048 bytes); poll until terminal line or timeout |
| C1–C2 | Delete owned load artefacts; `amiga_list` verifies absence |

On collision, verify failure before Return, unread result, cleanup failure, or
timeout: **STOP** / record outcome; **no** automatic re-invoke.

## 6. Explicit refusals

`amiga_exec`, `amiga_run`, `amiga_start`/`job`, unrestricted MCP, blind
click/type, second Return for the same invoke, automatic disposition clear of
prior halt/STOP, automatic full-sequence retries, persistent `C:`/`S:`/SYS
writes, daemon replace, opening Shell by `lamiga+n` as the primary path.

## 7. Operator approval block

```text
APPROVED: ApolloOS R10 objective standalone harness execution

contract_sha256: <issued zero-masked digest>
objective: execute approved standalone harness and collect result
prior_halt: UNCERTAIN-HALT and recovery STOP retained
source_revision: a5a002b816421ae74c437ac0cd745fa21dab4fc9
binary_harness_sha256: 78496be6b19d31738dfa6effc9f214910a75c27a9e7be58aafffbeb3ef9cf507
binary_writer_sha256: 823f88e43e4d0ec115817fda0504a8557ef3486c587413417c8678860b0755f7
framework_target: apollo-v4-sa-phys-1
shell_open: visually identified dock Shell shortcut then content confirm
workbench_interaction: bounded
classic_amiga_exec: forbidden
blind_input: forbidden
automatic_retries: forbidden
auto_clear_uncertain_disposition: forbidden
disposable_rehearsal: ALL_PASS retained
human_role: authorisation only
resource_safe_ready: false
general_exec: blocked
daemon_frozen: true
operator: <name>
date: <YYYY-MM-DD>
```

After this approval, pursue §0 via §5 once autonomously with **no**
intermediate approval requests. Conditional decisions inside §4–§5 are
included. Stop on uncertainty, fail-stop, or confirmed Shell-open failure.
