# ApolloOS R10 — physical standalone operational contract (unissued)

> **Unissued.** No physical contact, operational mint, deployment, AmiGent EXEC,
> daemon replacement, persistent S: marker, unrestricted MCP, or Area C merge.
> `resource_safe_ready()` remains **false**. AmiGent PRs #32/#33 stay **draft**.
> Daemon feature development is **frozen** at R97 tip (capture sync only for
> standalone parent_wait_armed).

## 1. Source revision and build

| Item | Binding |
| --- | --- |
| Repository | AmanitaHouse/amigent (spike/creq3-option-d-bounded-fh) |
| Source revision | tip including `bounded_output_physical_standalone_harness.c` + capture `parent_wait_armed` (commit SHA recorded at issuance / PR tip) |
| Pre-commit worktree parent | `1a0476d8527b1d28dce01f34f98372bd6c40b75e` |
| Build flags | `-O2 -m68020 -noixemul -Wall -s` (m68k-amigaos-gcc / ApolloCrossDev equivalent for target CPU) |
| Sources | `tests/native/amiga/bounded_output_physical_standalone_harness.c`, `tests/native/amiga/bounded_flood_writer.c`, `src/native/amiga/daemon/bounded_output_capture.h`, `bounded_output_fh.h` |

## 2. Binary digests (rehearsal tip)

| Binary | SHA-256 | Size |
| --- | --- | --- |
| `bounded_output_physical_standalone_harness` | `472461421fb54466dfa9f6af78176cf740516c51d4a5c0c0e1257f5fc7366cf6` | 12480 |
| `bounded_flood_writer` | `823f88e43e4d0ec115817fda0504a8557ef3486c587413417c8678860b0755f7` | 2072 |

## 3. RAM namespace, staging, invocation

| Item | Binding |
| --- | --- |
| Namespace | `RAM:atest-apollo-standalone/` (exclusive; refuse if pre-existing) |
| Materialise | `RAM:atest-apollo-standalone/mat-out` |
| Flood writer | absolute `RAM:atest-apollo-standalone/bounded_flood_writer` (staged by harness from `WRITER=` source) |
| Staging method | Operator copies both tip binaries to a non-RAM load path (e.g. `C:`); invoke harness once; harness CreateDir namespace + copy writer into namespace |
| Invocation | `bounded_output_physical_standalone_harness ATTEST_RAM WRITER=C:bounded_flood_writer` |
| Attestation | **ATTEST_RAM** session argument only when Handler BSTR is cleared — **no** `S:amigent.ram-volatile` or other persistent marker for this experiment |
| Persistent writes | **None** (RAM only + operator-held host log of stdout) |

## 4. Echo command

| Item | Binding |
| --- | --- |
| Command | `C:Echo ATEST_ORACLE_OK` |
| Availability | Harness `Lock(C:Echo)` before Echo case; if missing → **STOP: command unavailable** (not scored as capture failure) |
| Ceiling | **32 bytes** (`ECHO_CEILING`) |
| Flood ceiling | **64 bytes**; writer absolute path only |

## 5. Numerical resource reserve

Printed by harness as `reserve need=` before cases. Rehearsal observed **312832** bytes.

Composition: `amigent_bound_budget_bytes(32)` + `amigent_bound_budget_bytes(64)` + `AMIGENT_BOUND_SAFETY_MARGIN` + 64KiB staging band + 8KiB uncertainty retain band.

Session **must not start** if `AvailMem(MEMF_LARGEST) < need`.

## 6. Finite case sequence (one invocation, fail-fast)

1. `reserve_owned` — owner reserve; competitor refused; release  
2. `collision_refusal_probe` — second CreateDir refused on owned ns  
3. `exact_limit_and_span` — 32 exact + over-ceiling; span refuse; materialise Close + exact bytes  
4. `finalize_materialise_echo` — Echo ≤32; finalize→materialise Close/length/bytes; oracle  
5. `flood_sticky_overflow` — absolute staged writer; sticky trip ≠ rc; materialise Close/bytes  

After any FAIL-STOP or UNCERTAIN-HALT: **no further cases**.

## 7. Session bound

| Item | Binding |
| --- | --- |
| Invocations | **One** harness process |
| Wall-clock | **≤ 10 minutes** stop/escalation boundary (not a hung-process termination guarantee) |
| Timeout handling | Operator stops session at 10 minutes; treat as escalation; do not assume process death |

## 8. Termination evidence

- Harness stdout: `ALL PASS` or `FAIL-STOP` / `UNCERTAIN-HALT` lines  
- Workbench/CLI returned; **no** amigentd left running  
- Host retains stdout log off-target  

## 9. Cleanup verification

On success: harness deletes owned `mat-out`, staged writer, and namespace directory (owned-only).  
On uncertainty: **skip** freeing capture/handler resources; message instructs reboot recovery.

## 10. Operator recovery (safe conditions)

| Condition | Action |
| --- | --- |
| Success + owned cleanup done | None |
| FAIL-STOP before uncertainty | Remove any owned RAM objects only if harness did not; no daemon |
| UNCERTAIN-HALT / live uncertain handler | **Do not** FreeSignal, FreeVec, or Abort the handler manually. **Reboot / power-cycle** the target. Re-check RAM: empty of harness namespace before any retry |
| 10-minute escalation with possible hang | Power-cycle; same as uncertain — no manual signal/resource freeing |

## 11. Disposition

| Gate | Status |
| --- | --- |
| Physical EXEC | blocked |
| resource_safe_ready | false |
| AmiGent #32/#33 | draft |
| Daemon replacement | out of scope |
| Area C merge | blocked |

## 12. Disposable rehearsal (not physical)

Observed on private WinUAE (AmigaOS 3.1 disposable):

- Pass1: `ALL PASS` (Echo + flood + mat Close/bytes; ATTEST_RAM; absolute writer)  
- Collision: `PASS: existing staging namespace collision refused`  
- Fail-stop: `FAIL-STOP: RAM volatility not attested (Handler or ATTEST_RAM)` without ATTEST_RAM  

## 13. Operator approval response (template)

```
APPROVED: ApolloOS R10 physical standalone operational contract
proposal_digest: <see below>
binary_harness_sha256: 472461421fb54466dfa9f6af78176cf740516c51d4a5c0c0e1257f5fc7366cf6
binary_writer_sha256: 823f88e43e4d0ec115817fda0504a8557ef3486c587413417c8678860b0755f7
namespace: RAM:atest-apollo-standalone/
attest: ATTEST_RAM session-only
operator: <name>
date: <ISO-8601>
```

## 14. Proposal document digest

The accompanying proposal markdown SHA-256 is computed over the issued file
`docs/discovery/phase3-area-c-option-d-apolloos-standalone-harness-proposal.md`
after this contract is merged into it.

**Proposal digest (SHA-256 of proposal markdown body):** `fc0f927eaed2864497a54bce8d0ed2e10e24db15701a6306d595543142041c69`


**Contract digest:** `0dd9570241355ea424b954689ff63d2657bab05d7f4c1e2acccd120dd6fd9a68`
