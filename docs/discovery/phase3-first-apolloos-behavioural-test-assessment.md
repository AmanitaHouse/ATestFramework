# Phase 3 — first substantive ApolloOS behavioural test (assessment)

> **Status:** Assessment for review. **No** physical contact, operational mint,
> repeated discovery, fresh baseline, EXEC, daemon deployment, or Area C
> implementation is authorised by this document.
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

### Exact intended contract (illustrative)

| Field | Value |
| --- | --- |
| Operation | Exact `amiga_exec` with a single fixed command string |
| Command | `Echo ATEST_ORACLE_OK` (no redirection, no wildcards, no volume writes) |
| Expected `rc` | `0` |
| Expected output | Contains the exact token `ATEST_ORACLE_OK` (and no requirement on ambient banner text beyond that containment) |
| Timeout | Short hard host budget (≤ existing baseline_operation-scale; fail closed) |
| Writes | None intended by the command itself; only daemon `T:amigentd-exec-*` scratch as documented for `EXEC` |
| Formal path | Reuse `LifecycleRunner` + digest-bound specification + single-use physical authorisation + sole finaliser completion (same ownership pattern as formal observation) |

### Independent oracle (justification)

AmigaDOS CLI semantics for `Echo`: print the argument text and return success
(`rc=0`) when the command runs. That expectation is **independent of the
observation under test** (it is not derived from a prior `amiga_list` /
screen capture / baseline field). ApolloOS inherits AmigaDOS command behaviour
for C: CLI utilities; the knowledge base does not presently encode an Echo
entry, so the oracle is stated as **classic AmigaDOS CLI behaviour to be
confirmed Observed on ApolloOS by this test**, not as a measured AKB fact.

A second, optional negative half (separate session): a deliberately unknown
command name expecting a non-zero AmigaDOS failure/`WARN` class `rc` — only if
the positive Echo path is accepted first.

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

### Policy honesty on Area C

AmiGent Area C remains **parked**; ATestFramework currently keeps **general
EXEC blocked** ([`amigent-capability-integration.md`](amigent-capability-integration.md)).
This assessment does **not** implement Area C. Before any live Echo mint, a
separate decision must choose one of:

1. **Narrow exception:** admit only the exact Echo command under documented
   tiny capture bounds + `T:=RAM:` + cleanup verification, without claiming
   general Area C satisfaction; or
2. **Wait:** unblock only after the minimum Area C subset that covers short
   `SystemTags` capture with hard bounds is honestly available.

Until that decision, host work may prepare the **formal specification /
assertion / FakeAmiga EXEC fixture path** offline only.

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
