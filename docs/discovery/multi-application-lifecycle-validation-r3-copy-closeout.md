# MULTI_APPLICATION_LIFECYCLE_VALIDATION_R3_COPY — preservation closeout

Status: **closed successfully** after authorised merge of PR #56.
Verification kind: offline read-only (contemporaneous record + retrospective
checks). No emulator launch, provisioning, physical contact, hold clearance,
authority re-establishment or release publication.

## Accepted live result (unchanged)

| Field | Value |
| --- | --- |
| Run | `5da95ea3-f319-4f5e-84c0-a215a349979b` |
| Execution revision | `1a8c7272f1401330636499ae43d66258ccffcd9a` |
| Qualification | ACCEPT |
| Lifecycle stages | nine completed |
| Destination oracle | exact binary match |
| Durable artefacts | thirteen verified |
| Independent acceptance | `FUNCTIONAL_PASS` |
| Application-ready / final memory | 9,555,040 bytes |
| Reclamation delta | 0 |
| Disposition | CLEAN |
| Managed teardown | verified |

Registered-machine identity binding on sealed lifecycle destination evidence
was demonstrated live. Formal Sort acceptance remains outstanding separately;
historical Sort packages are **not** rewritten.

## Merge identity

| Item | Value |
| --- | --- |
| Reviewed head | `84a4f5db99f7fe32b90797ff395941c806e04f9a` |
| Eight Host CI jobs | SUCCESS (unchanged at merge) |
| Squash on `main` | `485e9e12410fc85e05215b8e3c8912dd636e787b` |
| Merged tree | identical to reviewed head (`388eba53…`) |
| Feature branches | retained |

## Contemporaneous comparison (R3_COPY snapshots)

Sources:
[`protected-before-live.json`](fixtures/multi-application-lifecycle-validation-r3-copy/historical-copy-5da95ea3/invocation/protected-before-live.json)
and
[`protected-after.json`](fixtures/multi-application-lifecycle-validation-r3-copy/historical-copy-5da95ea3/invocation/protected-after.json);
summary in
[`protected-state-comparison.json`](fixtures/multi-application-lifecycle-validation-r3-copy/historical-copy-5da95ea3/protected-state-comparison.json).

- Ten disposition-backed registered machines: digests match before-live ↔ after.
- Authority anchor SHA-256
  `d4fa3f88a2c62d2eff4c67940595014360d172f228aea225e36c4df782373577` unchanged
  across the live window.

## Retrospective verification (closeout)

Machine-readable report:
[`preservation-closeout.json`](fixtures/multi-application-lifecycle-validation-r3-copy/historical-copy-5da95ea3/preservation-closeout.json).

| Check | Result |
| --- | --- |
| Current registry digests vs complete `protected-before.json` (17 machines) | all present entries match |
| Additive registration | `amigaos31-a4000-r3-copy` only (authorised objective) |
| Current registry vs established QALA historical digests | all match |
| Authority anchor now | unchanged (`d4fa3f88…3577`) |
| Release tags `v0.1.0rc1` / `v0.1.0rc2` local + `origin` peeled commits | unchanged vs before snapshot |
| Historical Sort packages present | `b1b6a333`, `0f2dd259` (acceptance remains REJECTED) |
| Reclaim tolerance | `ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES = 64` |
| WinUAE processes | zero |

## Disclosures (limitations)

1. The disposition-backed before-live snapshot covers ten machines. Broader
   contemporaneous disposition digests for every historical hold were **not**
   packaged as a complete before/after pair for R3_COPY; this closeout reports
   current disposition file digests where found and does **not** invent missing
   before-state observations.
2. Contemporaneous vs retrospective are distinguished in
   `preservation-closeout.json` (`contemporaneous_r3_copy` vs
   `retrospective_registry_vs_protected_before`).
3. Original Sort outcomes are preserved without rewrite; they are not promoted
   to formal Sort acceptance.

## Close

R3_COPY is closed successfully. Zero WinUAE. No new live objective is opened by
this closeout.
