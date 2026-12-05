# Phase 3 — Area C option D feasibility (C-REQ-3)

> **Status:** Feasibility review. Reuses AmiGent draft PR #32 head
> `594a6ef71eb7f0b31c07267bae490001d1b6477c`
> (`feature/controlled-temporary-storage`). **No** Area C merge, **no**
> physical EXEC admission, **no** daemon deployment, **no** live target contact.
>
> Policy: **no physical EXEC exception.** General EXEC remains blocked until
> C-REQ-3 is honestly closed for resource-safe admission.

## 1. Starting point (reused, not restarted)

From draft PR #32 at `594a6ef`, already present and kept:

| Mechanism | Maps to | Reuse |
| --- | --- | --- |
| `AMIGENT_EXEC_SCRATCH` + `amigent_scratch_path_ok` / ram-handler check | Authorised RAM confinement | Keep |
| Exclusive `CreateDir` namespace `amigent-<id>/out`; collision refuses delete | Exclusive scratch ownership | Keep |
| `AMIGENT_EXEC_MAX_OUTPUT` / `max_bytes` wire field + post-send oversize refuse | Bound *after* run (not C-REQ-3) | Keep as wire clamp only |
| Trailing cleanup byte; dispose only `owned_*`; abandon on broken transfer | Verified cleanup / uncertain retain | Keep |
| Orphan handover + Ctrl-C; no channel touch after orphan | Interruption → uncertain cleanup | Keep |
| `tempstore.refuse_resource_safe_admission()` / `resource_safe_ready()==False` | Fail-closed resource-safe gate | Keep until option D proven on-target |
| `AMIGENT_TESTING` refuses classic `T:` EXEC; no reconnect/repeat in testing mode | Testing-mode semantics | Keep |
| Restricted / testing allowlists — **not** unrestricted MCP | Admission posture | Keep |

**Principal blocker (unchanged):** SystemTags `SYS_Output` writes an AmigaDOS
file for the whole command duration. Host timeouts, reply-size refusals and
post-receive checks are **not** hard runtime storage limits (PR #32 design
table; `tempstore.CREQ3_NOTE`).

## 2. Option D spike performed

AmiGent branch `spike/creq3-option-d-bounded-fh` from `594a6ef` (draft PR based
on Area C draft — **not** a merge of PR #32). See AmiGent draft PR #33.

| Artefact | Role |
| --- | --- |
| `src/native/amiga/daemon/bounded_output_fh.h` | Counting Write sink: fail closed at ceiling; no partial accept |
| `tests/native/test_bounded_output_fh_harness.c` | Host-only Write-sequence tests (flood + exact fill + spanning Write) |
| `tests/native/amiga/bounded_output_fh_spike.c` | m68k compile/link smoke against Amiga types |
| `tests/native/amiga/bounded_output_systemtags_harness.c` | Standalone SystemTags + DOS FileHandle packet-handler executable (not `amigentd`) |
| `docs/area-c/option-d-native-systemtags-harness.md` | Build/run procedure and prerequisites |

### Host evidence

```text
cc -DAMIGENT_BOUNDED_OUTPUT_HOST -I src/native/amiga/daemon \
   -o /tmp/test_bounded_output_fh tests/native/test_bounded_output_fh_harness.c
/tmp/test_bounded_output_fh
→ bounded_output_fh harness: ok
```

Demonstrates: cumulative accepted bytes never exceed `max_bytes` **during** a
simulated Write stream; oversize Write returns `-1` with `ERROR_DISK_FULL`
(221); subsequent Writes stay failed closed.

### Cross-build evidence

```text
m68k-amigaos-gcc -O2 -m68020 -noixemul -s \
  -o /tmp/bounded_output_fh_spike tests/native/amiga/bounded_output_fh_spike.c
→ exit 0 (Amiga Hunk binary produced)
```

### Cross-build of standalone SystemTags harness

```text
m68k-amigaos-gcc -O2 -m68020 -noixemul -s \
  -o out/bounded_output_systemtags_harness \
  tests/native/amiga/bounded_output_systemtags_harness.c
→ Amiga Hunk binary (cross-build ok)
```

Harness intent (native run required for C-REQ-3 credit): Echo oracle under
`SystemTags`; finite Write flood; sticky overflow; buffered flush respects
ceiling; modest capture allocation; safe close / outstanding packet drain;
no unbounded file `Open` for SYS_Output. Write failure is **not** equated with
verified command termination.

### Native SystemTags behaviour — **blocked pending runnable environment**

Local inventory found WinUAE (AmiKit) and AmigaOS 3.x folder images
(`A4000Test` / `A4000Dev`) plus Kickstart `amiga-os-310-a4000.rom`. No
automated, isolated, disposable headless runner was configured for this
harness in this session. **ApolloOS R10 is not assumed** compatible with that
AmigaOS 3.9 emulator path.

Therefore: deliver the **cross-built runnable harness** + documented procedure
(`docs/area-c/option-d-native-systemtags-harness.md`). Do **not** treat host
simulations as native verification. Do **not** contact the registered physical
ApolloOS target to resolve this dependency.

`resource_safe_ready()` must stay **false**. C-REQ-3 remains open.

## 3. Affected AmiGent files (spike)

| Path | Change |
| --- | --- |
| `src/native/amiga/daemon/bounded_output_fh.h` | **New** — ceiling Write sink |
| `tests/native/test_bounded_output_fh_harness.c` | **New** — host harness |
| `tests/native/amiga/bounded_output_fh_spike.c` | **New** — m68k compile spike |
| Existing `amigentd.c` / `tempstore.py` / `exec_scratch.h` | **Unchanged** in this spike |

## 4. Remaining blockers

1. **Native proof:** SystemTags + custom FH Write failure stops growth on
   AmigaOS 3.9 and ApolloOS R10 (PR #32 verification list).
2. **Daemon integration:** replace `Open(scratch)` SYS_Output path in
   `runner_main` with bounded FH; keep confined scratch ownership/cleanup.
3. **Semantics:** confirm Echo-scale commands under the ceiling still return
   `rc=0` and exact captured output; flooding commands fail closed without
   unbounded RAM growth.
4. **COMPRESS on/off** parity once streaming applies to bounded capture.
5. Only then flip `resource_safe_ready()` and consider ATestFramework
   resource-safe EXEC admission for the Echo oracle.

## 5. Smallest recommended implementation (next, still no physical EXEC)

1. Keep PR #32 draft unmerged; land option D work as incremental commits on
   that line after native harness proof.
2. Implement a minimal `ACTION_WRITE` FileHandle process in `amigentd` that
   calls `amigent_bounded_sink_write` and returns `ERROR_DISK_FULL` without
   accepting oversize bytes.
3. Add FakeAmiga **protocol** tests only for wire/cleanup — do **not** treat
   them as C-REQ-3 satisfaction.
4. Run native flooding + Echo cases on AmigaOS 3.9 and ApolloOS when a
   harness/target is authorised — still separate from ATestFramework physical
   mint.
5. ATestFramework: keep physical EXEC admission blocked; Echo oracle spec is
   ready ([`phase3-amiga-dos-echo-oracle.md`](phase3-amiga-dos-echo-oracle.md)).

## 6. Stop condition

Feasibility review only. Physical contact, mint, daemon deploy, live EXEC,
baseline rediscovery, unrestricted MCP, and general Area C merge are out of
scope.
