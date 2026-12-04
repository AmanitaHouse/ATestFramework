# Stage 2 close-out — Observed defaults-only `amiga_screen_text`

> **Sanitised discovery conclusion.** No screen bodies, window titles, hooked
> text, TLS pin material, or reusable operational secrets. Counts and
> provenance only.

## Milestone

| Item | Status |
| --- | --- |
| Code | Merged on `main` as PR #20 (`d7cca92f…`); R77–R80 privacy/lifecycle accepted |
| Host CI | 4/4 SUCCESS; 334 passed per job (at merge) |
| Physical session | One authorised `readonly_discovery` defaults-only `amiga_screen_text` |
| Classification | **Observed** (`restricted_physical_observation`) |
| Collection | `successful_non_empty` (`empty_text=false`) |
| Verified operational baseline | **Not** established |

## Durable associations (verified locally)

For the authorised screen-text session, the following associations held:

- Exact operator approve of proposal digest `fdae717f…1736` ↔ persisted proposal ↔ issued approval (real, non-simulated) ↔ durable claim (`status=claimed`, `provider_launch_consumed=true`, launch-consumed sidecar present)
- Execution claim ↔ run result ↔ final disposition ↔ `screen_text_result.json` (same run id)
- Provider termination verified (`verified_exited=true`, returncode 0; not target recovery); second screen-text refused; automatic recovery counts zero
- Public report retains `screen_text_summary` only (`raw_text_redacted`); full local payload remains under the session evidence tree
- Authoritative target disposition **CLEAN**; exclusion not retained; `is_verified_operational_baseline=false`

## Independent Observed evidence trees (preserved)

Do not conflate these three artefacts:

| Tree | Session | Role |
| --- | --- | --- |
| Baseline | `sess-phys1-bootstrap-1` / run `44d9f78a-…` | Host-processing-reconciled Observed `amiga_baseline` |
| RAM: list | `sess-phys1-list-1` | Observed non-recursive `amiga_list` on `RAM:` |
| Screen text | `sess-phys1-st-1` / run `167b5b06-…` | Observed defaults-only `amiga_screen_text` |

## What the Observed capture establishes

At the observation time only: protocol-5 `TEXT` (opcode 32) returned hooked
front-screen text under the restricted physical path with defaults-only
arguments. Public counts: window_header=1, row_lines=6, note_lines=1,
chars=375.

## What it does **not** establish

- Workbench state, OS identity, volume/`T:` assignment, or environment class
- Verified operational baseline
- EXEC / Area C readiness
- Suitability of `amiga_tasks` / `amiga_loaded` (still deferred)
- That filtered `amiga_screen_text` arguments are admissible

## Evidence retention

- Screen bodies and sensitive provider diagnostics: **local operational evidence only**
- Public rehearsal fixtures remain FakeAmiga / Simulated verification
- Capability inventory / ROADMAP / integration record updated without publishing
  screen content
