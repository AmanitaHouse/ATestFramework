# Proposal — Portable Compatibility Readiness (Phase 5)

Status: **proposal only** (pending operator ratification).  
Epistemic class: **proposal**. No live objective is authorised by this
document. No emulator launch, target provisioning, physical ApolloOS contact,
historical recovery, hold clearance, firewall change, authority
re-establishment, unrestricted EXEC or release publication is requested or
implied.

## Purpose

Define the smallest offline-ready next Phase 5 milestone that prepares
**reusable cross-target** compatibility testing across Commodore AmigaOS 3.1
(disposable) and ApolloOS (physical), reusing existing mechanisms rather than
introducing new framework architecture.

## Context (independently verified / operator-accepted)

- AmigaOS 3.1 disposable lifecycle with ADR-0015 qualification and sealed
  `C:Copy` reached independent `FUNCTIONAL_PASS` under
  `MULTI_APPLICATION_LIFECYCLE_VALIDATION_R3_COPY` (run `5da95ea3`; PR #56
  merged). Registered-machine identity binding is demonstrated live.
- Sealed `C:Sort` has a historical functional PASS / CLEAN run (`0f2dd259`)
  whose independent acceptance remains **REJECTED** for the original identity
  binding defect. Formal Sort acceptance is outstanding and must **not** be
  pursued by automatic re-run under this proposal.
- Phase 3c already demonstrated portable observation defs against physical
  ApolloOS **confined Echo** and disposable AmigaOS-shaped observation
  ([`phase3-real-target-portability-closeout.md`](phase3-real-target-portability-closeout.md)).
- ADR-0015 is **bounded** to the AmigaOS 3.1 disposable A4000 Workbench →
  NewShell → Avail → EndShell profile. It does **not** apply to ApolloOS.
- Physical ApolloOS exhibits a documented NewShell/EndShell unreclaimed-memory
  defect candidate (~53 KiB per cycle)
  ([`phase3-apolloos-newshell-reclaim-defect.md`](phase3-apolloos-newshell-reclaim-defect.md)).
  Treating the AmigaOS 3.1 qualification signature as portable would be false.
- Physical target `apollo-v4-sa-phys-1` remains registered with
  `physical_admission_enabled: false` under host physical-enablement state;
  historical disposition is CLEAN but admission is not live-enabled. Area C /
  unrestricted EXEC remains gated. Upstream ApolloExplorer FreeArgs PR #15
  stays with upstream maintainers; FreeArgs runtime comparison remains deferred.
- Reclaim clamp remains `ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES = 64`.

## Proposed objective (exact id)

`PORTABLE_COMPATIBILITY_READINESS`

### Kind

**Offline preparation and readiness demonstration only** in its first
authorised form: contracts, consumer wiring, evidence schemas, admission
seals and CI regressions. Any later live AmigaOS 3.1 disposable or physical
ApolloOS contact requires a **separate** ADR-0012 authorisation with explicit
target budget.

### Bounded target scope (when later live work is authorised)

| Lane | Target class | Max fresh targets (suggested) | Workload |
| --- | --- | --- | --- |
| A | Fresh AmigaOS 3.1 disposable A4000 | 1 | Sealed `C:Copy` + deterministic binary fixture (reuse R3_COPY pattern) under ADR-0015 |
| B | Physical ApolloOS (`apollo-v4-sa-phys-1` or successor registration) | 1 supervised session | Confined `C:Echo` oracle route already demonstrated (`confined_echo_shell`); **not** ADR-0015 NewShell qualification |

Parallel execution, historical target reuse, automatic retry and Sort execution
are out of scope unless separately authorised.

## Smallest meaningful portable workload suite

Prefer **two sealed, independently oracled commands** already present in the
framework/consumer path:

1. **Copy** — byte-preserving destination oracle (AmigaOS 3.1 disposable lane).
2. **Echo** — fixed stdout oracle `ATEST_ORACLE_OK` via confined Shell-route
   (ApolloOS physical lane; also runnable on disposable where MCP materials
   exist).

Shared portable **mechanisms** (already demonstrated):

- Installed-package consumer CLI and suite accounting.
- Host admission authority + durable disposition / TAINTED refusal.
- `ManagedSession` / verified teardown for disposable WinUAE.
- Sealed lifecycle objective grants; `qualified_file_utility` evidence contract
  (AmigaOS 3.1 qualified lane).
- Distinct logical consumer workload id vs registered `machine_id` binding.
- Absolute reclaim tolerance of **64** bytes (unchanged).

Operating-system-specific **execution routes** (must remain explicit):

| Concern | AmigaOS 3.1 disposable | ApolloOS physical |
| --- | --- | --- |
| Qualification profile | ADR-0015 `Q-amigaos31-a4000-workbench-newshell` | **Unsupported / unverified** as a portable profile; do not reuse |
| Application-ready baseline | Post-qualification measured baseline | Not established under ADR-0015; cold or separately proposed ApolloOS profile required |
| Primary adapter path | Disposable AmiGent / WinUAE MCP | Restricted physical AmiGent; real session issuance |
| Shell initialisation | Stable after five qualification cycles (AmigaOS 3.1) | NewShell cycles known-lossy (~53 KiB) — unsuitable as portable init |

Unsupported or unverified for this milestone:

- Formal Sort acceptance / Sort re-run.
- FreeArgs / ApolloExplorer GUI lifecycle on either OS.
- Unrestricted EXEC / Area C.
- Claiming a verified operational baseline for ApolloOS solely from catalogue PASS counts.
- Any assumption that Chip/Fast initialisation signatures transfer across OS.

## Required qualification, evidence and admission contracts

**Offline (this proposal’s immediate deliverable when authorised as an offline
objective):**

- Exact objective id enabled in provisioner / admission / consumer entry points
  for **preparation seals only** (no live grant until a later objective).
- Portable suite definition that labels each case with `os_lane`,
  `execution_route`, `oracle_kind` and `qualification_profile` (nullable).
- Distinct-identity regressions retained; Copy/Echo admission matrices:
  allowed command sets per lane; Sort refused under this objective.
- Evidence contract stubs: AmigaOS lane continues `qualified_file_utility`;
  ApolloOS Echo lane reuses the existing confined Echo formal observation /
  oracle artefacts without inventing an ADR-0015-equivalent profile.
- Host CI offline gates only.

**Live (future, separately authorised):**

- AmigaOS lane: full ADR-0015 cold baseline, measured initialisation, five
  stable cycles, fresh application-ready baseline; Copy destination bytes;
  CLEAN/TAINTED disposition; verified teardown; zero WinUAE.
- ApolloOS lane: supervised physical session under existing safety gates;
  confined Echo only; durable evidence; no NewShell-based “qualification”
  borrowed from AmigaOS 3.1; 64-byte reclaim rule applied only where the
  chosen measurement baseline is explicitly declared for that route.

## Physical-target recovery prerequisites (operator)

Disclose before any physical lane authorisation:

1. Confirm whether `apollo-v4-sa-phys-1` (or replacement) requires operator
   recovery, hold clearance or re-registration — current local registration
   shows `physical_admission_enabled: false` with CLEAN disposition; this
   proposal does **not** clear or enable it.
2. Real physical session issuance (`issue_real_session_approval` / equivalent)
   under ADR-0011 supervised operating model; informational
   `REAL_PHYSICAL_EXECUTION_AVAILABLE` remains false until issued.
3. Operator-confirmed capacity and site readiness (no concurrent AmiGent
   clients; Workbench desktop terminology; no production AmiGent upgrade).
4. Explicit decision that confined Echo (not NewShell qualification) is the
   ApolloOS workload for the first portable live pair.
5. Firewall / network path remains operator-controlled; this proposal requests
   **no** firewall changes.

## Release-readiness gaps (not claimed solved here)

- Published packaging of ADR-0014 admission capabilities beyond current
  developer-preview `0.1.0rc2` (tag preserved; no new release in this work).
- Formal Sort acceptance still outstanding.
- Isolated-guest onboarding still deferred.
- Phase 5 remains **in progress** after this proposal; portable live exercise
  and release packaging are still open.

## Acceptance criteria (for the offline readiness objective)

1. Proposal ratified; offline objective (if authorised) lands contracts, suite
   labels, admission seals and CI without any live target contact.
2. Documentation distinguishes demonstrated portable mechanisms vs
   OS-specific routes vs unsupported capabilities.
3. AmigaOS 3.1 ADR-0015 profile is **not** referenced as applying to ApolloOS.
4. Tolerance remains 64 bytes; historical Sort / R3_COPY / AE / qualified-3
   evidence and holds preserved without rewrite.
5. Concrete follow-on live objective text is ready for separate ADR-0012
   authorisation (Copy disposable + confined Echo physical), including the
   operator prerequisites above.

## Explicitly out of scope until separately authorised

- Any live disposable or physical run under
  `PORTABLE_COMPATIBILITY_READINESS`.
- Sort re-execution or formal Sort acceptance.
- Hold clearance, historical recovery, authority re-establishment.
- Upstream FreeArgs acceptance; unrestricted EXEC; release publication.
- Merging any review PR created for this proposal without further
  authorisation.

## Recommended next operator decision

Ratify or amend this proposal, then authorise either:

- **Offline only:** implement `PORTABLE_COMPATIBILITY_READINESS` preparation
  seals and CI; or
- **Decline / defer:** keep Phase 5 focused on release packaging or formal Sort
  acceptance as a separate objective.
