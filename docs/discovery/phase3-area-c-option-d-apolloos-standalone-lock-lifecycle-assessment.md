# ApolloOS standalone — load-drawer lock lifecycle assessment (host-only)

> **No target contact.** Evidence and source inspection only.
> Do **not** treat “stale AmigaDOS lock” as the default explanation.
> Do **not** reboot to conceal a reproducible execution-lifecycle defect.
> No additional development in this note.

## 1. Question

Was the exclusive lock on empty `RAM:atest-apollo-load` caused by a
failure of **our** procedure to terminate a process or release a resource,
rather than an unexplained stale lock?

## 2. What ALL PASS does and does not prove

| Proved by `sa-harness-out.txt` | Not proved |
| --- | --- |
| Harness functional cases completed | Harness **process** exit as a separate observation |
| Harness reported `cleanup ok: namespace absent` for **`RAM:atest-apollo-standalone`** | Host load-drawer (`RAM:atest-apollo-load`) lock released |
| Capture teardowns printed on the success path | Child `sa-echo` / `sa-flood` tasks gone (beyond harness `SystemTags` rc) |
| Redirected file contained final `ALL PASS` line | Shell output FH closed (only inferred) |
| | Second Shell’s CurrentDir |
| | Shell **window** actually destroyed after close click |

**ALL PASS is functional completion of the harness body, not a process-termination oracle.**

## 3. Retained evidence (ordered)

### 3.1 Invoke and Shell prompt return

Invoke (host):

```text
RAM:atest-apollo-load/bounded_output_physical_standalone_harness ATTEST_RAM >RAM:atest-apollo-load/sa-harness-out
```

`CLEANUP_DIAG.json` screen_text (Shell process **7**):

```text
7.ApolloOS:System> RAM:atest-apollo-load/... >RAM:atest-apollo-load/sa-harness-out
7.ApolloOS:System> dir c:new#?
…
7.RAM Disk:> cd RAM:
7.RAM Disk:>
```

**Inference:** Shell 7 returned to an interactive prompt after the harness
line (further commands were typed). That is evidence the **Shell-synchronous
command finished** from Shell’s point of view — not a separate `amiga_tasks`
or process-list confirmation that the harness task is absent.

### 3.2 Output redirection / load contents

| Fact | Evidence |
| --- | --- |
| Redirect target readable | Host `O1` read 840 bytes including `ALL PASS` |
| Load drawer later empty | `CLEANUP_DIAG` / cleanup runs: `load_list: []` |
| Empty drawer not deletable | Repeated AmiGent delete: *“object is in use (another program has it open for writing…)”* |

On AmigaDOS, that exclusive-in-use class for a **directory** commonly means
another process still holds an **exclusive lock** — especially **CurrentDir**
on that drawer. File contents can often be removed while the drawer lock
remains; deleting the drawer itself then fails. That matches this pattern.

### 3.3 Second Shell — never content-verified

| Window | Title | Notes |
| --- | --- | --- |
| `06001c18` | ApolloOS Shell | Process **7** text observed; later prompt `7.RAM Disk:>` |
| `060ccd30` | ApolloOS Shell | Same geometry as front Shell; **no** process banner / prompt in any retained `screen_text` |

`060ccd30` was already present in `SCREEN_PROBE.json` **before** the successful
harness invoke. Its CurrentDir was **never** observed.

Unlock attempts that clicked both windows by geometry largely hit the same
pixels (overlapping). Depth-cycle later activated `060ccd30` and recorded one
`cd RAM:` observe/Return as ok (`CLEANUP_DEPTH.json`); **delete still failed
immediately afterward**. So either that Shell was not the lock owner, or
CurrentDir release was not actually achieved despite the typed `cd`.

### 3.4 Shell closure — requested, not confirmed

| Action | Evidence | Confirmed gone? |
| --- | --- | --- |
| Close-gadget click (`CLEANUP_DEPTH` / close-all script) | Coordinates logged | **No** — no post-close `ui_tree` showing Shell ids absent |
| Close-all script | TLS fail-closed before final verify | **No** |

**Shell closure was requested, not verified.**

### 3.5 Host runner lifecycle gap

`shell_route_runner` after `O1` deletes load artefacts and expects load absent.
Recorded objective steps stop at `O1`; outcome was host `CLEANUP-FAIL` on
`RAM:atest-apollo-load` (in use). The runner does **not**:

- wait for / assert Shell prompt return,
- assert harness task absence,
- assert redirect path closed,
- assert CurrentDir left the load drawer,
- confirm window destruction.

Harness namespace cleanup (`RAM:atest-apollo-standalone`) is only attested by
harness stdout text, not by a host post-condition list in the objective
`steps` after `O1`.

## 4. Source inspection (harness)

Success-path harness (`_r98_write_standalone_harness.py` / tip binary):

- Children via `SystemTags` (`C:Echo`, staged writer); parent checks `rc`, then
  `finalize` / `amigent_bounded_capture_release` on the ALL PASS path.
- `NP_CloseOutput, FALSE` applies to the **bounded capture** FH (parent
  finalizes) — not to the Shell’s `>sa-harness-out` redirect.
- Owned cleanup deletes **`RAM:atest-apollo-standalone`** only, then claims
  `cleanup ok: namespace absent`. It does **not** own or unlock
  `RAM:atest-apollo-load` (host staging drawer).

So a live harness/child left behind would be a defect — but **stdout ALL PASS
plus Shell 7’s next prompt** argue the synchronous harness/`SystemTags` path
completed. That still leaves **other** CurrentDir holders unruled-out.

## 5. Likely lock owner (from evidence, ranked)

1. **Most likely — a live process with CurrentDir on `RAM:atest-apollo-load`**
   - Fits exclusive “open for writing” on an **empty** drawer.
   - Primary candidate: **Shell `060ccd30`** (never prompt-verified; cwd unknown
     until a single unverified-quality `cd` attempt that did not unlock delete).
   - Alternate: another CLI/handler not bound to an observed window
     (not evidenced directly; not excluded because tasks were never listed).

2. **Less likely — Shell 7**
   - Prompt shows `7.RAM Disk:>` after `cd RAM:` — inconsistent with still
     holding CurrentDir on `atest-apollo-load` unless prompt and CurrentDir
     diverged (not evidenced).

3. **Less likely as first assumption — “stale lock with no living owner”**
   - Possible after abnormal termination, but **we never verified termination
     of all candidates**. Calling it stale would conceal the verification gap.

4. **Harness success-path zombie**
   - Possible in principle; weakened by Shell 7 prompt return + ALL PASS file
     completeness. Not positively excluded (no task list).

5. **AmiGent channel Examine**
   - `list_dir` on the empty drawer succeeded; typical Examine locks are
     shared. Unlikely sole explanation for exclusive “writing” wording, but
     not instrumented.

## 6. Lifecycle verification deficiency (record)

**Deficiency:** The autonomous Shell-route / cleanup procedure did **not**
verify process and resource release for the staging drawer. Specifically
missing, for this session:

| Check | Status |
| --- | --- |
| Harness task absent after invoke | **Not verified** (inferred only) |
| Child `sa-echo` / `sa-flood` absent | **Not verified** host-side |
| Shell redirect FH closed | **Not verified** (inferred from prompt + readable then deletable file) |
| Every Shell’s CurrentDir left `RAM:atest-apollo-load` | **Not verified** for `060ccd30`; only prompt-based for process 7 |
| Shell window destruction after close | **Not verified** (click only) |
| Host delete of load drawer after unlock | **Failed**; owner still exclusive |

Until those are observed, the responsible conclusion is:

> **Likely lock owner: a still-living CurrentDir holder on
> `RAM:atest-apollo-load` (most plausibly the second, content-unverified Shell),
> not a demonstrated stale lock.**

Reboot remains a recovery option only under a **new** authorisation that
admits it as recovery — not as a substitute for fixing lifecycle verification.

## 7. Implications (no development here)

- Keep milestone **open** / cleanup **UNCLEAN**.
- Do not rewrite ALL PASS.
- Recovery operation (when authorised):
  [`phase3-area-c-option-d-apolloos-standalone-lock-recovery.md`](phase3-area-c-option-d-apolloos-standalone-lock-recovery.md).
- **Future tests (mandatory before cleanup):** verified process/command
  termination, output-redirection closure, and resource/CurrentDir release —
  plus verified Shell termination (`EndShell` + window absence) when the
  session opened Shells. Close-gadget-only is insufficient. Do not assume
  delete failure means “stale lock”.
