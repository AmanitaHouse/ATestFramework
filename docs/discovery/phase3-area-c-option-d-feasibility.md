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

Branch (local AmiGent worktree, not merged): `spike/creq3-option-d-bounded-fh`
from `594a6ef`.

| Artefact | Role |
| --- | --- |
| `src/native/amiga/daemon/bounded_output_fh.h` | Counting Write sink: fail closed at ceiling; no partial accept |
| `tests/native/test_bounded_output_fh_harness.c` | Host-only Write-sequence tests (flood + exact fill + spanning Write) |
| `tests/native/amiga/bounded_output_fh_spike.c` | m68k compile/link smoke against Amiga types |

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

### Native SystemTags behaviour — **not verified**

No AmigaOS / ApolloOS / UAE runtime was available in this environment to:

- install a custom `FileHandle` (`fh_Type` MsgPort / `ACTION_WRITE`) as
  `SYS_Output`,
- run a flooding command under `SystemTags`,
- prove growth stops at N **during** execution while preserving short-command
  `rc` + output semantics (e.g. `Echo ATEST_ORACLE_OK`).

Therefore: option D remains the **best long-term candidate** (as PR #32
recommended), the **counting Write admission logic is host-feasible and
cross-builds**, but **C-REQ-3 is not closed**. Substituting host receive
limits, post-exec size checks, or timeouts would be false and is refused.

`resource_safe_ready()` must stay **false**.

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
