# Phase 3 — next functional-test increment (assessment)

> **Assessment accepted; simulated and isolated increments merged** (PR #21 /
> PR #23 → `main`). Formal `observe_directory_listing` on the existing
> `LifecycleRunner` spine (simulated fixtures + isolated AmiGent/FakeAmiga).
> Acceptance: [`phase3-simulated-observation-acceptance.md`](phase3-simulated-observation-acceptance.md),
> [`phase3-isolated-observation-acceptance.md`](phase3-isolated-observation-acceptance.md).
> Next assessment (not implemented):
> [`phase3-physical-formal-observation-assessment.md`](phase3-physical-formal-observation-assessment.md).
> No physical contact, operational mint, discovery re-capture, daemon deploy,
> EXEC, or Area C work.

## 1. Current host spine (reusable)

| Layer | Location | Role today |
| --- | --- | --- |
| Test specification | `src/atestframework/model/`, `examples/tests/*.json` | Declarative JSON → `TestDefinition` |
| Validation | `src/atestframework/validate/` | Fail-closed ops / paths / caps |
| Adapter protocol | `src/atestframework/adapt/protocol.py` | `TargetAdapter` lifecycle surface |
| Simulated target | `src/atestframework/adapt/simulated.py` | Fictional `SimulatedAdapter` + faults |
| Restricted AmiGent | `src/atestframework/adapt/amigent/adapter.py` | Discovery tools (`discover_*`); parallel to lifecycle ops |
| MCP simulation | `src/atestframework/adapt/mcp/simulated.py` | Offline FakeAmiga-shaped baseline/list/TEXT payloads |
| Lifecycle runner | `src/atestframework/lifecycle/runner.py` | Nine-stage formal run |
| Evidence / results | `evidence/`, `results/` | Progressive persist; independent outcome dimensions |
| Orchestration | `orchestrate/queue.py` | Sequential per-target queue |
| Acceptance | `tests/acceptance/test_observation_*.py`, `test_host_runner.py` | Simulated observation (R81–R84) + Increment 1 |
| Isolated AmiGent e2e | `tools/isolated_amigent_integration/`, `tests/unit/test_isolated_e2e_acceptance.py` | Framework→FakeAmiga baseline scenarios (Simulated) |

**Gap closed (simulated):** lifecycle expresses AmiGent-shaped read-only
directory observation under `SimulatedAdapter`. **Remaining gap:** restricted
discovery vs formal lifecycle still need an isolated provider bridge (next
assessment).

## 2. Distinctions

### Implement and verify now (simulated)

- Extend `KNOWN_OPS` / `SimulatedAdapter` with read-only observation ops that
  return **public summaries only** (reuse mapping/privacy helpers and MCP
  simulated payloads).
- Extend assertions/evidence kinds for collection_kind, empty_text, entry/window
  counts, provenance_tier — never raw screen/listing bodies in public fixtures.
- One example JSON test + acceptance coverage through existing
  `LifecycleRunner` / `DispositionStore` / `RunResult` path.
- Keep `write_scope: none` for this slice (no RAM: mutation, no cleanup of
  owned scratch required beyond current no-op patterns).

### Requires physical verification later

- That the same observation contract yields Observed provenance on the ApolloOS
  target under single-use admission (already demonstrated as **discovery**, not
  as lifecycle-driven formal tests).
- Environment discrimination (CLI vs Workbench) and operator-facing baseline
  documentation completeness.

### Depends on Area C / live `T:` / resource bounds / cleanup

- Any `RAM:atest/` staging, `amiga_exec` / native run, resource-safe capture,
  cleanup verification of target scratch, and the Phase 3 vertical-slice items
  that mutate the target.
- Do **not** gate this increment on Area C.

### Reuse as-is

- `LifecycleRunner` stages 1–9, admission gates, disposition taint, evidence
  bundle, outcome taxonomy (`FunctionalVerdict` /
  `InfrastructureOutcome` / `CleanupDisposition`).
- `SimulatedAdapter` fault injection and `tests/acceptance/test_host_runner.py`
  patterns.
- `map_amiga_*` + `public_summary` / privacy helpers; MCP simulated TEXT/DIR
  fixtures; isolated e2e opcode discipline (do not reopen EXEC opcodes).

## 3. Recommended concrete increment

**Name:** Simulated read-only observation slice (host-only Phase 3 step 1)

**Intent:** Teach the existing formal runner one AmiGent-shaped read-only test
that asserts on public discovery summaries, advancing toward an ApolloOS
regression suite **without** another parallel admission stack and without
physical contact.

### Files likely affected

| Path | Change |
| --- | --- |
| `src/atestframework/model/types.py` | Add observation ops + assertion/evidence kinds |
| `src/atestframework/validate/validate.py` | Admit new ops under `write_scope: none`; refuse mutating args |
| `src/atestframework/adapt/simulated.py` | Implement observation ops via in-memory fixtures |
| `src/atestframework/lifecycle/runner.py` | Only if evidence/assertion dispatch needs a hook (prefer zero churn) |
| `examples/tests/observe_readonly_pass.json` | New example definition |
| `tests/acceptance/test_host_runner.py` (or sibling) | Acceptance: pass + privacy (no raw bodies in persisted evidence) + one fault path |
| Optional: thin helper importing `screen_text_privacy.public_summary` / list public fields | Avoid duplicating redaction rules |

**Out of scope for this increment:** physical admission, `RestrictedAmigentAdapter`
lifecycle bridge, Area C, EXEC, tasks/loaded, redesign of queue/ADR surface.

### Acceptance criteria

1. Example test completes stages 1–9 under `SimulatedAdapter` with
   `infrastructure=COMPLETED`, `functional=PASS`, cleanup not requiring target
   mutation (`CLEANUP_NOT_REQUIRED` or equivalent existing clean path).
2. Persisted evidence contains public observation summaries only; fixtures and
   acceptance asserts absence of raw screen/listing bodies.
3. Unknown/mutating observation arguments fail closed at validation.
4. Existing Increment 1 acceptance suite remains green; no new physical
   contact code paths.
5. Documentation records Simulated verification only (not Observed; not
   verified operational baseline).

### Verification plan

1. Unit: validation admit/refuse matrix for new ops/args.
2. Acceptance: `pytest tests/acceptance/` including the new example via CLI
   and/or `LifecycleRunner`.
3. Host CI (Linux + Windows) green on the PR.
4. Manual review checklist: no Area C symbols opened; no physical mint hooks;
   privacy canaries for screen-text paths if those helpers are reused.

## 4. Why this increment (and not others)

| Alternative | Why not now |
| --- | --- |
| Repeat physical baseline/list/screen_text | Forbidden; evidence already retained |
| Bridge physical admission into LifecycleRunner | Larger redesign; still no functional SUT assertions |
| Start EXEC / `RAM:atest` vertical slice | Blocked on Area C + live `T:` |
| New parallel “discovery runner” | Duplicates Increment 1 spine |
| Extend isolated AmiGent e2e only | Valuable, but stays outside declarative test specs / outcome taxonomy |

## 5. Stop condition

Implementation of this assessed increment is **complete** (PR #21). Further work
requires a new assessment (isolated AmiGent / FakeAmiga observation bridge) or a
separate physical admission design — not implied here.
