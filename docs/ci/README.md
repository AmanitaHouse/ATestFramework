# Host CI

Canonical automated host verification lives at:

**[`.github/workflows/host-ci.yml`](../../.github/workflows/host-ci.yml)**

## Matrix

| Runner | Python |
| --- | --- |
| `ubuntu-latest` | 3.11, 3.15 |
| `windows-latest` | 3.11, 3.15 |

Jobs install the development package, run the full pytest suite, and execute a simulated CLI smoke test that checks:

- CLI exit code `0`
- Durable `result.json` with functional `PASS`, infrastructure `COMPLETED`, cleanup `CLEAN`, evidence completeness `COMPLETE`
- Stage 9 `completed`
- Evidence index entries `durably_persisted` with on-disk payload files and payload contents

## Status distinction

- **Installed CI** means the workflow file is present under `.github/workflows/` and eligible to run on push/PR events.
- **Successfully executed CI** means a concrete workflow run completed with all matrix jobs green. Installation alone does not imply successful execution; consult the Actions run for job outcomes.

## Scope

No repository secrets, physical targets, private machine configuration or live AmiGent installations are required. Framework acceptance tests must not need target or external-service connectivity (ordinary package-index access for install only).
