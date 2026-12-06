# Objective — genuine disposable-target lifecycle observation

> **Status:** **Approved**; implementation under evidence-quality hold
> (operator 2026-12-06). Provisional run `d21072d1` retained — **not** accepted
> lifecycle PASS.  
> **Objective id:** `GENUINE_DISPOSABLE_LIFECYCLE_OBSERVATION`  
> **Prerequisite:** Offline lifecycle foundation **accepted** on `main` via
> PR #33 (`2faa5f3`) — see [`ADR-0013`](../adr/0013-application-lifecycle-acceptance-contract.md)
> and [`lifecycle-offline-foundation-acceptance.md`](lifecycle-offline-foundation-acceptance.md).  
> **Genuine acceptance target:** disposable **WinUAE AmigaOS 3.1** (shell-route
> loopback). FakeAmiga / offline fixtures are rehearsal and negative-regression
> only — they **cannot** satisfy genuine acceptance.  
> **Workload note:** locked `C:Echo` is an **observation-mechanism demonstration**,
> not proof of long-running application lifecycle support.  
> **Policy:** Do **not** resume ApolloExplorer. Preserve published `v0.1.0rc1`,
> the 138-case catalogue, and rejected-run evidence (`b70adab4`). Physical
> ApolloOS contact remains separately gated. No unrestricted EXEC, catalogue
> expansion, or release changes.

## 1. Why this follows the offline foundation

The offline `ReferenceLifecycleFixture` proves the framework can refuse PASS
without retained artefacts, verified digests, authorised ownership and durable
post-cleanup evidence. It does **not** prove that a **genuine disposable
WinUAE** target can supply those observations honestly.

Rejected AE disposable run `b70adab4` remains the motivating counter-example:
protocol success with an unobserved Software Failure must not be acceptably
recorded as PASS once genuine observation is enabled.

## 2. Objective bounds

| In scope | Out of scope |
| --- | --- |
| Live disposable WinUAE AmigaOS (shell-route AmiGent loopback) | Physical ApolloOS contact |
| Enable non-fictional `lifecycle.application` **only** when `disposable_lifecycle_observation` is set | ApolloExplorer product resume / AE protocol execution |
| Minimal, application-independent lifecycle workload (owned `RAM:` path + locked `C:Echo` process) | Catalogue expansion / new ApolloOS native cases |
| Durable **raw** observation artefacts + semantic validation against retained contents | Placeholder or reconstructed digests |
| Independently observed orderly process termination (Echo Shell-route completion) | Trusting adapter_declared_success alone |
| Independently observed target health (screen_text Software Failure tokens) | Invented AmiGent capabilities |
| Verified ownership + baseline-relative reclaim | Release identifier / tag changes |
| Post-runner independent artefact retrieval | Unrestricted EXEC / Area C generalisation |
| Fail-closed negatives (FakeAmiga / offline / harness) | Routine operator digests for each micro-step |

## 3. Required evidence chain (genuine)

1. Actual disposable WinUAE observation (not harness fiction).
2. Host-retained **raw** artefact bytes under durable `RetainedArtefactStore`.
3. Content digest re-verified by the framework against retained bytes.
4. **Semantic** validation: claimed evidence fields must agree with retained
   artefact `semantic` objects **and** be **entailed by raw observation contents**
   (declarations alone are insufficient); binding to run/target/stage required.
5. Independent validation of termination (fresh final; tasks failure blocks ORDERLY),
   health (empty/failed ≠ healthy), ownership/cleanup (confirmed absence ≠ empty
   listing / list errors), reclaim (no global clamp relaxation to conceal jitter).
6. Post-cleanup final verification durably persisted before overall success.
7. Persisted artefacts independently reloadable after runner exit.
8. Pre-contact disposable identity + loopback endpoint admission; session-owned
   WinUAE only; disposition / run history preserved.

## 4. Acceptance criteria

| # | Criterion | Epistemic bar |
| --- | --- | --- |
| A1 | Positive disposable WinUAE run yields durable PASS only when A2–A5 hold | Independently verified |
| A2 | Raw observation artefacts retained and digest-verified for health, termination, filesystem, resources | Independently verified |
| A3 | Process termination independently observed; tasks failure and stale final evidence refuse ORDERLY | Independently verified |
| A4 | Target health independently observed; empty/failed/missing ≠ verified healthy; SF tokens refuse PASS | Independently verified |
| A5 | Resource reclaim vs framework baseline within sealed tolerance; unexplained free_bytes variation not concealed by raising the global clamp | Independently verified / open investigation |
| A6 | Negatives refuse success (offline/FakeAmiga + evidence-quality cases) | Independently verified |
| A7 | Non-fictional lifecycle refused without disposable identity/endpoint (physical/AE blocked) | Independently verified |
| A8 | Durable artefacts independently retrievable after runner exit | Independently verified |
| A9 | Filesystem clean requires confirmed absence (not empty listing or list/comms failure) | Independently verified |
| A10 | Echo workload remains a mechanism demonstration, not long-running lifecycle proof | Operator-confirmed bound |

## 5. Resolved design questions (investigation)

| # | Question | Resolution |
| --- | --- | --- |
| 1 | Disposable adapter path for honest termination/health | **`disposable_lifecycle`** adapter over shell-route AmiGent on WinUAE loopback (`127.0.0.1:16801`). Uses existing channel primitives: sysinfo, list, mkdir/delete, Echo Shell-route, screen_text. Does not invent tools. |
| 2 | Raw artefact content | Canonical JSON with `binding` (run/target/session/stage), `raw` (instrument reading), and `semantic` (fields validated against evidence). Size-bounded screen excerpts. |
| 3 | FakeAmiga vs WinUAE | FakeAmiga/offline **cannot** satisfy genuine acceptance. WinUAE AmigaOS disposable is required for A1–A5/A8. |
| 4 | Authorisation minting | Externally sealed `LifecycleObjectiveAuthorisation` with `fictional=False`; adapter refuses self-seal. Harness / objective seal only. |
| 5 | Package/version | **No release change** under this objective; `v0.1.0rc1` preserved. |

## 6. Explicit non-goals

- Resuming ApolloExplorer live execution.
- Claiming genuine-target acceptance from offline reference results alone.
- Expanding the 138-case ApolloOS catalogue.
- Moving or republishing `v0.1.0rc1`.
- Treating trusted extensions as a security sandbox.

## 7. Related documents

- [`ADR-0013`](../adr/0013-application-lifecycle-acceptance-contract.md)
- [`lifecycle-offline-foundation-acceptance.md`](lifecycle-offline-foundation-acceptance.md)
- [`systemtags-async-handle-ownership.md`](systemtags-async-handle-ownership.md)
- [`ADR-0012`](../adr/0012-objective-level-operator-authorisation.md)
- Harness: `tools/run_disposable_lifecycle_acceptance.py`
