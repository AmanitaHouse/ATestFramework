# Phase 3 — ApolloOS R10 verification plan (revised)

> **Plan only.** Do **not** deploy or execute on the registered physical
> ApolloOS target. `resource_safe_ready()` stays false. No live EXEC on the
> physical target, mint, production daemon install, unrestricted MCP, or
> Area C merge.

## Two verification tracks (do not conflate)

| Track | Where | What it proves | What it does **not** prove |
| --- | --- | --- | --- |
| **A. Standalone native compatibility** | Disposable AmigaOS 3.1 WinUAE (and later ApolloOS only when authorised) | Bounded capture module + SystemTags FH semantics; Echo oracle availability | Integrated daemon wire behaviour; ApolloOS R10 |
| **B. Integrated daemon verification** | Disposable AmigaOS 3.1 WinUAE with private `bsdsocket_emu` loopback (`127.0.0.1:16801` only) | Real `c_exec` / `runner_main` / `send_output` path: exact bytes, flood, COMPRESS on/off, cleanup, timeout/orphan, interrupt, capture failures | ApolloOS R10; arbitrary-command resource safety; physical target readiness |

AmigaOS 3.1 emulator success on either track does **not** satisfy ApolloOS R10.

## Explicit exclusions

- **No classic unconfined EXEC (`arg=0` / T: capture) on the registered physical target.**
  Legacy interactive behaviour is verified only in the disposable emulator
  (track B classic path / non-confined smoke), never as a physical ApolloOS
  exercise.
- No contact with `10.20.20.199:6801` or the production/physical network during
  disposable protocol runs.
- Keep AmiGent PRs #32/#33 draft/unmerged until review acceptance.

## Track A — standalone (module / harness)

Harness + daemon-shaped smoke using `bounded_output_capture.h`:

- Finalize-before-materialise; post-flush `final_*` metrics; exact materialised bytes.
- Heap-owned capture (`AllocVec`); uncertain retain + admission gate.
- Budget admit / refuse-zero / Echo reserve accounting.
- External `C:Echo` oracle (Shell-internal Echo does not hit custom `SYS_Output`
  on AmigaOS 3.1). On ApolloOS, keep `C:Echo` **subject to command availability
  and independent oracle confirmation** before treating it as the accepted path.

## Track B — integrated daemon (native protocol)

Disposable WinUAE + `bsdsocket_emu` private host-emulator network only:

1. Short confined success with exact captured bytes + cleanup byte.
2. Finite flood → sticky overflow / `output limit` independent of command rc.
3. COMPRESS off and on parity for confined body + cleanup.
4. Timeout/orphan ownership (no use-after-free; post-orphan session still works).
5. Interrupted transfer / abrupt channel drop; reconnect succeeds.
6. Capture/materialisation failure surfaces (overflow / incomplete / uncertain)
   must not return ordinary successful EXEC results.

Retain sanitised evidence: OS/dos versions, binary SHA-256, per-case metrics,
protocol JSON, source association. No secrets from the physical key store.

## ApolloOS R10 (future, authorised only)

When an operator-authorised ApolloOS R10 session exists, re-run **track A then
track B** questions against Apollo dos.library / `-nostdlib` `amigentd.apollo`.
Still no classic unconfined EXEC on the physical target.

| ID | Question | Pass criterion |
| --- | --- | --- |
| A1 | Bounded capture open (handler Wait/UserData, MsgPort, FH) without hang? | Ready/dead ack; `pr_WindowPtr=-1` |
| A2 | Exact-limit + spanning DOS Write rejection? | Fail-closed like AmigaOS 3.1 |
| A3 | SystemTags SYS_Output + finalize→materialise? | Short rc preserved; exact bytes |
| A4 | Shell-internal vs external Echo on ApolloOS? | Documented; oracle independently confirmed |
| A5 | Sticky overflow independent of rc on confined wire? | Host sees `output limit` |
| A6 | Orphan/timeout ownership + uncertain retain? | Matches cleanup wire; no UAF |
| A7 | COMPRESS on/off parity? | Body + cleanup intact |
| A8 | Budget: 2×ceiling + stacks + bands + protocol? | Accounted; Echo reserve defined |
| A9 | Classic interactive EXEC unchanged in emulator? | T: path preserved (emulator only) |
| B1 | Integrated `c_exec`/`send_output` on disposable loopback? | Track B cases pass |

## Non-goals

- Flipping `resource_safe_ready()` without human acceptance.
- Claiming arbitrary-command resource safety from capture ceiling alone.
- Physical ApolloOS contact from this plan document's execution notes.

## Next gate (refined)

Before any integrated ApolloOS daemon work, review and accept the standalone native-harness proposal:

[`phase3-area-c-option-d-apolloos-standalone-harness-proposal.md`](phase3-area-c-option-d-apolloos-standalone-harness-proposal.md).

That proposal binds exact binaries/digests, authorised volatile staging, tiny finite output limits, resource reserve, termination, cleanup, and operator recovery. It excludes production daemon replacement and the full emulator failure matrix.
