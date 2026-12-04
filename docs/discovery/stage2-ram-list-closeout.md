# Stage 2 close-out — Observed non-recursive `amiga_list` on `RAM:`

> **Sanitised discovery conclusion.** No operational identifiers that enable
> reuse, no directory entry names, no TLS pin material, and no host absolute
> paths that are not already public in prior docs.

## Milestone

| Item | Status |
| --- | --- |
| Code | Merged on `main` as PR #19 (`8ba2ca30…`) |
| Host CI | 4/4 SUCCESS; 313 passed per job |
| Physical session | One authorised `readonly_discovery` `amiga_list(path="RAM:", recursive=False)` |
| Classification | **Observed** (`restricted_physical_observation`) |
| Verified operational baseline | **Not** established |

## Durable associations (verified locally)

For the authorised list session, the following associations held:

- Proposal digest ↔ issued approval contract digest ↔ durable claim (`status=claimed`, provider launch consumed)
- Canonical issued-approval record **status=claimed** (consumed; exclusive claim file refuses reconstruction/reuse)
- Execution claim ↔ run result ↔ run marker (`completed`) ↔ final disposition ↔ `list_result.json` (same run id; `association_validation.validated`)
- Discovery evidence: compatibility assessment, **raw list response**, **normalised listing**
- Provider termination verified (process exit; not target recovery); second list refused; automatic recovery counts zero
- Classification infrastructure COMPLETED and **untainted**; exclusion not retained
- Authoritative target disposition **CLEAN**; `in_progress` empty

The earlier host-processing-reconciled Observed **baseline** remains present and
independent of the list run (separate session/run evidence trees: baseline run
marker/result, raw baseline response, mapped baseline + reconciliation close-out
versus list raw/normalised evidence). Do not conflate the two Observed artefacts.

## What the Observed listing establishes

At the observation time only: non-recursive `RAM:` directory enumeration via
protocol-5 `DIR` succeeded under the restricted physical path.

## What it does **not** establish

- RAM: write usability or cleanup safety
- `T:` / Assign resolution from any `RAM:T` presence
- Verified operational baseline
- EXEC / Area C readiness
- Suitability of other tools (`amiga_screen_text`, tasks, loaded)

## Evidence retention

- Directory entry names and formatted listings: **local operational evidence only**
- Public rehearsal fixtures remain FakeAmiga / Simulated verification
- Capability inventory / ROADMAP updated to reflect Observed list completion
  without publishing sensitive binding or contents
