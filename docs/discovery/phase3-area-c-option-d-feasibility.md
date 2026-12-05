# Phase 3 — Area C option D feasibility (C-REQ-3)

> **Status:** Native AmigaOS 3.1 bounded-capture feasibility **accepted**
> (standalone SystemTags harness R92/R93 on disposable WinUAE A4000Test).
> Reuses AmiGent draft PR #32 head
> `594a6ef71eb7f0b31c07267bae490001d1b6477c`
> (`feature/controlled-temporary-storage`). **C-REQ-3 remains open** until
> bounded capture is integrated into draft confined EXEC, verified, and
> ApolloOS R10 questions are answered. **`resource_safe_ready()` stays false.**
>
> Policy: **no physical EXEC exception.** No Area C merge, daemon production
> deploy, live target contact, mint, or unrestricted MCP in this phase.
>
> **Do not** treat AmigaOS emulator success as ApolloOS R10 verification.

## 1. Accepted native feasibility scope

Accepted for the **standalone** harness only (not `amigentd`):

| Claim | Evidence |
| --- | --- |
| Handler-owned MsgPort / signal + ready/dead handshake | R92 harness on AmigaOS 3.1 |
| Documented FH buffer fields; Close owns FH; snapshot-before-Close | R92 |
| Exact-limit + spanning rejection via DOS `Write` | R93 `dos_exact_span` |
| Finite SystemTags flood + sticky overflow ≠ termination | R93 `systemtags_flood_writer` |
| External `C:Echo ATEST_ORACLE_OK` under SystemTags → rc 0 + exact stdout | R93 `echo_oracle` (see §3) |
| Separate store / DOS buffer / handler-band accounting (harness estimate) | R93 `alloc_accounting` |
| NIL: required; fail closed if unavailable | R93 |

Harness SHA-256 (accepted run):
`4fd554be310299024ef6399bf56a18e69daed714399bb7f33fb858c7ca10597b`.

OS: Kickstart 40.68 / Workbench 40.42; dos.library 40.3.
Full stdout / markers:
[`phase3-area-c-option-d-native-run.md`](phase3-area-c-option-d-native-run.md).

## 2. Residual limitations (C-REQ-3 still open)

1. **Not daemon-integrated** — `runner_main` still uses unbounded
   `Open(scratch)` for confined `SYS_Output` until draft-branch integration.
2. **Not ApolloOS R10** — AmigaOS 3.1 WinUAE success does not answer Apollo
   compatibility or `-nostdlib` daemon behaviour on target.
3. **Harness-global state / ownership gaps** — reusable capture must fix
   startup-failure frees without shutdown ack, uncertain-shutdown reuse,
   Flush/Close honesty, and full overhead (including 4096-byte handler stack)
   before production-path use.
4. **Echo path caveat** — accepted oracle exercise used **external `C:Echo`**,
   not Shell-internal `Echo` (see §3).
5. **Bounded output ≠ arbitrary-command resource safety** — ceiling applies to
   the capture Write path only.
6. **`resource_safe_ready()` remains false** — ATestFramework physical EXEC
   stays blocked.

## 3. Echo: external experiment vs Shell-internal finding

| Path | Under SystemTags + custom `SYS_Output` (AmigaOS 3.1) | Role |
| --- | --- | --- |
| Unqualified `Echo ATEST_ORACLE_OK` (Shell-internal) | **Did not** deliver bytes to the custom capture FH (`writes=0`) | Compatibility finding — preserve; do not treat as oracle PASS |
| `C:Echo ATEST_ORACLE_OK` (external binary) | **Did** deliver `ATEST_ORACLE_OK` + trailing LF; harness PASS | Accepted bounded-capture experiment |

The locked behavioural oracle specification remains the AmigaDOS Echo payload
and return-code rules in
[`phase3-amiga-dos-echo-oracle.md`](phase3-amiga-dos-echo-oracle.md).
Resource-safe EXEC admission must still satisfy that oracle under the **daemon**
capture path; the external `C:Echo` run proves the bounded FH + SystemTags
plumbing, not Shell-internal Echo compatibility.

## 4. Starting point (reused Area C draft)

| Mechanism | Maps to | Reuse |
| --- | --- | --- |
| `AMIGENT_EXEC_SCRATCH` + ram-handler check | Authorised RAM confinement | Keep |
| Exclusive `CreateDir` namespace; collision refuses delete | Exclusive ownership | Keep |
| Wire `max_bytes` + post-send refuse | Host clamp (not C-REQ-3 alone) | Keep |
| Trailing cleanup; dispose only `owned_*`; abandon on broken transfer | Cleanup / uncertain retain | Keep |
| Orphan handover + Ctrl-C | Interruption | Keep |
| `refuse_resource_safe_admission()` / `resource_safe_ready()==False` | Fail-closed gate | Keep until C-REQ-3 closed |

## 5. Next work (daemon integration — draft branch only)

1. Reusable capture ownership/lifetime (no harness globals; honest Flush/Close;
   full overhead including handler stack).
2. Replace confined SystemTags unbounded `Open(scratch)` with bounded component;
   classic interactive EXEC unchanged.
3. Verify on disposable WinUAE; FakeAmiga protocol; Apollo `-nostdlib` cross-build;
   remote CI.
4. Separate ApolloOS R10 verification plan — **no physical execution yet**.

AmiGent PRs #32 / #33 stay draft/unmerged until review accepts integration.

## 6. Stop condition for this document revision

Feasibility **accepted**; proceed to daemon integration review separately.
Physical contact, mint, production deploy, live EXEC, and Area C merge remain
out of scope. `resource_safe_ready()` remains **false**.
