# Phase 3 — isolated AmiGent / FakeAmiga observation bridge (assessment)

> **Status:** **Assessment accepted; implementation accepted and merged**
> (PR #23 → `main` `9562719`; reviewed tip `e155fcf`; R81–R88). Acceptance:
> [`phase3-isolated-observation-acceptance.md`](phase3-isolated-observation-acceptance.md).
> Reuses the accepted simulated observation contract
> ([`phase3-simulated-observation-acceptance.md`](phase3-simulated-observation-acceptance.md))
> against the pinned isolated AmiGent → FakeAmiga path
> ([`isolated-amigent-integration.md`](isolated-amigent-integration.md)).
> Sanitised FakeAmiga rehearsals (PASS + post-DIR loss):
> [`fixtures/phase3-isolated-observation/`](fixtures/phase3-isolated-observation/).
>
> **Does not claim:** Physical contact, Observed provenance, operational mint,
> discovery re-run, daemon deployment, EXEC, or Area C readiness.
>
> **Hard boundary:** Do **not** relax the existing physical / restricted
> `amiga_list` admission (`path=RAM:`, `recursive=False`) merely to support the
> fictional simulated fixture path `RAM:atest/fixture/`.

## 1. Objective

Demonstrate the same provider-independent operation and assertions
(`observe_directory_listing` + observation_* assertions + directory-listing
evidence) through a **second** `TargetAdapter` implementation whose listing
counts come from **actual provider-derived synthetic FakeAmiga listing text**,
mapped through existing `map_amiga_list` / public-observation helpers — not from
in-memory fixture integers.

Reuse, without redesign:

- `LifecycleRunner` stages 1–9, authoritative snapshot / no-recapture (R81–R84)
- Observation validation, assertion evaluation, evidence persistence, outcome taxonomy
- `RestrictedAmigentAdapter` list/baseline mapping and admission
- Isolated provider admission (`open_isolated_amigent_stdio_exchange`) and Increment 4 FakeAmiga harness

## 2. Distinctions

| Layer | Provenance / meaning |
| --- | --- |
| SimulatedAdapter fixtures | In-memory counts; `provenance_source=simulated_adapter` |
| This increment | Isolated actual AmiGent + FakeAmiga wire listing; still **Simulated verification** (`CapabilityTier.SIMULATED_VERIFICATION`); distinct `provenance_source` (e.g. `isolated_amigent_fakeamiga`) |
| Physical Observed RAM: list | Already closed; must not be re-run or claimed here |

## 3. Smallest necessary adapter bridge

**Recommend:** a thin new `TargetAdapter` (working name
`IsolatedAmigentObservationAdapter`) that **composes** the existing restricted
discovery exchange / mapping stack, rather than teaching
`RestrictedAmigentAdapter` the full lifecycle protocol or nesting a second
discovery `RunResult` inside lifecycle.

| Lifecycle surface | Bridge behaviour |
| --- | --- |
| `probe_capabilities` | Advertise `obs.directory_listing` plus whatever baseline/resource caps the harness already asserts; `fictional=True` for FakeAmiga |
| `read_resources` | Prefer values already obtained from a **single** stage-3 `amiga_baseline` mapping; do not invent a second baseline call |
| `capture_baseline` | One admitted `amiga_baseline` via existing map; public baseline payload shape already used by stage 3/7 |
| `prepare` / `cleanup` | Empty ops only for this slice (`write_scope: none`) |
| `execute` | Exactly one `observe_directory_listing` with **`path=RAM:`**, `recursive=false` → one admitted `amiga_list` → extract → `map_amiga_list` → **public** observation only |
| `signal_stage` | Contact/fault hook for communications-loss (reuse exchange interrupt / hold semantics where already mapped) |
| `fetch_evidence` | Unused for observation consolidate (runner uses snapshot + stage-3 baseline); may remain a no-op or stage contact only |
| Transfer / persist OK | Host-side flags as today |

**Avoid:** re-entering `discover_ram_list()`'s full discovery exclusion / parallel
result writer as the lifecycle evidence path. Prefer a **lifecycle-owned**
evidence bundle; call lower-level exchange+map helpers (or a narrow internal
method) so durable public evidence stays under R84 rules.

## 4. Mapping restricted listing → formal observation

Existing pieces:

1. MCP extract (`list_extract`) → formatted listing string (+ empty flag).
2. `map_amiga_list(..., path="RAM:", recursive=False)` → `ProviderIndependentListing`
   (entries, unparsed lines, formatted body — **sensitive**).
3. New/extended helper: `public_directory_listing_observation_from_listing(listing)`
   that copies **only** public fields: path, recursive, empty_directory,
   `entry_count=len(entries)`, `unparsed_line_count=len(unparsed_lines)`,
   provenance tier/source, interpretation limits, redaction flags.

Fail closed (integrity / `SETUP_FAILED` / `NOT_EXECUTED`), never functional FAIL:

- Malformed MCP envelopes / mapping errors
- Non-`RAM:` or recursive requests (admission + bind)
- Unparsed lines when exact count/emptiness assertions are present (same rule as simulated)
- Missing observation on execute

Public evidence must never retain `formatted_listing`, `entries`, `entry_names`,
or raw lines (R83/R84 canaries apply unchanged).

## 5. Honest provenance

Extend observation constructors/validators to admit **two** Simulated-verification
sources without coercion:

| `provenance_tier` | `provenance_source` | Meaning |
| --- | --- | --- |
| `simulated` *(existing)* or align to `simulated_verification` | `simulated_adapter` | In-memory fixture |
| `simulated_verification` | `isolated_amigent_fakeamiga` | Actual provider + FakeAmiga under Increment 4 isolation |

**Refuse** `observed` / physical sources on this bridge. Do not blur FakeAmiga
with ApolloOS Observed trees. Documentation and evidence must state Simulated
verification only.

*Note:* today's observation module hard-codes `simulated` /
`simulated_adapter`. The bridge increment must widen that allowlist deliberately;
do not silently coerce FakeAmiga evidence into the in-memory source string.

## 6. Prerequisites and baseline without unnecessary target ops

Minimal provider traffic for one PASS run:

1. Isolation + sealed provider admission (existing Increment 4 gates).
2. **One** `amiga_baseline` at stage 3 → resources + public baseline evidence.
3. **One** `amiga_list(path=RAM:, recursive=False)` at stage 5 → authoritative
   observation snapshot.

No prepare mutations, no cleanup mutations, no nested discovery session claiming
a separate functional verdict, no screen-text / tasks / loaded, no EXEC opcodes.

If baseline fields needed for stage 2 admission can be satisfied from the same
stage-3 capture (runner order today captures baseline after resource checks),
keep stage 2 using host-configured minima (`min_free_bytes: 0`) so FakeAmiga
memory figures are not load-bearing for this slice.

Opcode discipline: retain Increment 4 baseline-permitted set for the baseline
call; list uses DIR only. **No** `OP_EXEC`. Tripwire / boundary checks remain
mandatory for any actual-provider harness run.

## 7. Preserve R81–R84 semantics

| Rule | How the bridge must behave |
| --- | --- |
| Authoritative snapshot | Validate+bind listing observation before durable stage-5 persist; stage 6 asserts only that snapshot |
| No recapture | Stage 7 consolidates snapshot + stage-3 baseline; do not re-call `amiga_list` |
| Observation-only public execute evidence | Framework metadata + observation; drop generic MCP/adapter strings |
| Privacy | Sensitive listing bodies stay out of public evidence (local-only if retained for debug, never in public payloads) |
| Conservative failure | Mapping/comms/malformed → infrastructure integrity paths; assertion mismatch alone → functional FAIL |

## 8. Same JSON against both adapters?

| Aspect | Verdict |
| --- | --- |
| Same op / assertion kinds / evidence kinds / `write_scope: none` | **Yes** — provider-independent contract |
| Identical path literal | **No** for the current simulated example (`RAM:atest/fixture/`) — restricted admission is **`RAM:` only**; do not widen admission for a fixture path |
| Identical entry-count assertion | Only if FakeAmiga's synthetic `RAM:` listing yields a **stable, documented** count and the SimulatedAdapter also fixtures `RAM:` to that count |

**Recommendation:** keep
`examples/tests/observe_directory_listing_pass.json` for SimulatedAdapter.
Add a sibling example (e.g.
`observe_directory_listing_isolated_ram_pass.json`) with `path: "RAM:"` and
assertions matching the **documented FakeAmiga** listing (empty or fixed synthetic
entries). Optionally later converge SimulatedAdapter onto a `RAM:` fixture so one
JSON can dual-run — still without changing AmiGent admission.

Do **not** put provider-specific fields in the JSON. Adapter selection remains a
harness / CLI concern outside the test document.

## 9. Isolation, opcodes, acceptance coverage

### Isolation / admission

- Run only inside verified Increment 4 boundary (`unshare -Urmn` + live boundary check).
- Sealed `open_isolated_amigent_stdio_exchange`; pinned revision/tree/digest.
- `AMIGENT_TESTING=1`, `AMIGENT_READ_ONLY=1`, loopback FakeAmiga, fictional roster.
- `physical_contact_allowed` remains false.

### Acceptance matrix (minimum)

| Case | Expected |
| --- | --- |
| PASS | Stages complete; functional PASS; public observation matches FakeAmiga-derived counts; provenance_source isolated; no sensitive bodies in evidence |
| Functional FAIL | Wrong entry_count assertion; infrastructure COMPLETED; observation still durably present |
| Malformed listing / mapping error | Integrity → NOT_EXECUTED + SETUP_FAILED (or existing equivalent); no fabricated observation |
| Communications loss / hold / interrupt mid-list | Taint + infrastructure communications path; queue suspend semantics preserved where applicable |
| Path other than `RAM:` / recursive true | Validation or admission refuse before wire |
| Ordinary host CI | Unit/adapter tests with **offline** SimulatedMcpExchange fixtures; actual FakeAmiga e2e stays out of ordinary CI (Increment 4 pattern) |

### Out of scope

Physical mint, TLS physical path, relaxing RAM: admission, EXEC, Area C,
`amiga_screen_text` / tasks / loaded, daemon deployment, repeating Observed
discovery.

## 10. Concrete proposal — files likely affected

| Path | Change |
| --- | --- |
| `src/atestframework/adapt/observation.py` | Admit isolated Simulated-verification provenance; `from_listing` public mapper |
| `src/atestframework/adapt/amigent/observation_bridge.py` *(new, thin)* | Compose exchange → list/baseline → public observation / BaselineSnapshot |
| `src/atestframework/adapt/amigent/lifecycle_adapter.py` *(new)* | `TargetAdapter` implementing the table in §3 |
| `src/atestframework/adapt/amigent/adapter.py` | Prefer extract shared helpers only if needed; avoid lifecycle nesting |
| `examples/tests/observe_directory_listing_isolated_ram_pass.json` | Sibling example (`path=RAM:`) |
| `tools/isolated_amigent_integration/run_observation_lifecycle_e2e.py` *(new)* | Harness: isolation → adapter → `LifecycleRunner` → assert evidence |
| `tests/unit/test_observation_bridge.py` | Mapping / provenance / refuse non-RAM: |
| `tests/acceptance/test_observation_isolated_offline.py` | Offline SimulatedMcpExchange PASS/FAIL/malformed/comms |
| `docs/discovery/phase3-isolated-observation-bridge-assessment.md` | This assessment (accepted; see acceptance record) |

**Out of scope files:** physical authorisation/admission, Area C, EXEC allowlists.

## 11. Acceptance criteria (when implemented)

1. Offline acceptance green on host CI for fixture-backed bridge behaviour.
2. Isolated e2e (manual / `run_all`-style, not ordinary CI) shows lifecycle PASS with
   FakeAmiga-derived public observation and honest isolated provenance.
3. Functional FAIL and malformed/comms paths classified correctly; R84 canaries
   still clean.
4. No change to `amiga_list` admitted args; no physical contact code paths opened.
5. Documentation records Simulated verification only; SimulatedAdapter example
   remains valid.

## 12. Verification plan

1. Unit: public mapper from listing; provenance allowlist; path bind to `RAM:`.
2. Acceptance (offline MCP): PASS, FAIL, malformed, communications loss.
3. Host CI green on the implementation PR.
4. Isolated harness once under Increment 4 boundary; retain sanitised fixtures if useful.
5. Manual checklist: no EXEC opcodes; no admission widening; no Observed claims.

## 13. Why this increment (and not others)

| Alternative | Why not now |
| --- | --- |
| Physical lifecycle bridge | Needs new session contract; not this assessment |
| Widen `amiga_list` to `RAM:atest/...` | Forbidden — relaxes physical/restricted boundary for a fixture |
| Only extend Increment 4 discovery e2e | Does not exercise formal JSON + LifecycleRunner evidence taxonomy |
| Redesign evidence system | Out of scope; R84 already closed for observation |

## 14. Stop condition

Assessment accepted. Implementation proceeds as a host-isolated PR. No physical
contact, operational mint, repeated discovery, daemon deployment, EXEC, or
Area C.
