# Phase 3 — first formal ApolloOS AmigaDOS Echo behavioural test (close-out)

> **Status:** Accepted **PASS**. Confined Shell-route + LifecycleRunner.
> Classic / general EXEC remains **blocked**. Standalone harness was **not**
> re-run.

## 1. Result

| Field | Value |
| --- | --- |
| Functional | PASS |
| Infrastructure | COMPLETED |
| Command | `C:Echo ATEST_ORACLE_OK` (absolute form of locked oracle) |
| Normalised stdout | `ATEST_ORACLE_OK` |
| Return code | `0` |
| Route | `Workbench/Execute command…` → `NewShell` → cwd `RAM:` → `C:Execute` script → `EndShell` → staging delete |
| Staging after | absent |
| General EXEC | not used |
| ADR | ADR-0012 objective-level authorisation |

## 2. Host FakeAmiga / Simulated cases

| Case | Result |
| --- | --- |
| Simulated PASS | PASS |
| Transcript echo must FAIL | FAIL (functional) |
| Bad rc must FAIL | FAIL (functional) |
| Relative `Echo …` command refused at validation | refused |
| `amiga_exec` refused on Echo Shell-route | refused |

## 3. Evidence (host session; not committed raw TLS artefacts)

Session artefacts under gitignored `.atestframework/host-state/…` include
`FORMAL_ECHO_BEHAVIOURAL_RESULT.json` and `FORMAL_ECHO_BEHAVIOURAL_CLOSEOUT.json`.
This document is the durable, sanitised close-out for version control.

## 4. Non-claims

- Not general EXEC readiness / `resource_safe_ready`
- Not a standalone harness re-run
- Original standalone host cleanup failure remains recorded as failed (later
  CLEAN by authorised reboot)
