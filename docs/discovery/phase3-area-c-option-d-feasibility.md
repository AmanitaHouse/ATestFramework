# Phase 3 — Area C option D feasibility (C-REQ-3)

> **Status:** Native AmigaOS 3.1 feasibility **passed** for the standalone
> SystemTags harness (R92/R93) on a disposable WinUAE A4000Test copy.
> Reuses AmiGent draft PR #32 head
> `594a6ef71eb7f0b31c07267bae490001d1b6477c`
> (`feature/controlled-temporary-storage`). **No** Area C merge, **no**
> physical EXEC admission, **no** daemon deployment, **no** live target contact.
>
> Policy: **no physical EXEC exception.** General EXEC remains blocked until
> C-REQ-3 is honestly closed for resource-safe admission (daemon integration
> + ApolloOS R10 still open). **`resource_safe_ready()` stays false.**
>
> **Do not** treat AmigaOS emulator success as ApolloOS R10 verification.

## 1. Starting point (reused, not restarted)

From draft PR #32 at `594a6ef`, already present and kept:

| Mechanism | Maps to | Reuse |
| --- | --- | --- |
| `AMIGENT_EXEC_SCRATCH` + `amigent_scratch_path_ok` / ram-handler check | Authorised RAM confinement | Keep |
| Exclusive `CreateDir` namespace `amigent-<id>/out`; collision refuses delete | Exclusive scratch ownership | Keep |
| `AMIGENT_EXEC_MAX_OUTPUT` / `max_bytes` wire field + post-send oversize refuse | Bound *after* run (not C-REQ-3) | Keep as wire clamp only |
| Trailing cleanup byte; dispose only `owned_*`; abandon on broken transfer | Verified cleanup / uncertain retain | Keep |
| Orphan handover + Ctrl-C; no channel touch after orphan | Interruption → uncertain cleanup | Keep |
| `tempstore.refuse_resource_safe_admission()` / `resource_safe_ready()==False` | Fail-closed resource-safe gate | Keep until option D proven on-target **and** daemon-integrated |
| `AMIGENT_TESTING` refuses classic `T:` EXEC; no reconnect/repeat in testing mode | Testing-mode semantics | Keep |
| Restricted / testing allowlists — **not** unrestricted MCP | Admission posture | Keep |

**Principal blocker (narrowed):** SystemTags `SYS_Output` can be a counting
custom FileHandle that fails closed at a Write ceiling (proven on AmigaOS 3.1
emulator). Host timeouts and post-receive checks remain insufficient alone.
Daemon `runner_main` still uses unbounded `Open(scratch)` until integrated.

## 2. Option D spike performed

AmiGent branch `spike/creq3-option-d-bounded-fh` (draft PR #33).

| Artefact | Role |
| --- | --- |
| `src/native/amiga/daemon/bounded_output_fh.h` | Counting Write sink: fail closed at ceiling; no partial accept |
| `tests/native/test_bounded_output_fh_harness.c` | Host-only Write-sequence tests |
| `tests/native/amiga/bounded_output_fh_spike.c` | m68k compile/link smoke |
| `tests/native/amiga/bounded_output_systemtags_harness.c` | R92/R93 standalone SystemTags + DOS FH harness (not `amigentd`) |
| `tests/native/amiga/bounded_flood_writer.c` | Finite SystemTags flood writer |
| `docs/area-c/option-d-native-systemtags-harness.md` | Build/run procedure |

### Host evidence

```text
cc -DAMIGENT_BOUNDED_OUTPUT_HOST -I src/native/amiga/daemon \
   -o /tmp/test_bounded_output_fh tests/native/test_bounded_output_fh_harness.c
/tmp/test_bounded_output_fh
→ bounded_output_fh harness: ok
```

### Cross-build evidence

```text
m68k-amigaos-gcc -O2 -m68020 -noixemul -s \
  -o out/bounded_output_systemtags_harness \
  tests/native/amiga/bounded_output_systemtags_harness.c
m68k-amigaos-gcc ... -o out/bounded_flood_writer tests/native/amiga/bounded_flood_writer.c
→ Amiga Hunk binaries (exit 0)
```

Harness SHA-256 (native run binary):
`4fd554be310299024ef6399bf56a18e69daed714399bb7f33fb858c7ca10597b` (7940 bytes).

### Native SystemTags behaviour — AmigaOS 3.1 (WinUAE) **PASS**

Disposable isolated copy of A4000Test (originals untouched). Network /
`bsdsocket_emu` / `sana2` / unrelated host dirs disabled. Interactive WinUAE
run; auto-quit via `uae-configuration SPC_QUIT` after harness.

| Field | Evidence |
| --- | --- |
| OS | Kickstart 40.68, Workbench 40.42 |
| dos.library | 40.3 (harness: version=40 revision=3) |
| Result | `ALL PASS` |
| Termination | `R92-harness-start` → `R92-harness-done`; WinUAE exited |
| Full stdout | [`phase3-area-c-option-d-native-harness-out.txt`](phase3-area-c-option-d-native-harness-out.txt) |
| Run notes | [`phase3-area-c-option-d-native-run.md`](phase3-area-c-option-d-native-run.md) |

R92 corrections exercised: handler-owned MsgPort/signal; ready/dead handshake;
documented FH buffer fields; Close owns FH; snapshot-before-Close; conservative
free on unacked shutdown; `pr_WindowPtr=-1` (no disk-full requester hang).

R93 corrections exercised: exact-limit and spanning rejection via DOS `Write`;
finite `bounded_flood_writer` via SystemTags; sticky overflow independent of
command rc (`flood_writer rc=10`); Echo oracle (`C:Echo ATEST_ORACLE_OK`,
cap=16, trailing LF stripped); separate store/dosbuf/handler-band accounting;
NIL: required; per-case metrics retained.

**Not claimed:** ApolloOS R10; daemon integration; `resource_safe_ready()==true`.

## 3. Affected AmiGent files (spike)

| Path | Change |
| --- | --- |
| `src/native/amiga/daemon/bounded_output_fh.h` | **New** — ceiling Write sink |
| `tests/native/test_bounded_output_fh_harness.c` | **New** — host harness |
| `tests/native/amiga/bounded_output_fh_spike.c` | **New** — m68k compile spike |
| `tests/native/amiga/bounded_output_systemtags_harness.c` | R92/R93 SystemTags harness |
| `tests/native/amiga/bounded_flood_writer.c` | **New** — finite flood writer |
| Existing `amigentd.c` / `tempstore.py` / `exec_scratch.h` | **Unchanged** |

## 4. Remaining blockers

1. **ApolloOS R10 native proof** (separate from AmigaOS 3.1 emulator).
2. **Daemon integration:** replace `Open(scratch)` SYS_Output in `runner_main`
   with bounded FH; keep confined scratch ownership/cleanup.
3. **COMPRESS on/off** parity once streaming applies to bounded capture.
4. Only then flip `resource_safe_ready()` and consider ATestFramework
   resource-safe EXEC admission for the Echo oracle.

## 5. Smallest recommended implementation (next, still no physical EXEC)

1. Keep PR #32 draft unmerged; continue option D on the spike line after review.
2. Integrate bounded FH into `amigentd` behind tests; no production deploy yet.
3. Authorise ApolloOS R10 harness/target separately — still no physical mint.
4. ATestFramework: keep physical EXEC admission blocked; Echo oracle spec is
   ready ([`phase3-amiga-dos-echo-oracle.md`](phase3-amiga-dos-echo-oracle.md)).

## 6. Stop condition

Native feasibility result review. Physical contact, mint, daemon deploy, live
EXEC, baseline rediscovery, unrestricted MCP, and general Area C merge remain
out of scope. `resource_safe_ready()` remains **false**.
