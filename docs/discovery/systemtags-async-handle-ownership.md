# SystemTags asynchronous file-handle ownership

> **Status:** Independently verified against published AmigaDOS / dos.library
> documentation (not ApolloExplorer-specific).  
> **Date:** 2026-12-06  
> **Decision basis:** Independently verified observations + documentation cites

## Purpose

Record AmigaDOS handle-ownership rules for `System()` / `SystemTags` so test
launchers and session-owned process helpers do not double-close streams under
`SYS_Asynch`. This note stays in ATestFramework as infrastructure guidance;
consumer application protocol knowledge remains in consumer repositories.

## Documented rules (AmigaDOS / dos.library)

Sources consulted:

- AmigaOS 3.x autodoc `SystemTagList` /
  [developer.amigaos3.net SystemTagList](https://developer.amigaos3.net/autodocs/dos.library/SystemTagList.html)
- AmigaOS Documentation Wiki —
  [Executing External Programs](https://wiki.amigaos.net/wiki/Executing_External_Programs)
- Secondary synthesis:
  [Shell Internals — System()](https://man.sr.ht/~zenlor/amiga/dos/shell-internals.md)
- Practitioner confirmation:
  [Hyperion forum — asynchronous SystemTags filehandles](https://forum.hyperion-entertainment.com/viewtopic.php?t=5150)

### Synchronous (`SYS_Asynch` false, non-NULL command)

- `SystemTags` does **not** close caller-supplied `SYS_Input` / `SYS_Output`.
- The caller retains ownership and must `Close` those handles after return if
  the caller opened them.

### Asynchronous (`SYS_Asynch` true)

- `SystemTags` **takes ownership** of the supplied input and output handles and
  **closes them when the spawned shell exits**.
- The parent must **not** `Close` those handles after a successful asynchronous
  launch. Doing so risks double-close / use-after-close faults, including
  AmigaOS Software Failure requesters.
- Asynchronous mode also warns against accidentally defaulting to the parent's
  interactive `Input()` / `Output()`; supply dedicated streams (commonly
  `NIL:`) that the child is allowed to own.

### Related caveats

- Do not pass the same `FileHandle` for both input and output.
- `Close` of the same handle twice is undefined / crash-prone.
- Do not close the process's own `Input()` / `Output()` / `ErrorOutput()`
  handles; their creator owns them.

## Implication for ATestFramework launchers

Any session-owned helper that starts a background program via:

```c
SystemTags(command, SYS_Input, in, SYS_Output, out, SYS_Asynch, TRUE, TAG_DONE);
```

must treat `in` / `out` as **transferred** on success. Parent-side `Close(in)` /
`Close(out)` after async launch is incorrect against AmigaDOS documentation and
is a strong infrastructure hypothesis for Software Failure class faults (for
example `#80000008`) observed after successful protocol exchanges.

Correct patterns include:

1. Open dedicated `NIL:` (or other) handles, pass them with `SYS_Asynch, TRUE`,
   and **do not close them in the parent** after a successful launch; or
2. Prefer API variants / helpers that document handle transfer explicitly for
   the AmigaOS version under test.

## Non-claims

- This note does **not** assert that any one consumer application is the root
  cause of a given Software Failure.
- It does **not** authorise physical ApolloOS contact or EXEC expansion.
- Product-specific shutdown protocols remain consumer concerns; the framework
  lifecycle contract requires independent health, termination, filesystem, and
  reclaim evidence regardless of launcher choice.
