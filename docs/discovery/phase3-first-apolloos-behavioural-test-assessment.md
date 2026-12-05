# Phase 3 — first substantive ApolloOS behavioural test (assessment)

> **Status:** Assessment **accepted** as the next objective. Refined oracle:
> [`phase3-amiga-dos-echo-oracle.md`](phase3-amiga-dos-echo-oracle.md). Area C
> option D feasibility:
> [`phase3-area-c-option-d-feasibility.md`](phase3-area-c-option-d-feasibility.md).
> **Policy:** no physical EXEC exception; general EXEC remains blocked.
>
> **Prerequisite close-out:** First physical formal observation smoke accepted
> ([`phase3-physical-formal-observation-closeout.md`](phase3-physical-formal-observation-closeout.md)).
> That milestone is a **framework lifecycle / Observed enumeration** success, not
> an independently oracled ApolloOS behavioural result.

## 1. Why the focus changes

| Established | Still open |
| --- | --- |
| Formal physical lifecycle (lease → runner defer → finaliser) | Independently justified OS behaviour |
| Observed `amiga_list` / baseline / screen_text discovery trees | Any SUT oracle not derived from the observation under test |
| Smoke digests, privacy and admission architecture | Command execution, `T:`, cleanup ownership |

Repeating another integration-only smoke (path/recursion, empty-summary
presence, or “tool returned Observed”) would not advance ApolloOS validation.

## 2. Can existing read-only capabilities supply a behavioural oracle?

| Capability | Retained evidence | Independent behavioural oracle? |
| --- | --- | --- |
| `amiga_baseline` | Observed once (`44d9f78a-…`) | **No** for a new test — re-use is telemetry retention, not a fresh SUT assertion; re-running is forbidden refresh |
| `amiga_list` (`RAM:`, non-recursive) | Discovery + formal smoke | **No** — entry names / counts are not independently specified; smoke already forbids treating them as inventory correctness |
| `amiga_screen_text` (defaults-only) | Observed hooked text | **No** — screen bodies are environment- and redraw-dependent; no fixed ApolloOS behavioural expectation independent of the capture |
| `amiga_tasks` / `amiga_loaded` | Deferred (protocol) | Unavailable |

**Verdict:** Existing read-only Observed capabilities do **not** support a
meaningful first behavioural oracle without another integration-only smoke.
The smallest advance is a **bounded AmigaDOS command-output and return-code**
test.

## 3. Recommended test

### Name

`amiga_dos_echo_oracle` (working title) — one short synchronous AmigaDOS
`Echo` under authorised `amiga_exec`, asserting **return code** and **captured
stdout** against an independent CLI expectation.

### Exact contract (locked)

See [`phase3-amiga-dos-echo-oracle.md`](phase3-amiga-dos-echo-oracle.md).

| Field | Value |
| --- | --- |
| Operation | Exact `amiga_exec` with a single fixed command string |
| Command | `Echo ATEST_ORACLE_OK` |
| Expected `rc` | `0` |
| Expected stdout | Exact equality to `ATEST_ORACLE_OK` after trailing CR/LF/CRLF strip only |
| Anti-false-pass | Must not accept command-transcript equality (`Echo ATEST_ORACLE_OK`) or provider diagnostics |
| Execution context | AmiGent `SystemTags` redirected output — **not** interactive Shell CLI coverage |
| Formal path | Reuse `LifecycleRunner` + digest-bound specification + single-use physical authorisation + sole finaliser completion |

### Independent oracle (justification)

Authoritative AmigaDOS / ApolloOS `ECHO` documentation and AmigaOS return-code
tables establish the expectation independently of any ATestFramework
observation (full citations in the oracle document). AKB has no Echo entry;
this is not a measured AKB fact.

### Why not other candidates

| Candidate | Why not first |
| --- | --- |
| Assert retained baseline OS string | Not a new behavioural exercise; circular with prior observation |
| Assert formal smoke `entry_count` | Explicitly not an inventory oracle |
| Screen-text token match | Content not independently specified; privacy-sensitive |
| `amiga_run` native binary | Larger staging surface; needs upload + FPU checks + stronger cleanup |
| `amiga_job` / async | Extra channels, priority, PIPE: residuals |
| Workbench UI click/type | Far beyond CLI; unrestricted UI injection |

## 4. Prerequisites — necessary vs broader

### Necessary for this Echo/`rc` test

| Prerequisite | Why this test needs it | Notes |
| --- | --- | --- |
| Live `T:` destination independently established as `RAM:` (or equivalent non-persistent assign) | `amiga_exec` / daemon `EXEC` creates `T:amigentd-exec-*` scratch | Must **not** use EXEC to discover `T:`; operator-assisted `Assign` remains acceptable ([`amigent-capability-requirements.md`](amigent-capability-requirements.md) B-REQ-3) |
| Testing-compatible provider mode (no automatic reconnect/repeat/follow-up) | Communications-loss must not silently re-run AmigaDOS | Candidate Stage 2 runtime path already used; production sibling `1.4.0` is insufficient |
| Exact-argument single-use authorisation for one `amiga_exec` command | Prevent command substitution / second op | Mirror list/formal observation exact-contract pattern; `AMIGENT_READ_ONLY` excludes `amiga_exec` today — needs an explicit testing allowlist or assessed unrestricted-mode gate |
| Ownership + interruption policy | Who owns the `T:` scratch; timeout → Ctrl-C / hold; no retry | Align with Area A markers already Observed on the bootstrap path |
| Cleanup verification | Confirm daemon scratch removal after successful body delivery | Minimum: post-exec evidence that `T:amigentd-exec-*` for this run is gone (or fail → hold) |
| RAM / output budget | Tiny stdout only; refuse oversized capture | Fail closed if capture exceeds a fixed small bound |
| Formal lifecycle reuse | Digest-bound spec, lease, deferred runner completion, finaliser sole owner | Avoid a parallel discovery runner |

### Broader future requirements (**not** required to begin designing this one test)

| Broader item | Defer |
| --- | --- |
| Full Area C general resource-safe capture for arbitrary `SystemTags` workloads (C-REQ-3 hard runtime bounds) | Needed before **general** EXEC admission; Echo may still be blocked by current park policy until a **narrow** exception is explicitly accepted |
| `amiga_run` / native ApolloCrossDev binaries / `RAM:atest` staging trees | Later vertical-slice items |
| Automated non-`EXEC` volume/assign tooling | Nice; operator `T:` confirmation suffices for Echo |
| `amiga_tasks` / `amiga_loaded` / environment discrimination | Separate |
| Verified operational baseline | Separate; not claimed by Echo |
| Workbench graphical suite | Separate |

### Policy on Area C / EXEC

**No physical EXEC exception.** General EXEC remains blocked. Resume only the
minimum Area C work needed for C-REQ-3 (option D feasibility:
[`phase3-area-c-option-d-feasibility.md`](phase3-area-c-option-d-feasibility.md)).
Host-side formal specification / FakeAmiga fixtures may proceed offline; live
mint waits on honest `resource_safe_ready()`.

## 5. Smallest implementation path (after assessment acceptance)

Ordered, reuse-first; stop for review between steps:

1. **Host-only model:** add a formal op (e.g. `observe_amiga_dos_command` /
   `amiga_dos_exec`) with assertions `return_code_equals` +
   `output_contains`, public evidence without ambient noise secrets; refuse
   redirects and multi-line scripts at validation.
2. **Simulated + FakeAmiga:** LifecycleRunner PASS/FAIL/timeout/hold cases with
   Simulated provenance only (same spine as observation increments).
3. **Operator `T:` record:** durable pre-evidence that `T:` assigns to `RAM:`
   (operator-assisted), bound into the session volatile digest — no EXEC probe.
4. **Narrow EXEC admission design:** exact-command authorisation class;
   document whether it is a parked-Area-C exception or waits on Area C subset.
5. **Physical proposal only after** (1)–(4) and explicit operator approve —
   one session, no discovery refresh, no baseline refresh.

Out of scope for that path: redesign of disposition/queue ADRs; another
readonly discovery programme; daemon redeploy solely to enable Echo.

## 6. Stop condition

This document stops at **assessment review**. No mint, no physical contact, no
Area C code, no EXEC enablement, and no repeated formal smoke.
