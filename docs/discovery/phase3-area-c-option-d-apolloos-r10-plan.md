# Phase 3 — ApolloOS R10 bounded-capture verification plan

> **Plan only.** Do **not** deploy or execute on the registered physical
> ApolloOS target yet. `resource_safe_ready()` stays false. No live EXEC,
> mint, or production daemon install.

## Purpose

Separate the remaining compatibility and resource-safety questions that
AmigaOS 3.1 WinUAE success does **not** answer for ApolloOS R10.

## Preconditions (when authorised)

1. Draft AmiGent spike with bounded confined EXEC (PR #33 line) reviewed.
2. Operator-authorised ApolloOS R10 session (not assumed by this plan).
3. Isolated scratch under attested `RAM:` / ram-handler rules already used by
   Area C draft.
4. External `C:Echo` (or ApolloOS-documented Echo that hits `SYS_Output`) and a
   finite flood writer on the target path.

## Questions to answer

| ID | Question | Pass criterion |
| --- | --- | --- |
| A1 | Does `-nostdlib` `amigentd.apollo` open bounded capture (handler Wait/UserData, MsgPort, FH fields) without hang? | Ready/dead ack; no requester hang (`pr_WindowPtr=-1`) |
| A2 | Exact-limit + spanning DOS `Write` rejection under Apollo dos.library? | Same fail-closed semantics as AmigaOS 3.1 harness |
| A3 | SystemTags `SYS_Output` + `NP_CloseOutput FALSE` + NIL: error stream? | Short command rc preserved; capture bytes materialised |
| A4 | Shell-internal vs external Echo on ApolloOS? | Documented finding; oracle path chosen deliberately |
| A5 | Sticky overflow independent of command rc under confined EXEC wire? | Host sees `output limit` / equivalent when tripped; rc not forged |
| A6 | Orphan/timeout: no use-after-free; owned-only dispose; uncertain retain? | Matches Area C cleanup wire bytes |
| A7 | COMPRESS on/off parity for confined body + cleanup byte? | FakeAmiga-equivalent packing on real link |
| A8 | Overhead: store + DOS buf + 4096 handler stack + process/FH bands fit policy? | Measured / accounted; no silent under-count |
| A9 | Classic interactive EXEC (non-confined) unchanged? | T: path behaviour preserved |

## Explicit non-goals of the first ApolloOS run

- Flipping `resource_safe_ready()` without human acceptance of A1–A9.
- Claiming arbitrary-command resource safety from capture ceiling alone.
- Unrestricted MCP or Area C merge.

## Evidence to retain

OS/dos.library versions; daemon binary digest; per-case metrics (packets,
accepted/rejected, overflow, rc, cleanup); termination/orphan markers.
