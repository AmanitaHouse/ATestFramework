# RELEASE_READINESS_ASSESSMENT — offline

Status: **assessment for review**. Not a release. No tag, no publication, and
Phase 5 is **not** complete.

Baseline: published developer preview `v0.1.0rc2` (annotated tag object
`6c5259a9dea78f79c8f8662897d945ea7f602ea8`, commit
`468cf49deda5b11bc592c0d3a2207b1332f1b11c`, Pull Request #39).

Assessed tree: `main` at `1ccb67ed831d292cb5bf8359a839fe33fe9b796f` (tree
`7353df942f38acc5afa12a7f2f75cc41b06836b5`), which is the squash of Pull Request
#58. Package version on that tree: `0.1.0rc3.dev0`.

This assessment did not launch an emulator, contact a physical target, enable
admission, clear a hold, change a firewall, or upgrade AmiGent. Upstream
ApolloExplorer Pull Request #15 is left to its maintainers. The proposed
confined Echo execution contract is not implemented or ratified here.

## Demonstrated and supported

Supported on the published `v0.1.0rc2` assets, and still supported on `main`:

- Pure-Python package, no runtime dependencies; `atest` CLI; simulated adapter
  and fictional application-lifecycle runs.
- Wheel, sdist, `SHA256SUMS` and installed-package verification on Windows and
  Linux (Host CI). Not on PyPI.
- Nine-stage `LifecycleRunner`, separate result dimensions, disposition holds,
  suites, and trusted extensions.
- Managed emulator sessions with verified teardown (checkout / session API;
  the WinUAE wrapper is not in the wheel).
- Locked oracles only: unrestricted `exec` / `amiga_exec` / `physical_exec`
  stay refused. Application-lifecycle reclaim tolerance remains **64 bytes**.

Added on `main` after `v0.1.0rc2`, with evidence already recorded under those
objectives (not re-executed here):

- ADR-0014 independent disposable registration and admission (Pull Request #42).
- ADR-0015 execution-environment qualification, accepted as a profile, with
  qualified application-lifecycle validation later recorded (Pull Request #49)
  and then closed with the qualification gate outcome in the discovery record.
- Multi-application Sort/Copy offline gates (Pull Requests #54 and #55).
- R3_COPY sealed `C:Copy` functional pass on a fresh disposable
  (`5da95ea3`, Pull Request #56). Sort historical results remain preserved;
  formal Sort acceptance is still outstanding.
- Portable Echo offline investigation (Pull Request #58), classified below.

## Installation, packaging and onboarding gaps

- `main` reports `0.1.0rc3.dev0`. There is no published preview of the
  post-`v0.1.0rc2` work. Consumers of the GitHub release still receive
  `0.1.0rc2` only.
- PyPI publication remains deferred.
- `tools/` (provisioning, WinUAE session wrapper, identity checks) is checkout
  only. The sdist does not ship tests, examples or documentation.
- Builds are not byte-reproducible; release files must be checked against
  `SHA256SUMS`.
- ApolloExplorer as shipped pins an earlier framework commit and refuses the
  `0.1.0rc2` wheel at that gate. Offline compatibility was shown only with the
  version gate stubbed. That is not unconditional consumer compatibility.
- The published notes still describe the pre-ADR-0014 disposable identity
  `disposable-amigaos-a4000` on port `16801` as tainted. ADR-0014 on `main`
  replaces that hardcoded admission path, but it is not in the published wheel.
  Onboarding text and the published package therefore disagree.

## Unresolved compatibility limitations

- Live cross-platform Echo compatibility was **not** demonstrated.
- Genuine physical Echo authority is **BLOCKED**. The issuer admits
  `amiga_baseline`, `amiga_list` and `amiga_screen_text`. `formal_observation`
  authorises `amiga_list`, not confined Echo. Adding an operation name is not
  enablement. Proposal only:
  [`portable-compatibility-echo-execution-contract-proposal.md`](portable-compatibility-echo-execution-contract-proposal.md).
- Complete disposable lifecycle integration of the common Echo definition is
  **outstanding** (the offline regression overrides admission and does not
  exercise the production registered entry point; runner cleanup was
  `CLEANUP_NOT_REQUIRED`, not Stage 8 `CLEAN`).
- Complete physical lifecycle integration is **outstanding**.
- The retained `excess_reclaim_rejected` observation (baseline and final both
  7,500,000 bytes) was an unrelated-run rejection, not demonstrated excess
  reclamation.
- Formal Sort acceptance is outstanding. Copy was not repeated in the Echo
  objective; the R3_COPY result stays as historical evidence.
- ApolloOS catalogue expansion remains suspended. Known product defects stay
  recorded (`newshell_endshell_unreclaimed_53208`, `gfx_scroll_raster_destroys_ink`,
  ApolloExplorer reclaim `289d6efd`).
- Directory observation remains non-recursive. AmiGent is not bundled.

## Admission and lifecycle guarantees with genuine evidence

Established by earlier recorded runs, not by this assessment:

- Disposable application-lifecycle observation with reclaim within tolerance
  has been shown on authorised WinUAE sessions (including `ba06198e`, Δ 0, on
  the preview lineage, and later qualified/multi-application runs on `main`).
- The framework has detected real reclaim failures and held targets
  (`289d6efd`; historical holds preserved). CLEAN disposition is not
  authorisation. `apollo-v4-sa-phys-1` stays contact-disabled; that is not an
  active recovery hold.
- ADR-0014 binds loopback real-target adapters to registered machine identity,
  authoritative disposition and a live managed session before contact.
- Sealed lifecycle authorisation and the 64-byte cap remain in force.
- Physical confined Echo contact on current `main` is unconditionally refused
  for non-loopback targets in this increment.

Not established:

- A published package that includes ADR-0014.
- Live portable Echo on both AmigaOS 3.1 and ApolloOS.
- Stage 8 CLEAN acceptance of the common Echo definition on the production
  disposable entry point or on the physical adapter.

## Must stay disabled or experimental

- Genuine non-loopback confined Echo contact.
- Physical admission enablement and real session issuance for Echo.
- Unrestricted EXEC.
- ApolloOS catalogue expansion.
- Recovery, hold clearance, and FreeArgs live validation (upstream Pull
  Request #15).
- Any claim that offline simulated Echo execution is live compatibility.
  Simulated execution authority stays separate from real contact authority.

## Next developer preview — mandatory versus optional

Mandatory before another preview is published:

1. Choose and set the version (current development identity is `0.1.0rc3.dev0`).
2. Release notes that distinguish `v0.1.0rc2` from post-tag `main`, including
   ADR-0014, the preserved Copy result, the BLOCKED Echo classification, and
   the outstanding lifecycle integration.
3. Build once, verify the exact wheel and sdist on Windows and Linux, and
   attach `SHA256SUMS` plus verification reports. Do not treat a local rebuild
   as the release file.
4. Annotated tag only under a separate release authorisation, after green
   post-merge Host CI. This assessment does not authorise a tag.

Optional, not blocking a preview decision:

- PyPI.
- Packaging `tools/` or widening the sdist.
- Ratifying and implementing the confined Echo execution contract.
- Live Echo, Sort formal acceptance, or FreeArgs.

## Recommended next work (priority)

1. Decide whether a developer preview of current `main` is wanted at all while
   Phase 5 live compatibility remains undemonstrated. A preview can publish
   ADR-0014 and the Copy evidence without claiming Phase 5 completion.
2. If a preview is authorised, do only the mandatory packaging steps above.
3. Leave the Echo execution contract for a separate policy review. Do not
   implement it inside a release objective.
4. Do not start live validation, recovery, or an AmiGent upgrade from this
   assessment.
