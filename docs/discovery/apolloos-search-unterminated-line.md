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

The repository publishes `Search.c` and does not publish a built `C:Search`. There is no GitHub release asset, and no ApolloOS disk image was found locally. The installed command's size and SHA-256 are therefore unmeasured. The expected result applies only after `Version` on that file shows `$VER: Search 42.4 (6.4.2008)`.

## Authorisation required before any run

The confined physical lifecycle can identify a binary, stage this fixture, run the sealed `C:Search` command on the dedicated `ATEST-FW` Shell, retrieve the `IF WARN` classification and clean the owned directory. `PHYSICAL_APPLICATION_LIVE_CONTACT_ENABLED` stays false, so none of that runs against the machine until a later authorisation enables contact. A version mismatch stops before the fixture is written. The 14-byte expectation and the 64-byte reclamation tolerance stay separate.

One physical ApolloOS session, and no other target, once contact is enabled:

1. Read `C:Search` only. Record `Version` and the file's SHA-256 and length. Stop if the version string is not `$VER: Search 42.4 (6.4.2008)`.
2. Write the six-byte haystack to a `RAM:` file and run `Search FROM` that file `SEARCH needle`. Compare the captured stdout with the 14-byte fixture and record the command return.
3. Remove the `RAM:` file.

The disposable AmigaOS 3.1 image must not be used: its `C:Search` is the Commodore command. The current physical route admits confined Echo, so this command needs its own authorisation before any contact. Phase 5 stays closed. No emulator session is part of this preparation.
