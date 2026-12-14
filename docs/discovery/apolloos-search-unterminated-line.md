# ApolloOS C:Search — unterminated final line

> **Status:** Expected result prepared. Installed `C:Search` identified on 2026-12-14. One Search session on that date stopped during baseline memory measurement. The command was not run. Target `apollo-v4-sa-phys-1` is `RECOVERY_REQUIRED`.  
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

The repository publishes `Search.c` and does not publish a built `C:Search`. Local A4000 `C:Search` copies are Commodore `search 40.1 (12.4.93)`, SHA-256 `b3e70309e954ea4a27d2e83a900bd749e59f3759e4bb1f8cb1e6943646f7bf43`, and are a different command.

On 2026-12-14 one read of exactly `C:Search` was taken from the registered machine `apollo-v4-sa-phys-1` at `10.20.20.199:6801`. The pin fingerprint matched the registration. Disposition was admissible and was not locked. The connected peer certificate matched the authorised pin. No safety hold was cleared. The file is 8,856 bytes, SHA-256 `71948c64928ff9867a1c612a607464aecd1d39fef907390d3733484b93001eb5`, and contains `$VER: Search 42.4 (6.4.2008)`. No guest write and no command were sent. Search itself was not run.

Execution requires that SHA-256 to equal the digest sealed in a `confined_application` approval. A matching version string, and a baseline session, do not authorise the run.

## Authorisation required before any run

The approved operation is `confined_application`, bound to the workload digest and the registered endpoint. A baseline session cannot run it. Actual channel contact requires a genuine issued approval and active ownership, and that authority is revoked when the session ends. The read-only identification of `C:Search` does not admit the Shell route. The Shell runner is given the production channel helpers, and the screen-control connection's peer certificate is checked against the authorised pin. A safety hold is not cleared during channel operations. `PHYSICAL_APPLICATION_LIVE_CONTACT_ENABLED` stays false. A real socket opens only when that flag and the session's live-contact enablement are both set. Final memory measurement and result persistence sit inside the recovery boundary: a failure there is `RECOVERY_REQUIRED`. The 14-byte expectation and the 64-byte reclamation tolerance stay separate.

The installed digest is recorded above. On 2026-12-14, after Host CI succeeded for `f91a105dbea69848494cdd1193033438ef021d2d`, one `confined_application` session sealed that SHA-256. Live contact was enabled only for that call. A session sysinfo recorded `chip_free=12036376 B; fast_free=959509848 B; total_free=971546224 B`. The run retrieved `C:Search` and accepted it against the sealed digest, then the baseline memory measurement failed before the Shell route: TLS reported `tlsv1 alert decrypt error` and AmiGent testing mode stopped with `AMIGENT_TESTING_ERR=not_attempted`. No safety hold was cleared and the session was not repeated. Run `b08f1340-a363-4596-b058-c82121777c8d` is `RECOVERY_REQUIRED`. Functional `FAIL`. Route outcome `UNHANDLED`. Search was not executed.

That functional `FAIL` is the persisted classification of the communications exception. The Shell route had not started, and `prepare_owned_files` had not written `RAM:atest-apollo-behav`. The successful session sysinfo and the successful in-run `C:Search` read both used a command channel constructed with the roster identity, port 6801 and the explicit address `10.20.20.199`. The failed baseline measurement used that same constructor. The exception names the roster identity because that string is the channel's host label. `_bind_channel_helpers` had already connected the screen-control session and left it open; the `C:Search` read completed on its own command channel while that session was open. These records do not isolate a dial-target defect, and they do not support a connection-lifecycle code change. Live contact stays disabled. `recovery_verified` and `operator_confirmed` remain false.

Recovery follows the real-target procedure in [`docs/user/troubleshooting.md`](../user/troubleshooting.md) and [ADR-0005](../adr/0005-physical-recovery-and-deferred-automation.md). Run `b08f1340-a363-4596-b058-c82121777c8d` stays intact. The failed session retained no screen image: its files are the authorisation, the sysinfo refresh, the marker and `result.json`. The screen-control connection was opened, and no picture or UI tree was saved.

The last retained record that the dedicated `ATEST-FW` Shell was present is the expansion campaign at `2026-12-05T09:59:33Z` (`shell_residency.present` true, left resident). The only retained physical screenshots are from `2026-12-05T03:42Z` to `2026-12-05T03:47Z`. The shell window in those pictures is titled `ApolloOS Shell`. They are not from the failed session, and they do not show `ATEST-FW`. Nothing retained shows that dedicated Shell still present immediately before the 2026-12-14 failure.

The operator's console report on 2026-12-14 is: Workbench appears responsive; `ATEST-FW` is not visible; `RAM:atest-apollo-behav` is absent. That absence matches this run, which did not write the path. `ATEST-FW` is not a condition of recovery.

One recovery-only sysinfo then used a single command channel to `10.20.20.199:6801`, with the explicit address and the registered pin. The pin fingerprint matched. The connection failed before transmission with an SSL record layer failure, and the peer certificate was not read. There was no resume and no second attempt. Memory, reserve and communications status were not established. `recovery_verified` and `operator_confirmed` stay false, and `clear_taint` has not been called. Run `b08f1340-a363-4596-b058-c82121777c8d` stays intact. The Shell was not observed, because that read follows verified recovery. Search execution stays disabled.

A later physical application test captures the initial screen with the existing screen capture and verifies the dedicated `ATEST-FW` Shell before it stages fixtures.

The prepared case below waits until that clearance and a new authorisation. It is not an authorisation to contact the machine:

1. Read `C:Search` only. Stop unless its SHA-256 equals the digest sealed in the issued approval. A matching version string does not authorise the run.
2. Write the six-byte haystack to a `RAM:` file and run `Search FROM` that file `SEARCH needle`. Compare the captured stdout with the 14-byte fixture and record the command return.
3. Remove the `RAM:` file.

The disposable AmigaOS 3.1 image must not be used: its `C:Search` is the Commodore command. Phase 5 stays closed. No emulator session is part of this preparation.
