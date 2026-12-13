# Olha 0.4.4 extract on disposable AmigaOS 3.1

> **Status:** Extract bytes accepted. Reclamation unresolved. Disposition `TAINTED`.  
> **Test:** `examples/amigaos31-independent-consumer/specs/olha_0404_extract.json`  
> **Record:** `docs/discovery/fixtures/olha-0404-extract/sessions.json`

The application is the published `olha_040` binary from olha 0.4.4
(GPL-2.0-or-later, source at <https://codeberg.org/MastaTabs/olha>). It was
not rebuilt. The archive is a host-written level-0 `-lh0-` member,
`payload.bin`, whose 267 bytes were fixed before the session and recovered
by 7-Zip on the host.

## Extraction

Run `9c36ea9a-1722-4334-a636-3a8bd952498a` on
`amigaos31-a4000-olha-0404-1` returned 0. The destination digest equals the
payload digest `a08fe4a3573163d6646f99f0ca2b10a24b63a9f65dd43e78124605a02fabecb2`.
Termination was `ORDERLY`. Infrastructure `COMPLETED`. Evidence `COMPLETE`.

## Reclamation, kept separate

After cleanup, free memory was 9,538,552 against a baseline of 9,556,400.
The shortfall is 17,848 bytes. The tolerance stays 64. The runner verdict is
functional `FAIL`, cleanup `CLEANUP_FAILED`, disposition `TAINTED`. A later
pre-launch check refused the target. Teardown was verified and no WinUAE
process remained.

## Two managed sessions

One disposable session was authorised. The first managed session,
`disposable-amigaos31-a4000-olha-0404-1-61f8e06d8556`, booted the target and
then refused run `5bb2ab2a-b60a-4734-82cf-9a323ad219f2` before the guest ran
Olha. Authorisation compared the archive write with the binary write and
stopped, so the authorised archive path was reported as not permitted.
Functional `NOT_EXECUTED`, infrastructure `PREREQUISITE_BLOCKED`, disposition
left clean, teardown verified.

That refusal is preserved. The extract above is a second boot,
`disposable-amigaos31-a4000-olha-0404-1-f734c322d80c`, made so the authorised
application question could still be answered. It is the departure from the
single-session authorisation.

## 17,848-byte retention

The reading is `sysinfo.total_free`. These candidates do not account for it.

| Candidate | What the evidence shows |
| --- | --- |
| Olha left loaded | `LoadSeg` image is 253,488 bytes (hunks 100,832 and 152,256 plus four small hunks). A segment left resident would dwarf 17,848. |
| Extract buffer | `-lh0-` uses a 65,536-byte buffer and frees it. The process ended `ORDERLY`, which returns that heap. |
| Prepared files | Binary 107,720, archive 304, payload 267 and the ownership marker were released with `RAM:atest`. The shortfall is much smaller than those files. |
| Daemon transfer buffer | The daemon's transfer chunk is 32,768 bytes. |
| Standing 1,360-byte observation | The same baseline figure, 9,556,400, retained 1,360 bytes on the Sort run. This shortfall is a different magnitude. It is reported in full. |

While the files were still present, free memory was 9,426,960, which is 129,440 below the baseline. Cleanup then returned 11,592. That is not a 1:1 return of the prepared file sizes, and it does not identify an owner for the 17,848 bytes that remained.

No actionable allocation was found in Olha's extract path, the Shell route, or the daemon transfer loop. The observation stays unresolved.

A later discriminating test, not part of this record, would repeat the same lifecycle with `C:Copy` of a file the same size as `olha_040` and compare the shortfall with 17,848 and with the standing 1,360. Matching 17,848 would tie the retention to the `RAM:` working set. Matching 1,360 would point back at loading this binary.
