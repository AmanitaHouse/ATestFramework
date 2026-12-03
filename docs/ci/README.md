# Host CI workflow draft

Canonical workflow source for automated host verification:

- [`host-ci.yml`](host-ci.yml)

**Intended install path:** `.github/workflows/host-ci.yml`

## Permission note (2026-12-04)

Pushing or updating files under `.github/workflows/` was refused by GitHub for the repository fine-grained PAT in use:

```text
refusing to allow a Personal Access Token to create or update workflow
`.github/workflows/host-ci.yml` without `workflow` scope
```

Operator action required: grant the token **Workflows** write (fine-grained) or the classic `workflow` scope, then copy this file to `.github/workflows/host-ci.yml` (or re-push a commit that adds that path). Do not broaden credentials without operator approval.

Until then, the draft in this directory is the reviewable CI definition for the technology-ratification PR.
