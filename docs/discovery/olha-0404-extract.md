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
`amigaos31-a4000-olha-0404-1` completed. The confined script recorded an
`IF WARN` classification of 0, meaning the command stayed below `WARN`. That
value is not a numeric `$RC`. The destination digest equals the payload
digest `a08fe4a3573163d6646f99f0ca2b10a24b63a9f65dd43e78124605a02fabecb2`.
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
`disposable-amigaos31-a4000-olha-0404-1-f734c322d80c`. It is the departure
from the single-session authorisation. A prerequisite refusal exhausts the
session budget. It does not permit an automatic replacement boot.

## 17,848-byte retention

The reading is `sysinfo.total_free`. While the files were still present, free memory was 9,426,960, which is 129,440 below the baseline. Cleanup recovered 111,592 bytes, to 9,538,552. The shortfall that remained is 17,848. The prepared files total 108,310 bytes. The recovery is near that total and does not identify an owner.

The comparisons below do not explain the shortfall. They also do not conclusively exclude the candidates: a fragment of any of them can still sit inside 17,848 bytes.

| Candidate | Comparison |
| --- | --- |
| Olha left loaded | The `LoadSeg` image is 253,488 bytes. A fully resident segment would be larger than the shortfall. A fragment is not excluded. |
| Extract buffer | `-lh0-` uses a 65,536-byte buffer and the source frees it. Orderly process exit would return that heap. A residue is not excluded. |
| Prepared files | The files and `RAM:atest` were released. Their 108,310 bytes are larger than the shortfall. A `RAM:` allocator residue is not excluded. |
| Daemon transfer buffer | The transfer chunk is 32,768 bytes, which is larger than the shortfall. A retained fragment is not excluded. |
| Standing 1,360-byte observation | The Sort run on baseline 9,556,400 retained 1,360 bytes. This shortfall is a different magnitude and is reported in full. That difference does not exclude a shared environmental component. |

The observation stays unresolved. A `C:Copy` control of a file the same size as `olha_040` is deferred until there is a concrete diagnostic need.
