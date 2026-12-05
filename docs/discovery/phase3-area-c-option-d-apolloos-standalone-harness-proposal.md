# ApolloOS R10 — physical standalone native-harness proposal

> **Complete operational proposal (unissued).** No physical contact until
> explicit operator approval of the complete contract digest.
> `resource_safe_ready()` stays **false**. PRs #32/#33 remain draft.
> **Daemon development scope frozen** (R99 harness + capture sync only).
**AmiGent tip:** `a5a002b816421ae74c437ac0cd745fa21dab4fc9`.

- Harness: AmiGent `tests/native/amiga/bounded_output_physical_standalone_harness.c`
- Contract: `phase3-area-c-option-d-apolloos-standalone-operational-contract.md`
- **Approval binds the complete contract** (§13), not this summary

## Bound summary

| Item | Value |
| --- | --- |
| Target | `apollo-v4-sa-phys-1` |
| Load | `RAM:atest-apollo-load/` via `C:MakeDir` + Copy from session RO medium |
| Namespace | `RAM:atest-apollo-standalone/` |
| Echo | rc==0 + `ATEST_ORACLE_OK`; ceiling 32 |
| Flood | 64; absolute staged writer |
| Attestation | `ATTEST_RAM` only (no S: marker) |
| Shutdown | Forbid + Signal before Permit; uncertain skips ordinary cleanup |
| Session | one invocation; ≤10 min; no retries |
| Reserve | 312832 (rehearsal) |
| Harness | `78496be6b19d31738dfa6effc9f214910a75c27a9e7be58aafffbeb3ef9cf507` (18408) |
| Writer | `823f88e43e4d0ec115817fda0504a8557ef3486c587413417c8678860b0755f7` (2072) |
| Contract digest (zero-masked) | `06a26c3094d9950b4b2a0a340f3baea612b128666d06e45b5f813642bdab08cf` |

## Focused disposable regression

ALL PASS; ordinary collision; assertion teardown; cleanup-fail retain; C: refuse.
Physical authorisation not implied.
