# ApolloOS R10 — Shell-route recovery + conditional execution (unissued)

> **Unissued.** One consolidated operator approval covers recovery observation
> and, only if gates pass, one autonomous Shell-route execution.
> Prior physical `UNCERTAIN-HALT` is **retained** (not cleared automatically).
>
> No classic `amiga_exec`. No `lamiga+n`. No blind typing. No retries.
> No emulator re-rehearsal. No binary rebuild. No daemon changes.
> `resource_safe_ready()` stays **false**. General EXEC stays **blocked**.
> Daemon feature freeze unchanged. Human role = **authorisation only**.

## 0. Prior halt (retained)

| Item | Value |
| --- | --- |
| Outcome | `UNCERTAIN-HALT` |
| Contract then | `f77b01e22d5776bd35dcee09ef9bb8169a6858bbb597bdeea2aa4cc7add2c0f0` |
| Evidence | `physical-enablement/physical-standalone-execution-2026-12-05/physical-shell-route-run/` |
| Finding | Workbench present; window titles empty; `lamiga+n` produced no new UITREE window id; no screen_text/screenshot retained; title-only Shell ID refused |
| Assessment | Accepted — content/visual ID required; geometry/active alone insufficient |

## 1. Bindings (unchanged tip + accepted rehearsal)

| Item | Value |
| --- | --- |
| Source revision | `a5a002b816421ae74c437ac0cd745fa21dab4fc9` |
| Harness SHA-256 / size | `78496be6b19d31738dfa6effc9f214910a75c27a9e7be58aafffbeb3ef9cf507` / 18408 |
| Writer SHA-256 / size | `823f88e43e4d0ec115817fda0504a8557ef3486c587413417c8678860b0755f7` / 2072 |
| Target | `apollo-v4-sa-phys-1` / roster `amiga-38581fb312185f6b85f1ab249458af36` |
| Endpoint | `10.20.20.199:6801` (TLS via pin; `AMIGENT_TESTING=1`) |
| Disposable rehearsal | `ALL_PASS` (loopback Shell-route; retained) |
| Parent Shell-route contract | content-ID supersedes title-only; invoke/staging/cleanup unchanged |

Host tip paths (reuse):

- `…/disposable-r92-a4000/DH1/Harness/bounded_output_physical_standalone_harness`
- `…/disposable-r92-a4000/DH1/Harness/bounded_flood_writer`
- `…/disposable-r92-a4000/DH1/Harness/sa-approved`

## 2. Recovery requirements (must all hold)

This approval **is** the recovery authorisation for one conditional session.
It does **not** auto-clear durable target disposition; it authorises the
sequence below against the retained halt evidence.

| # | Requirement |
| --- | --- |
| R1 | Prior `UNCERTAIN-HALT` evidence remains on host; not rewritten as success |
| R2 | Session uses `AMIGENT_TESTING=1`, `AMIGENT_REQUIRE_TLS=1`, dedicated XDG config |
| R3 | Observation phase is **read-only** (no put/mkdir/type/key/`lamiga+n`) |
| R4 | No classic EXEC; no unrestricted MCP |
| R5 | If Shell cannot be content-identified as **active and idle**, **STOP** — retain visuals; no staging |
| R6 | Keyboard input only after R5 pass, and only the sealed type→verify→one Return path |

## 3. Shell content identification (title-independent)

After ui_tree (pictures=False):

1. Prefer the **active** front-screen window (title may be empty).
2. `amiga_screen_text` (defaults or region of that window box from ui_tree).
3. **Idle Shell** if, in that window’s visible text:
   - an AmigaDOS/Shell prompt cue is present (line ending in `>` or `]` with a volume/assign-style path, or an empty input line after a prompt), and
   - no clear “program still running” banner that would make typing unsafe, and
   - text is not solely Workbench icon/drawer chrome without a CLI prompt.
4. If text empty/ambiguous: **one** `amiga_screenshot` of that window’s geometry only; idle Shell only if the image clearly shows a CLI/Shell console with an idle prompt. Otherwise **STOP**.
5. Do **not** use title non-emptiness as a requirement. Do **not** open Shell (`lamiga+n` forbidden this session).

## 4. Authorised conditional sequence (one approval)

### Phase A — recovery observation (always)

| Step | Op | Constraint |
| --- | --- | --- |
| A0 | `amiga_ui_tree` | `pictures=False` |
| A1 | `amiga_screen_text` | defaults and/or region of active window box |
| A2 | `amiga_screenshot` | **at most one**, only if A1 insufficient; window box only |

Evaluate §2 and §3. Record visuals under
`physical-shell-route-run/recovery-observation/`.

### Phase B — conditional execution (only if §2+§3 pass)

Existing autonomous Shell-route (no open-Shell gesture):

| Step | Op | Constraint |
| --- | --- | --- |
| P0 | `amiga_list` | `RAM:`, non-recursive; refuse load/namespace collision |
| S1–S4 | `amiga_mkdir` / `amiga_put` ×3 | exact `RAM:atest-apollo-load/` tip artefacts |
| I1 | `amiga_type` | exact invoke **without** Return; `settle=0` |
| I2 | `amiga_screen_text` | confirm typed command visible before Return |
| I3 | `amiga_key` | **`return` once only** |
| O1 | `amiga_read_text` | `RAM:atest-apollo-load/sa-harness-out` (≤ 2048 bytes) |
| C1–C2 | `amiga_delete` / `amiga_list` | owned load cleanup + absence |

Invoke command (unchanged):

```text
RAM:atest-apollo-load/bounded_output_physical_standalone_harness ATTEST_RAM >RAM:atest-apollo-load/sa-harness-out
```

### Phase C — stop branch

If Phase A fails §2 or §3: **STOP**. Retain A0–A2 evidence. No staging.
No further approval requests in-session (gates already decided by this contract).

## 5. Explicit refusals

`amiga_exec`, `amiga_run`, `amiga_start`/`job`, `amiga_status`, `lamiga+n`,
blind type, second Return, automatic disposition clear, retries, unrestricted
MCP, persistent `C:`/`S:`/SYS writes, daemon replace.

## 6. Operator approval block

```text
APPROVED: ApolloOS R10 Shell-route recovery + conditional execution

contract_sha256: <issued zero-masked digest>
prior_halt: UNCERTAIN-HALT retained
source_revision: a5a002b816421ae74c437ac0cd745fa21dab4fc9
binary_harness_sha256: 78496be6b19d31738dfa6effc9f214910a75c27a9e7be58aafffbeb3ef9cf507
binary_writer_sha256: 823f88e43e4d0ec115817fda0504a8557ef3486c587413417c8678860b0755f7
framework_target: apollo-v4-sa-phys-1
sequence: screen_text[+one screenshot] then content-Shell gate then conditional Shell-route
lamiga_n: forbidden
classic_amiga_exec: forbidden
blind_input: forbidden
auto_clear_uncertain_disposition: forbidden
disposable_rehearsal: ALL_PASS retained
human_role: authorisation only
resource_safe_ready: false
general_exec: blocked
daemon_frozen: true
operator: <name>
date: <YYYY-MM-DD>
```

After this approval, execute §4 once autonomously with **no** intermediate
approval requests. Stop on Phase C, fail-stop, or uncertainty.
