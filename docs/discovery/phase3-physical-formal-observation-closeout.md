# Phase 3 close-out — first physical formal observation smoke

> **Sanitised operational conclusion.** No directory entry names, raw listings,
> TLS pin material, or reusable operational secrets. Counts, digests,
> associations and provenance only.

## Milestone

| Item | Status |
| --- | --- |
| Host implementation | Merged on `main` as PR #25 (`694808dd…`); R89–R91 accepted |
| Docs / inventory update | Merged on `main` as PR #26 (`4c84a836…`) |
| Physical session | One authorised `formal_observation` smoke |
| Run / session | `8dcc16da-4808-49a5-a5ff-10cd0b819354` / `sess-phys1-formal-obs-1` |
| Authorisation | `auth-phys1-formal-obs-1` (real operator issuance; consumed) |
| Classification | **Observed** directory enumeration (`restricted_physical_observation`) |
| Ten operational criteria | **All met** |
| Verified operational baseline | **Not** established |
| RAM: inventory correctness | **Not** established |

## What this milestone is

**First successful physical formal lifecycle test** on ApolloOS: one
digest-bound `observe_directory_listing` smoke under
`prepare_physical_formal_observation` → `LifecycleRunner` (deferred completion)
→ physical finaliser, with retained Observed baseline reuse and exactly one
`amiga_list` tool call.

## What the Observed enumeration establishes

At the observation time only: non-recursive `RAM:` directory enumeration via
protocol-5 `DIR` returned Observed provenance under the formal observation
path. Public summary: `path=RAM:`, `recursive=false`, `empty_directory=false`,
`entry_count=4`, `unparsed_line_count=0`, `raw_listing_redacted=true`.

Smoke interpretation remains **integration and request association only**.

## What it does **not** establish

- Independently justified RAM: inventory correctness (no entry-name or
  emptiness oracle beyond the smoke’s path/recursion assertions)
- Verified operational baseline
- Write usability, `T:` / Assign resolution, EXEC / Area C readiness
- Suitability of `amiga_tasks` / `amiga_loaded` (still deferred)
- Environment class beyond the declared `workbench` test context

## Durable associations (verified offline)

Offline close-out verification
([`fixtures/phase3-physical-formal-observation/physical_closeout_verification.json`](fixtures/phase3-physical-formal-observation/physical_closeout_verification.json))
confirmed:

| Chain | Result |
| --- | --- |
| Exact operator approve of proposal `87b6fcfb…0e03` | Match |
| Persisted proposal ↔ contract `a7214b8d…0c845` ↔ smoke digest `1bfac598…832c` | Match |
| Real (non-simulated) issuance ↔ durable claim (`claimed`, launch consumed) | Match |
| Formal observation lease ↔ execution lease ↔ approved specification | Same run / digests |
| Execution claim evidence ↔ `result.json` (PASS / COMPLETED / CLEANUP_NOT_REQUIRED / COMPLETE) | Match |
| Both durable `final_disposition.json` copies | Equal; `fully_complete` / `authoritative_completion` / `physical_session_success` |
| Association + evidence validation in finaliser | Lease / spec / claim / consume associated; observation equal across stages |
| Provider termination | `verified_exited=true`, returncode 0; not target recovery |
| Tool calls | Exactly `["amiga_list"]`; fresh baseline calls = 0; recovery counts = 0 |
| Authoritative disposition | **CLEAN**; admissible; no exclusion holder; marker `completed` |
| Public run-tree privacy canaries | None |

## Independent evidence trees (do not conflate)

| Tree | Session / run | Role |
| --- | --- | --- |
| Baseline | `sess-phys1-bootstrap-1` / `44d9f78a-…` | Host-processing-reconciled Observed `amiga_baseline` (retained) |
| RAM: list discovery | `sess-phys1-list-1` | Observed non-recursive `amiga_list` under `readonly_discovery` |
| Screen text | `sess-phys1-st-1` / `167b5b06-…` | Observed defaults-only `amiga_screen_text` |
| Formal observation | `sess-phys1-formal-obs-1` / `8dcc16da-…` | First physical formal lifecycle smoke |

## Evidence retention

- Directory entry names, raw listings, and provider diagnostics: **local
  operational evidence only** (session `local_listing.json` and related trees)
- Public report / committed fixture: sanitised observation summary and
  association checks only
- Smoke must **not** be repeated merely to refresh evidence

## Related documents

- Operational proposal (executed): [`phase3-physical-formal-observation-operational-proposal.md`](phase3-physical-formal-observation-operational-proposal.md)
- Implementation acceptance (host path): [`phase3-physical-formal-observation-acceptance.md`](phase3-physical-formal-observation-acceptance.md)
- Next assessment (behavioural): [`phase3-first-apolloos-behavioural-test-assessment.md`](phase3-first-apolloos-behavioural-test-assessment.md)
