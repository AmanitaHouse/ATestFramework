# ApolloOS C:Search — unterminated final line

> **Status:** Expected result prepared. Confined physical lifecycle implemented offline. Live contact is not enabled. Not run on ApolloOS.  
> **Fixture:** `docs/discovery/fixtures/apolloos-search-unterminated-line/expected.json`  
> **Implementation:** [`workbench/c/Search.c`](https://github.com/ApolloTeam-dev/ApolloOS/blob/d08427416c7ce7676b06941d3a8994c9d05d69db/workbench/c/Search.c) at commit `d08427416c7ce7676b06941d3a8994c9d05d69db`, blob `e3359ecca093fb4722ad0ef7af1d5ae41a4a6d00`.

The subject is the ApolloOS command built from that file. The version string in the source is `$VER: Search 42.4 (6.4.2008)`. Commodore AmigaOS 3.1 `C:Search` is a different program and is not the oracle.

## Catalogue

The accepted native catalogue has 138 cases. Its `dos` cases exercise `dos.library` locks, reads and directories. Its `workbench` and `apps` cases exercise drawers, icons and windows. None of them invoke `C:Search`. The disposable file-utility route admits Sort, Copy and the Olha extract. `C:Search` is absent from that route as well. This fixture is an application test. It does not add a catalogue case.

## The case

The haystack is the six bytes `needle`, with no terminating newline. The command is one explicit file and the literal pattern `needle`, with no `ALL`, `NONUM`, `QUIET`, `QUICK`, `FILE`, `PATTERN`, `CASE` or `LINES`.

`FindString` reads the file into a buffer of `fib_Size + 1`. At end of file it writes a NUL after the last byte and treats that NUL as the end of the line. The line is therefore searched even though it has no `\n`. A match prints `Printf("%6lu ", line_count)` and then `Printf("%s\n", line)`. `line_count` starts at 1. One `FROM` argument that is not a wildcard leaves `print_names` clear, so the file name is not printed.

The independent expected stdout is these 14 bytes:

```text
     1 needle
```

with a single trailing `0x0A` from the format string, and no carriage return. The source returns `RETURN_OK` (0) when the pattern is found. That value is the command's return. It is not an `IF WARN` classification.

A final unterminated line that is longer than the read buffer is a different path: the length pre-scan records a line only at `\n`. This fixture stays on the small-file path, where the first allocation is `fib_Size + 1`.

## Distributed binary

The repository publishes `Search.c` and does not publish a built `C:Search`. Local A4000 `C:Search` copies are Commodore `search 40.1 (12.4.93)` and are not this command. The installed ApolloOS digest is therefore still unmeasured. Execution requires that SHA-256 to equal the digest sealed in a `confined_application` approval. A matching version string, and a baseline session, do not authorise the run.

## Authorisation required before any run

The approved operation is `confined_application`, bound to the workload digest and the registered endpoint. A baseline session cannot run it. The route uses the existing AmiGent channel helpers when live contact is enabled. `PHYSICAL_APPLICATION_LIVE_CONTACT_ENABLED` stays false, so that channel is refused and no socket is opened. Final memory measurement and result persistence sit inside the recovery boundary: a failure there is `RECOVERY_REQUIRED`. The 14-byte expectation and the 64-byte reclamation tolerance stay separate.

The remaining operational blocker is the installed digest. The narrow identification is one read-only retrieval of exactly `C:Search` on the registered endpoint, with no write, no Shell and no `amiga_exec`. After that digest is sealed, one `confined_application` authorisation is the Search run.

One physical ApolloOS session, and no other target, once contact is enabled:

1. Read `C:Search` only. Stop unless its SHA-256 equals the digest sealed in the issued approval. A matching version string does not authorise the run.
2. Write the six-byte haystack to a `RAM:` file and run `Search FROM` that file `SEARCH needle`. Compare the captured stdout with the 14-byte fixture and record the command return.
3. Remove the `RAM:` file.

The disposable AmigaOS 3.1 image must not be used: its `C:Search` is the Commodore command. The current physical route admits confined Echo, so this command needs its own authorisation before any contact. Phase 5 stays closed. No emulator session is part of this preparation.
