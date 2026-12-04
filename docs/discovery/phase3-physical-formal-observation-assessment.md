# Phase 3 — first physical formal directory observation (design assessment)

> **Status:** **Design accepted**; host implementation **accepted and merged**
> (PR #25 → `main` `694808d`; R89–R91). See
> [`phase3-physical-formal-observation-acceptance.md`](phase3-physical-formal-observation-acceptance.md)
> and [`phase3-physical-formal-observation-implementation.md`](phase3-physical-formal-observation-implementation.md).
> **Does not authorise** operational mint, real physical contact, repeated
> discovery, daemon deployment, EXEC, Area C, or verified operational baseline.
> First physical smoke remains at operational proposal review.
>
> **Prerequisite accepted:** Isolated formal observation on `LifecycleRunner`
> ([`phase3-isolated-observation-acceptance.md`](phase3-isolated-observation-acceptance.md)).

## 1. Objective

Define a **bounded** path to execute one formal `observe_directory_listing`
JSON test against the **registered ApolloOS physical target**, producing
honest **Observed** (or correctly refused) lifecycle outcomes — without
re-capturing baseline telemetry, without nesting discovery `RunResult` trees,
and without falsely labelling a physical adapter as fictional.

Reuse, without redesign:

- Exact non-recursive `amiga_list` admission (`path="RAM:"`, `recursive=False`)
- Retained reconciled Observed baseline (readonly-discovery pre-evidence model)
- Pinned candidate runtime, TLS binding, single-use authorisation, durable exclusion
- `LifecycleRunner` assertion / evidence / outcome taxonomy (R81–R84)
- Shared `classify_provider_failure` + `ClassifiedLifecycleError` hold semantics (R88)

## 2. Distinctions

| Kind | Intent | Functional expectation |
| --- | --- | --- |
| **First physical smoke** | Prove formal lifecycle + physical list admission + Observed provenance wiring once | Prefer assertions that pass when listing **completes with integrity** (e.g. path/recursive/empty-or-not structure), **not** a fixed entry count drawn from prior discovery |
| **Substantive ApolloOS behavioural regression** | Later; assert OS/layout properties that are independently specified | Requires a separately justified oracle (operator-declared expected public summary, or a second independent observation channel) — **out of scope for the first smoke** |

Do **not** treat the previously Observed RAM: listing’s public entry count
(historically four in local operational evidence) as an invariant or as the
oracle for the same observation under test. That figure is time-local discovery
evidence, not a digest-bound test expectation.

## 3. Concrete design proposal

### 3.1 Adapter posture (honest non-fictional)

Today `admit_capabilities` refuses `caps.fictional is False`
(“non-fictional adapter refused in host-only increment”), and
`LifecycleRunner` currently stamps stage-3/7 baseline evidence with
`fictional: True`. The isolated adapter correctly advertises `fictional=True`.

**Proposal:** a new thin `PhysicalFormalObservationAdapter` (name TBD) that:

1. Sets `physical_contact_allowed() → True` only when a **consumed single-use
   physical authorisation / claim** is bound for this run.
2. Advertises `CapabilitySet(..., fictional=False)` with Observed-capable
   provenance for listing evidence.
3. Is admitted only through an **explicit physical formal-observation gate**
   (new or extended admit path) that checks: disposition CLEAN/admissible,
   authorisation present and unconsumed until launch, retained Observed
   baseline pre-evidence validated, pinned runtime/TLS binding match.
4. **Never** bypasses the fictional refusal by lying (`fictional=True` while
   contacting hardware).

### 3.2 Exactly one physical `amiga_list`

| Lifecycle stage | Physical behaviour |
| --- | --- |
| 1–2 | Capability/resource admission from **authorisation + retained baseline / registration**, not a fresh probe tool storm |
| 3 `capture_baseline` | **No** `amiga_baseline` tool call. Project retained Observed baseline into `BaselineSnapshot` / public baseline evidence with honest provenance (`observed` / retained-run association). Refuse if retained evidence missing, mismatched, or not Observed. |
| 4 prepare | Empty only |
| 5 execute | Exactly one `observe_directory_listing` → exactly one admitted `amiga_list(path="RAM:", recursive=False)` |
| 6–7 | Assertions + observation-only public evidence (R84) |
| 8–9 | Non-mutating cleanup not required; record result; consume authorisation |

Wire budget: **zero** baseline opcodes from this run; **one** DIR (plus the
usual channel/compress bookkeeping already accepted for list sessions).

### 3.3 Historical baseline at lifecycle admission

Reuse `ReadonlyDiscoveryPreEvidence` / retained baseline association rules from
Stage 2 list contracts:

- Bind proposal → approval → claim → this lifecycle `run_id`
- Validate retained baseline run id, Observed provenance_source, registration /
  framework_target_id, and observation-time association rules already documented
- Do **not** refresh console O7/O8 or re-bootstrap solely for telemetry
- Surface retained baseline as stage-3 evidence with an explicit
  `retained_observed_baseline: true` (or equivalent) public marker — never as a
  fresh capture

### 3.4 One authoritative claim and evidence tree

- One lifecycle `DispositionStore` run directory owns public evidence
- Do **not** nest a parallel discovery `RunResult` writer as the formal result
- Physical raw/normalised list bodies remain **local operational** under the
  session layout; lifecycle public tree keeps observation summaries only
- Single-use launch consumption coincides with provider start for the list op

### 3.5 Digest-bound canonical specification

| Artefact | Binding |
| --- | --- |
| Test JSON | Canonical bytes digest in the approval/proposal (path, recursive, assertions, evidence kinds) |
| Permitted op | Immutable `amiga_list` args `{path:"RAM:", recursive:false}` + machine selector |
| Assertions (smoke) | Independently justified: e.g. `observation_path_equals=RAM:`, `observation_recursive_equals=false`, and either `observation_empty_directory_equals` **chosen by operator from a source other than this run’s listing**, or omit entry-count assertions for the first smoke |
| Assertions (regression, later) | Separate contract; oracle must not be “whatever this observation returns” |

Recommended first smoke: **omit** `observation_entry_count_equals` (and any
emptiness assertion that would require knowing RAM: contents). Treat
infrastructure COMPLETED + durable public observation with bound path/recursive
as the smoke success criterion; functional PASS only on the path/recursive
assertions that do not encode inventory state.

### 3.6 Provenance and outcome independence

- Listing provenance_tier/source must reflect **Observed** physical restricted
  observation (not `simulated_*` / `isolated_amigent_fakeamiga`)
- Functional / infrastructure / cleanup / evidence_completeness remain
  independent axes (R84)
- Uncertainty / interrupt / held / conflicting markers → `ClassifiedLifecycleError`
  with durable disposition; **no** retries, reconnects, or automatic recovery

### 3.7 Autonomy after approval

Align with ADR-0011 autonomous readonly policy: continuous console supervision
not required after explicit operator approval and claim. Provider lifetime and
operation budgets match existing list-session limits (≤120 s provider / ≤60 s op
unless a new contract tightens them).

## 4. Safety boundaries

| Boundary | Rule |
| --- | --- |
| Admission | Exact `RAM:` + `recursive=False` only; refuse SYS:/workspace/`RAM:atest` |
| Fiction gate | Physical adapter must not set `fictional=True` to enter lifecycle |
| Baseline | No fresh `amiga_baseline` in this run |
| Auth | New single-use readonly formal-observation contract; prior list/screen/baseline auths remain consumed |
| Mutation | `write_scope: none`; empty prepare/cleanup |
| Hold | Conservative refuse-further on uncertainty; queue suspend when durable non-CLEAN |
| Privacy | Public lifecycle evidence: no entry names / formatted listings / provider error text |
| Scope | No EXEC, Area C, tasks/loaded, screen_text, recursive list, other volumes |

## 5. Affected files (when implementation is later authorised)

| Path | Change |
| --- | --- |
| `src/atestframework/admit/gates.py` | Explicit physical formal-observation admission (replace blanket fictional refusal for this authorised path only) |
| `src/atestframework/lifecycle/runner.py` | Stop hardcoding `fictional: True` on baseline evidence; honour adapter/provenance |
| `src/atestframework/adapt/amigent/physical_formal_observation_adapter.py` *(new)* | Non-fictional adapter; retained baseline projection; one list |
| `src/atestframework/adapt/amigent/physical_authorisation.py` / admission | Formal-observation operation class + digest of test JSON + list args |
| `src/atestframework/adapt/observation.py` | Allow Observed physical provenance sources for public observation |
| `examples/tests/observe_directory_listing_physical_ram_smoke.json` *(new)* | Smoke assertions without inventory oracle |
| `tests/...` | Offline refusal tests; no live physical in ordinary CI |
| `docs/discovery/phase3-physical-formal-observation-assessment.md` | This assessment → acceptance later |

**Out of scope now:** implementing those files; minting; physical contact.

## 6. Acceptance criteria (for a future implementation PR)

1. Ordinary host CI green; no physical jobs in CI.
2. Offline/unit proof: fictional gate cannot be bypassed; retained-baseline-only
   stage 3; exactly one list allowance; digest mismatch refuses before transmit.
3. After separate operator mint + approval: one physical smoke run yields
   Observed public observation, independent outcome axes, consumed auth, CLEAN
   or correctly held disposition.
4. No fresh baseline tool call; DIR transmitted at most once; no retries.
5. Documentation records smoke vs regression distinction and non-claims.

## 7. Verification plan

1. Unit: admit gate matrix; retained baseline projection; provenance allowlist.
2. Offline: simulated physical-shaped failures (comms, held, identity) through
   `ClassifiedLifecycleError` + durable disposition.
3. Host CI on the implementation PR only.
4. Single authorised physical smoke (manual operator session) — sanitised
   close-out; local raw evidence.
5. Checklist: no EXEC; no admission widening; no inventory oracle from prior
   Observed count; no fictional mislabel.

## 8. Carry-forward hardening (not merge blockers for isolated increment)

Recorded before physical use; **do not** reopen PR #23:

1. **Provider startup failure classification** — Deferred launch failures
   (`start()` / pid / net-ns) should map through the shared classifier /
   `ClassifiedLifecycleError` path with durable disposition, not ad-hoc
   `LifecycleBridgeError` text alone.
2. **Failure-path privacy across the full persisted tree** — Extend harness /
   acceptance checks beyond result messages and selected metadata to **all**
   public artefacts under the run evidence directory (and public fixture
   publication), ensuring canaries and provider text cannot appear in any
   persisted public JSON.

## 9. Why this shape (and not others)

| Alternative | Why not |
| --- | --- |
| Re-run Stage 2 discovery list as the “formal test” | Bypasses LifecycleRunner assertion/evidence contract |
| Call `amiga_baseline` again “for freshness” | Violates retained-baseline reuse; redundant contact |
| Assert entry_count=4 from prior Observed list | Circular / stale oracle; not independently justified |
| Set `fictional=True` on a physical adapter | Falsifies admission; forbidden |
| Full behavioural regression in the first session | Needs a separate oracle and contract |

## 10. Stop condition

**Design assessment accepted.** Host-side implementation may proceed under the
boundaries in this document (offline + isolated FakeAmiga physical-path
verification only). No real physical contact, operational mint, repeated
discovery, daemon deployment, EXEC, or Area C until a separate operational
session contract is approved after implementation merge.
