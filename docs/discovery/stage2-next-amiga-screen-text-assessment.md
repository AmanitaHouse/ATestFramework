# Stage 2 next-capability assessment — `amiga_screen_text`

> **Assessment accepted for host enablement.** Implementation proceeds on
> `feature/stage2-screen-text-enablement`. This document remains the assessed
> contract. Physical contact still requires a separate approved session
> contract ([`stage2-screen-text-physical-contract-proposal.md`](stage2-screen-text-physical-contract-proposal.md)).
> No operational mint, physical contact, repeat baseline/list, daemon deploy,
> EXEC, or Area C from this file alone.

## Recommendation (exact operation)

| Field | Recommended contract |
| --- | --- |
| Tool | `amiga_screen_text` |
| Arguments | **Defaults only** — freeze exact empty/default filter set: `find=""`, `window=""`, `hidden=False`, `x=0`, `y=0`, `width=0`, `height=0` (plus registered machine selector at the call site) |
| Operation class | `readonly_discovery` (reuse autonomous single-operation admission) |
| Supervision / fresh O7–O8 / re-bootstrap | Not required (same policy as list) |
| Budgets | Provider ≤ 120 s; operation ≤ 60 s (same conservative bounds unless rehearsal shows otherwise) |
| Failure | Conservative hold; no retry/reconnect/fallback |

Rationale: the Exposed MCP schema admits optional find/window/region filters.
The smallest Stage 2 step is a **full front-screen hooked-text capture with no
filters**, with every argument immutable in the session contract (refuse
substitutes and extras), analogous to exact `amiga_list` argument admission.

## Compatibility with retained physical evidence

| Evidence | Finding |
| --- | --- |
| Protocol | Retained Observed baseline reports protocol **5** |
| `text` capability | Retained SYSINFO fields include **`text=1`** (not `NOTEXT`) |
| Wire | Documented opcode **TEXT (32)**; on restricted opcode path under `AMIGENT_READ_ONLY` |
| Candidate runtime | Tool present on dedicated candidate intersection / `tools/list`; `readOnlyHint=true` |
| FakeAmiga | TLS FakeAmiga path already recognises `TEXT` (empty-text stub in path-verification front) — sufficient for isolated rehearsal scaffolding, not Observed |

## Read-only behaviour and resource effects

- AmiGent lists `amiga_screen_text` in `READ_ONLY_TOOLS`; no filesystem write / EXEC on the tool path itself.
- Connect residuals remain the characterised protocol-5 channel residuals (CHANNEL / optional SYSINFO / COMPRESS policy) already accepted for baseline/list.
- Documented resource profile: small transfer (hundreds of bytes typical) but daemon text capture relies on global `graphics.library` / `layers.library` `SetFunction` hooks while `amigentd` runs without `NOTEXT`.
- Does **not** open the AmiGent screen socket (unlike `amiga_screens` / screenshots) — avoids displacing a screen client solely for this tool.

## Privacy and local-only retention

Screen text is **highly sensitive** (Shell output, requesters, passwords if visible, personal labels).

Required posture for any future enablement:

- Persist raw/normalised screen-text bodies under the authoritative local evidence store only
- Public fixtures / CI artefacts must redact or omit text bodies (counts, emptiness, window-count, provenance only)
- Interpretation docs must forbid publishing Observed screen contents

## Empty / unavailable / malformed / unsupported handling

| Case | Expected host behaviour (to implement/verify) |
| --- | --- |
| Empty text / no hooked windows | Successful collection with empty payload; not a communications failure |
| Windows opened before daemon (`o` old) | May omit pre-existing undrawn text — record as limitation, not identity |
| Custom pixel text bypassing `Text()` | Invisible to hook — do not infer “UI absent” |
| Behind-front screens | Not readable via this tool — do not claim full desktop coverage |
| Malformed / truncated MCP envelope | Existing restricted failure contract → terminal hold |
| Communications loss mid-op | Existing restricted adapter: interrupt, hold, no retry |
| `NOTEXT` / text hooks unavailable | Should refuse or classify unsuccessful collection honestly (not Observed success) |

## What screen text can and cannot establish

**Can (when Observed):** hooked Intuition/`Text()` content on the front screen at observation time (window-oriented), useful as **environment circumstantial evidence** (e.g. Shell banners, Workbench title-ish text, requester messages if hooked).

**Must not overstate:** OS identity, memory, volume layout, `T:` assign, verified operational baseline, Workbench-vs-CLI certainty, application health, or EXEC readiness. Prefer baseline + list for identity/filesystem facts; treat screen text as supplementary UI telemetry.

## Reuse of autonomous single-operation architecture

Fit is strong:

- `readonly_discovery` + `ReadonlyDiscoveryPreEvidence` (retained Observed baseline)
- Exact immutable permitted arguments
- Single-use authorisation / claim / one op / provider terminate / durable disposition
- Isolated FakeAmiga path-verification rehearsal pattern (extend list verify harness)

Required implementation changes (host enablement only; not done in this assessment):

1. **`admission.py`** — admit `amiga_screen_text` only when arguments match the frozen default filter contract; keep other future candidates deferred.
2. **`physical_authorisation` / list-style argument helpers** — add exact screen-text argument assertion (strict Boolean `hidden`; refuse extras/substitutes).
3. **Adapter + extract/map** — restricted call, durable raw response + normalised privacy-aware summary (no public text bodies).
4. **`physical_admission`** — `discover_screen_text_once` (or equivalent) writing `screen_text_result.json` associations.
5. **Isolated verify harness** — FakeAmiga TEXT cases: empty, populated (sanitised), filter refusal, communications-loss hold, second-call refusal.
6. **Docs** — contract proposal + inventory/ROADMAP posture after host enablement; physical contact still needs a new session contract.

## Isolated verification plan

1. Unit: argument gate (defaults-only vs extras / bad types / numeric `hidden`).
2. Unit: mapping of empty / sparse / malformed envelopes → hold vs successful empty.
3. Isolated TLS FakeAmiga path-verification under existing Increment-4 boundary:
   - empty TEXT
   - populated TEXT with **redacted** fixture publication
   - wrong-argument refusal before wire
   - connection-failure hold; provider termination; no recovery actions
4. Confirm opcode set remains within CHANNEL/SYSINFO/VOLUMES/COMPRESS/TEXT (no EXEC/NOTE/DIR unless residual connect path already characterised).
5. No physical contact in the host-enablement PR.

## Deferred R76 follow-ups vs this capability

| Follow-up | Blocks `amiga_screen_text` host assessment / later enablement? |
| --- | --- |
| Ordinary baseline completion-marker validation | **No** for assessment. Ordinary successful markers already exercised by the Observed list session. Reconciled-baseline retention remains valid for `ReadonlyDiscoveryPreEvidence`. Strengthening ordinary-baseline validator remains useful hygiene but is not a prerequisite to begin screen-text host work. |
| Offline exact-timestamp selection tooling | **No** as a hard gate. Improves operator presentation when citing historical timestamps; current recorded-run-start association remains acceptable for retained baseline reuse. Prefer clarifying observation-time kind in the future screen-text proposal text. |

**Conclusion:** R76 follow-ups should stay tracked and may be addressed in parallel; they **do not** need resolution before assessing or preparing host enablement for `amiga_screen_text`. They also do not justify broadening the physical session to new evidence paths.

## Host enablement follow-through

Host admission for the exact defaults-only operation is implemented on the
feature branch (unit + isolated FakeAmiga rehearsal). Physical Observed capture
remains gated on a new single-use contract.
