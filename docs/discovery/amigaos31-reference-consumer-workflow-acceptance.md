# Acceptance — AmigaOS 3.1 reference consumer workflow

> **Status:** Delivered for operator review. Genuine execution was not admitted.  
> **Objective:** `AMIGAOS_REFERENCE_CONSUMER_WORKFLOW` under
> [ADR-0012](../adr/0012-objective-level-operator-authorisation.md)  
> **Framework used:** published `0.1.0rc2` wheel, not an editable checkout.  
> **Profile:** [`../targets/amigaos31-winuae-reference-profile.md`](../targets/amigaos31-winuae-reference-profile.md)  
> **Consumer:** [`../../examples/amigaos31-reference-consumer/`](../../examples/amigaos31-reference-consumer/README.md)  
> **Evidence:** [`fixtures/amigaos31-reference-consumer/workflow-summary.json`](fixtures/amigaos31-reference-consumer/workflow-summary.json)

No framework code was changed. The published adapter already refuses a disposable
machine id other than `disposable-amigaos-a4000`, and that id stays `TAINTED`.
Weakening admission to make a boot possible would have hidden the finding.

## Install

The consumer virtual environment installed
`atestframework-0.1.0rc2-py3-none-any.whl`. The workflow checked:

| Check | Result |
| --- | --- |
| Wheel SHA-256 | `65b247e7c2daa5bdd6a02981bbb46407cd696cfcac0bde86723c1c805aa28225` |
| `atest --version` | `atest 0.1.0rc2` |
| Editable install | no (`direct_url.json` present, no `dir_info`) |

## Simulated workflow

Classification: adapter `amigaos31_reference_sim`, target
`amigaos31-reference-sim`. These runs do not contact an emulator. The `C:Avail`
version and the `C:` file count are host-side reads of the reference volume,
replayed by the consumer extension. They are not captures from a running Amiga.

The suite was run twice. The functional, infrastructure and cleanup fields
matched (`repeatable: true`). Both exits were `0` (`SUITE_PASS`).

| Test | Functional | Infrastructure | Cleanup |
| --- | --- | --- | --- |
| `amigaos31.avail_identity` | `PASS` | `COMPLETED` | `CLEAN` |
| `amigaos31.sys_c_listing` | `PASS` | `COMPLETED` | `CLEANUP_NOT_REQUIRED` |
| `amigaos31.lifecycle_reclaim` | `PASS` | `COMPLETED` | `CLEAN` |

The lifecycle run's final evidence records baseline and final free memory both
at 8,388,608 bytes, tolerance 0, observer `simulated.independent.final`,
provenance `simulated`. That check is independent of the adapter's success
text. It is not a measurement of `C:Avail` on a booted system.

| Further case | Result |
| --- | --- |
| `amigaos31.avail_wrong_version` | Exit `2`. Functional `FAIL`, infrastructure `COMPLETED`, cleanup `CLEAN`. The recorded version was asserted against `$VER: avail 99.1 (1.1.90)`. |
| Communications fault, then the same test again on that target | First exit `1`: functional `NOT_EXECUTED`, infrastructure `COMMUNICATIONS_LOST`, tainted. Second exit `1`: functional `NOT_EXECUTED`, infrastructure `PREREQUISITE_BLOCKED`. |

`workflow.py` is the deterministic loop. It compares the two suite outcomes and
the cases above; it does not choose expected text during the run.

## Genuine admission

Classification: `pre_contact_refusal`. This is not a genuine execution result.

`targets/genuine-admission.json` asks for `disposable_lifecycle` with machine id
`amigaos31-winuae-reference`, loopback port `16801`, and
`objective_authorised` false. The command exited `1` with:

```text
atest: error: disposable lifecycle contact refused: machine_id 'amigaos31-winuae-reference' does not match 'disposable-amigaos-a4000'
```

The refusal is raised while the adapter is built, before a channel is opened.
No WinUAE process was started. The held target's disposition was read afterwards
and was still `TAINTED`, with `recovery_verified` false and `operator_confirmed`
false. Its state directory was not used as the consumer state directory.

A fresh state directory for `disposable-amigaos-a4000` would not see that hold.
That would bypass recovery, so it was not done. A different id on the same disk
and endpoint would not be a separate machine, and the adapter refuses it anyway.

## Preserved

`v0.1.0rc1` and `v0.1.0rc2`, their tags and assets. Historical evidence and the
known product defects. The authoritative `TAINTED` disposition. No physical
ApolloOS contact and no recovery attempt.

## Reproduce

From `examples/amigaos31-reference-consumer`, in a virtual environment where the
published wheel is installed:

```bash
python workflow.py --wheel <published-wheel> --amigent <AmiGent checkout> --summary <new-file.json>
```

The summary path must not exist. `run-state/` is local and not part of the
commit. The committed summary is the run recorded above.
