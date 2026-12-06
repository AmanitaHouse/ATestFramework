# Objective — genuine disposable-target lifecycle observation

> **Status:** Prepared next bounded objective (not yet executed).  
> **Objective id:** `GENUINE_DISPOSABLE_LIFECYCLE_OBSERVATION`  
> **Prerequisite:** Offline lifecycle foundation **accepted** on `main` via
> PR #33 (`2faa5f3`) — see [`ADR-0013`](../adr/0013-application-lifecycle-acceptance-contract.md)
> and [`lifecycle-offline-foundation-acceptance.md`](lifecycle-offline-foundation-acceptance.md).  
> **Policy:** Do **not** resume ApolloExplorer execution under this objective.
> Preserve published `v0.1.0rc1`, the 138-case catalogue, and rejected-run
> evidence (`b70adab4`). Physical ApolloOS contact remains separately gated.

## 1. Why this follows the offline foundation

The offline `ReferenceLifecycleFixture` proves the framework can refuse PASS
without retained artefacts, verified digests, authorised ownership and durable
post-cleanup evidence. It does **not** prove that a **genuine disposable
target** can supply those observations honestly.

Rejected AE disposable run `b70adab4` remains the motivating counter-example:
protocol success with an unobserved Software Failure must not be acceptably
recorded as PASS once genuine observation is enabled.

## 2. Objective bounds

| In scope | Out of scope |
| --- | --- |
| Disposable target only (emulator / FakeAmiga-shaped or equivalent disposable path already admitted for observation) | Physical ApolloOS contact |
| Enable non-fictional `lifecycle.application` **only** for the disposable path once gates pass | ApolloExplorer product resume / AE protocol execution |
| Durable **raw** observation artefacts (host-retained bytes + digest) | Placeholder or reconstructed digests |
| Independently verified process termination | Trusting adapter_declared_success or protocol tokens alone |
| Independently verified target health | Catalogue expansion / new ApolloOS native cases |
| Independently verified resource reclamation vs framework baseline | Release identifier / tag changes |
| Fail-closed negatives on disposable path | Unrestricted EXEC / Area C generalisation |

## 3. Required evidence chain (genuine)

Same contract shape as the offline reference, with **OBSERVED** provenance
from the disposable target:

1. Actual disposable-target observation (not harness fiction).
2. Host-retained **raw** artefact bytes under `RetainedArtefactStore` (or
   durable host evidence equivalent).
3. Content digest re-verified by the framework against retained bytes.
4. Independent validation of:
   - process termination classification;
   - target health (including Software Failure detection where available);
   - filesystem ownership / cleanup against the runner ledger;
   - baseline-relative resource reclamation.
5. Post-cleanup final verification durably persisted before overall success.

## 4. Acceptance criteria (proposed)

| # | Criterion | Epistemic bar |
| --- | --- | --- |
| A1 | Positive disposable run yields durable PASS only when A2–A5 hold | Independently verified |
| A2 | Raw observation artefacts retained and digest-verified for health, termination, filesystem, resources | Independently verified |
| A3 | Process termination independently observed (not inferred from protocol token alone) | Independently verified |
| A4 | Target health independently observed; Software Failure / crash refuses PASS | Independently verified |
| A5 | Resource reclaim verified against framework-captured baseline within sealed tolerance | Independently verified |
| A6 | Negatives refuse success: missing artefact, wrong digest, stale observation, unowned cleanup, fabricated success flag | Independently verified (disposable / harness where needed) |
| A7 | Non-fictional lifecycle remains refused for physical / AE paths not covered by this objective | Independently verified (admission gates) |

## 5. Explicit non-goals

- Resuming ApolloExplorer live execution or treating AE adoption as closed.
- Claiming genuine-target acceptance from offline reference results alone.
- Expanding the 138-case ApolloOS catalogue.
- Moving or republishing `v0.1.0rc1`.
- Treating trusted extensions as a security sandbox.

## 6. Open design questions (surface; do not resolve silently)

1. Which disposable adapter path supplies honest process-termination and
   Software Failure observation without inventing AmiGent capabilities?
2. What constitutes **raw** artefact content for each domain (byte layout,
   privacy redaction, size bounds)?
3. Whether FakeAmiga alone can satisfy A3/A4, or a live disposable WinUAE
   path is required for termination/health honesty.
4. How sealed `LifecycleObjectiveAuthorisation` is minted for disposable
   non-fictional runs without adapter self-authorisation.
5. Package/version implication (if any) after disposable acceptance —
   separate release decision.

## 7. Related documents

- [`ADR-0013`](../adr/0013-application-lifecycle-acceptance-contract.md)
- [`lifecycle-offline-foundation-acceptance.md`](lifecycle-offline-foundation-acceptance.md)
- [`systemtags-async-handle-ownership.md`](systemtags-async-handle-ownership.md)
- [`ADR-0012`](../adr/0012-objective-level-operator-authorisation.md)
