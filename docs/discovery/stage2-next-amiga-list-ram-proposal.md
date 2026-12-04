# Stage 2 Next Increment — Non-Recursive `amiga_list` on `RAM:`

> **Proposal only.** Does **not** mint authorisation or permit target contact.
> Operational paths, TLS material and numeric telemetry stay in local (gitignored) records.

## Selected capability

| Field | Value |
| --- | --- |
| Tool | `amiga_list` |
| Arguments | `path="RAM:"`, `recursive=False` (hard-required) |
| Wire | `DIR` (opcode 24), after existing connect residuals |
| Contact class | Target-communicating, ordinary non-persistent telemetry |
| Operation class | Bounded single-op discovery (reuse ADR-0011 autonomous model) |

## Rationale (protocol-5 Observed)

- First physical baseline established **protocol 5** with `daemon.sysinfo.loaded` **unavailable** → `amiga_tasks` / `amiga_loaded` are unlikely on this daemon without extensions; defer.
- `DIR` is already on the restricted wire allowlist; provider refuses `recursive=True` before send.
- Non-recursive `RAM:` is the smallest step toward ApolloOS test readiness: circumstantial `RAM:` layout (including possible `RAM:T` directory presence) without EXEC, Area C, or SYS: disclosure.
- `amiga_screen_text` is likely protocol-capable (`text=1`) but secondary and more disclosure-sensitive.

## Evidence tiers (do not conflate)

| Tier | Content |
| --- | --- |
| Observed physical telemetry | Prior `amiga_baseline` only (protocol, OS/CPU identity, memory/volumes summary). Retained; do **not** re-bootstrap solely to re-fetch. |
| Host roster metadata | Target id / roster id / endpoint / TLS pin (host-side). |
| Historical operator observations | O7/O8 and similar — timestamped, not current. |
| Still unavailable | Daemon binary revision; live `T:` / Assign; Workbench vs CLI; verified operational baseline; tasks / loaded / screen_text on the physical target. |
| Later Observed (separate milestone) | Non-recursive `amiga_list` on `RAM:` — see [`stage2-ram-list-closeout.md`](stage2-ram-list-closeout.md). |

## Implementation changes required

No new admission *architecture*. Narrow allowlist extension only:

1. **`admission.py`** — move `amiga_list` from future-candidate to admitted **only** when argument gate passes (`path` exact `RAM:`; `recursive` is `False` / absent-false). Keep tasks/loaded/screen_text as future candidates.
2. **`physical_authorisation.py` / session contract** — permit `amiga_list` (or a constrained op id) as the single permitted operation for the next contract; retain one-shot claim semantics.
3. **`physical_admission.py` + MCP `protocol.py`** — allow the contracted tool through the existing single-op path (today hard-coded to `amiga_baseline`).
4. **Adapter** — add a list discovery path parallel to `discover_baseline`: call tool, durable-preserve raw envelope, map to a provider-independent directory listing without inventing entries; refuse recursive/SYS:/other paths in-framework before transmit.
5. **Isolated verification** — FakeAmiga / existing isolated stdio infrastructure: success listing, recursive refusal, wrong-path refusal, communications-hold behaviour under `AMIGENT_TESTING`. No physical contact in verify.

Where unchanged: TLS pin/registration, authoritative store, durable evidence layout, testing-profile runtime, Area C / EXEC blocks, no production daemon work.

## Execution proposal (after separate authorisation)

1. Implement and merge the narrow host changes; run isolated FakeAmiga verification.
2. Mint a **new** single-use session contract (consumed bootstrap auth is not reused) for one `amiga_list(RAM:, recursive=False)` against the already-registered physical target and dedicated candidate runtime.
3. Autonomous execute under existing lifetime limits; persist evidence; no retry/reconnect/fallback; stop on hold.
4. Map result offline if needed; update capability record with Observed list outcome; keep operational numbers local.
5. Do **not** proceed to SYS: listing, screen_text, tasks, or loaded without a further assessment/contract.

## Host enablement status

Implemented and merged via PR #19: exact-argument admission, `readonly_discovery` autonomous policy (ADR-0011), adapter/list mapping, isolated FakeAmiga TLS rehearsal (`physical_list_verify.json`). Physical execution contract: [`stage2-ram-list-physical-contract-proposal.md`](stage2-ram-list-physical-contract-proposal.md). **Physical Observed listing completed and closed** — [`stage2-ram-list-closeout.md`](stage2-ram-list-closeout.md).

## Explicit non-authorisation

Accepting or merging this proposal document does **not** authorise physical contact, mint a session, deploy a daemon, or enable EXEC / Area C.
