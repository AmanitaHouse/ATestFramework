# Stage 2 discovery review (bounded)

> **Review only.** Does **not** declare the complete Stage 2 inventory verified
> and does **not** claim a verified operational baseline. `amiga_tasks` /
> `amiga_loaded` remain deferred. Successful discovery ops must not be repeated
> merely to refresh evidence.

## 1. Established capabilities (this target / candidate runtime)

| Capability | Documented | Exposed (candidate) | Observed (physical) | Bound |
| --- | --- | --- | --- | --- |
| `amiga_baseline` | Yes (Area B) | Yes (isolated candidate) | Yes — host-reconciled | One retained run; not verified operational baseline |
| `amiga_list` non-recursive `RAM:` | Yes | Yes | Yes | Exact path/args only |
| `amiga_screen_text` defaults-only | Yes | Yes | Yes | Defaults-only args; hooked front screen only |
| Restricted admission / single-use auth | Framework | — | Exercised | Consumed per session |
| Area A hold / no auto-recovery (path) | Yes | Candidate | Partial (no recovery on successful paths) | Not a full Area A matrix |
| `amiga_tasks` / `amiga_loaded` | Yes | Candidate uncertain on proto-5 | Untested | Deferred |
| Area C / general EXEC | Incomplete | Neither | Neither | Parked / blocked |

## 2. Observed timings (public, host-side)

Approximate host timings from authorised single-op sessions (not target CPU
proof; not a performance claim):

| Session | Setup before op | Operation | Shutdown | Provider wall budget |
| --- | --- | --- | --- | --- |
| `amiga_list` `RAM:` | ~1.89 s | ~1.03 s | ~0.11 s | 120 s / op 60 s |
| `amiga_screen_text` defaults | ~1.57 s | ~0.80 s | ~0.16 s | 120 s / op 60 s |

Connect residuals (channel open / possible SYSINFO packing learn / COMPRESS)
remain characterised for this protocol-5 path; both successful sessions
completed well inside budgets with zero automatic recovery actions.

## 3. Remaining uncertainties and limitations

- Live `T:` / Assign resolution still **not_provided** by baseline; not
  inferable from Observed `RAM:` listing or screen text.
- Daemon binary revision unavailable; `daemon.sysinfo.loaded` unavailable.
- Environment class (CLI vs Workbench) not established by screen-text capture;
  interpretation limits forbid Workbench/OS inference from hooked text.
- Hooked-text gaps remain: custom pixel text invisible; pre-daemon windows may
  omit text; behind-front screens unreadable; status templates not applied
  inside window text.
- Sibling production wheel (`amigent==1.4.0`) is still not the candidate
  runtime used for physical ops.
- Deferred host-hardening items 1–5 remain recorded
  ([`deferred-host-hardening.md`](deferred-host-hardening.md)).
- Ordinary-baseline marker validation / offline exact-timestamp tooling (R76
  follow-ups) remain open and do **not** require re-running discovery.

## 4. Stage 2 exit criteria — status

Drawn from [`CAPABILITY-DISCOVERY.md`](../CAPABILITY-DISCOVERY.md) Stage 2
intent and [`ROADMAP.md`](../ROADMAP.md) Phase 2 exit language:

| Criterion | Status |
| --- | --- |
| Controlled read-only target interrogation under explicit authorisation | **Satisfied** for the three authorised ops above |
| Documented vs Exposed vs Observed recorded honestly | **Satisfied** for those ops; inventory otherwise still largely untested |
| Safety / communications-loss posture on restricted path | **Partially satisfied** (holds + no auto-recovery on exercised paths; full matrix incomplete) |
| Complete Stage 2 inventory verified across environments | **Not satisfied** |
| Verified operational baseline | **Not satisfied** (explicitly false on dispositions) |
| Live `T:` policy / resource-safe EXEC admission | **Blocked** (Area C parked; `T:` unresolved) |
| `amiga_tasks` / `amiga_loaded` Observed | **Deferred / blocked** pending proto-5 extension evidence |
| ApolloOS baseline documentation (hardware/OS/Workbench clean-state) | **Incomplete** (partial Observed baseline telemetry only) |
| Implicit persistent-write audit | **Not started** |
| Spec ADRs for outcome/safety/queue details beyond current host slice | **Incomplete** |

## 5. Posture after this review

- Preserve the three independent Observed evidence trees; do not re-capture.
- Keep tasks/loaded deferred.
- Shift host attention to a **Phase 3 simulated functional-test increment**
  ([`phase3-next-functional-test-increment.md`](phase3-next-functional-test-increment.md)).
- Further physical contact requires a new explicit operator instruction and
  session contract — not implied by this review.
