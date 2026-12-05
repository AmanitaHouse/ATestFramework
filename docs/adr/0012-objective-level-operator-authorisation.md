# ADR-0012: Objective-Level Operator Authorisation

- **Status:** Accepted
- **Decision Basis:** Agreed Requirement
- **Date:** 2026-12-05
- **Amends / clarifies:** [`ADR-0011`](0011-initial-supervised-physical-operating-model.md)
  (execution approval semantics); consistent with [`ADR-0005`](0005-physical-recovery-and-deferred-automation.md)
  for when physical intervention / reboot is required

## Context

Physical sessions had accreted a pattern of per-step approval digests
(observation, Shell identify, cleanup, lock recovery). That conflated
**operational safety** (bounds, fail-closed, no unrestricted EXEC) with
**repeated human permission**. The operator sets **objectives**; the framework
must manage execution, observation, diagnosis, session-owned process
management, resource release and cleanup inside that objective.

## Decision

1. **Operator authorises objectives**, not individual operational steps.
2. Within an authorised objective, the following are **implicit** and do **not**
   require a further approval package: execution, observation, diagnosis,
   session-owned process management, resource release, and cleanup that stay
   inside the stated bounds and refusals.
3. **Routine recovery** inside that scope (including `safety.resume` after
   fail-closed communications, re-observation, cwd release, verified
   `EndShell` of session-owned Shells, owned `RAM:` staging delete) does **not**
   require another operator approval.
4. Retain **safety checks**, **bounded operations**, and **fail-closed**
   behaviour. Distinguish them from repeated human permission.
5. Request further authorisation only for a **material expansion of scope or
   risk**, including for example: persistent (non-`RAM:`) modifications,
   **rebooting** the target, terminating **unrelated** processes, or enabling
   **unrestricted** / general EXEC.
6. Internal contracts, digests and evidence paths are **framework bookkeeping**,
   not routine operator responsibilities. Digests may still bind tip artefacts
   and refusals for the framework; the operator is not asked to re-approve each
   bookkeeping artefact for routine work inside an already authorised objective.

## Non-changes (safety retained)

- Exact target / TLS / `AMIGENT_TESTING` fail-closed semantics unchanged.
- Classic / general EXEC remains blocked until separately and honestly admitted.
- No automatic full-sequence retries of a failed **test invoke** beyond what the
  objective already authorised.
- ADR-0005 still governs **physical intervention** and reboot when the target is
  unrecoverable within software bounds; reboot is not “routine recovery.”

## Consequences

### Positive
- Aligns human role with objective-setting; reduces approval churn.
- Allows autonomous lock recovery, cleanup and diagnosis inside a granted
  objective without weakening fail-closed controls.

### Negative / trade-offs
- Agents must still stop and ask when scope expands (reboot, unrelated kill,
  persistent writes, unrestricted EXEC).
- Pre-existing single-use contracts remain valid evidence bindings; they are
  not a template for requiring a new human digest per micro-step.

## Scope limit

This ADR does not by itself mint live-target contact, enable EXEC, clear taint,
or authorise reboot. It defines **how** authorisation is scoped once an
objective is granted.
