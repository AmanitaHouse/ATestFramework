# Offline increment — AmigaOS 3.1 reference consumer

> **Status:** Returned for merge review as an offline reference-consumer increment. Genuine AmigaOS application-testing acceptance is not claimed.  
> **Objective:** `AMIGAOS_REFERENCE_CONSUMER_WORKFLOW` under
> [ADR-0012](../adr/0012-objective-level-operator-authorisation.md)  
> **Framework used:** published `0.1.0rc2` wheel, non-editable, bound to that wheel's SHA-256.  
> **Profile:** [`../targets/amigaos31-winuae-reference-profile.md`](../targets/amigaos31-winuae-reference-profile.md)  
> **Consumer:** [`../../examples/amigaos31-reference-consumer/`](../../examples/amigaos31-reference-consumer/README.md)  
> **This correction:** [`fixtures/amigaos31-reference-consumer/invocation-1.json`](fixtures/amigaos31-reference-consumer/invocation-1.json), [`invocation-2.json`](fixtures/amigaos31-reference-consumer/invocation-2.json)  
> **Earlier evidence, retained:** [`fixtures/amigaos31-reference-consumer/workflow-summary.json`](fixtures/amigaos31-reference-consumer/workflow-summary.json)

No framework admission code was changed. The published adapter still admits only
machine id `disposable-amigaos-a4000` and only loopback port `16801`. That id
stays `TAINTED`. Widening admission to make a boot possible would have hidden
the blocker.

## Evidence classes

| Class | What was done |
| --- | --- |
| Static inspection | Host-side reads of embedded `$VER` strings and a host directory count of `C:` (56 files). |
| Simulated replay | Adapter `amigaos31_reference_sim` replays those recorded facts, removes scratch and checks simulated reclaim. Replaying `$VER: avail 40.1 (9.2.93)` is not functional execution of `C:Avail`. |
| Genuine execution | Not performed. Both disposable attempts are `pre_contact_refusal`. |

## Install

The consumer virtual environment installed
`atestframework-0.1.0rc2-py3-none-any.whl`. `--wheel` is required. Each
invocation checks that the executing install originates from that file:

| Check | Result in both invocations |
| --- | --- |
| Published wheel SHA-256 | `65b247e7c2daa5bdd6a02981bbb46407cd696cfcac0bde86723c1c805aa28225` |
| Installed archive SHA-256 (`direct_url.json`) | the same digest |
| Install origin | the supplied wheel's file URL; no `dir_info` |
| Loaded module | inside the installation prefix (`module_file_inside_prefix: true`) |
| `atest --version` | `atest 0.1.0rc2` |
| Framework source tree | `PYTHONPATH` is removed before every `atest` subprocess |

## Two consecutive invocations

Each invocation creates `run-state/invocations/<new-id>/` with `mkdir` and
`exist_ok=False`. Earlier invocation directories, their dispositions and the
pre-correction `workflow-summary.json` are left in place.

| Invocation | State directory | Result |
| --- | --- | --- |
| 1 | `run-state/invocations/16a84460d20d44eab80d0990329ccb21` | `PASS` |
| 2 | `run-state/invocations/2183d2d28b414c4f9ff357c0cac512f5` | `PASS` |

Inside each invocation the simulated suite ran twice. Functional,
infrastructure and cleanup fields matched. Both suite exits were `0`
(`SUITE_PASS`).

| Replay | Functional | Infrastructure | Cleanup |
| --- | --- | --- | --- |
| `amigaos31.avail_identity` | `PASS` | `COMPLETED` | `CLEAN` |
| `amigaos31.sys_c_listing` | `PASS` | `COMPLETED` | `CLEANUP_NOT_REQUIRED` |
| `amigaos31.lifecycle_reclaim` | `PASS` | `COMPLETED` | `CLEAN` |

The lifecycle evidence records baseline and final free memory both at
8,388,608 bytes, tolerance 0, observer `simulated.independent.final`,
provenance `simulated`. That check is simulated reclaim. It is not an Avail
memory report.

| Further case | Asserted outcome |
| --- | --- |
| Wrong expected version string | Exit `2`. Functional `FAIL`, infrastructure `COMPLETED`, cleanup `CLEAN`. The replay was asserted against `$VER: avail 99.1 (1.1.90)`. |
| Initial communications-fault run | Exit `1`. Functional `NOT_EXECUTED`, infrastructure `COMMUNICATIONS_LOST`, tainted. |
| Subsequent run on that same invocation state | Exit `1`. Functional `NOT_EXECUTED`, infrastructure `PREREQUISITE_BLOCKED`. |

Both invocations independently reproduced that hold sequence. Reusing a
previous invocation's state directory would have made the first run already
`PREREQUISITE_BLOCKED`; the workflow treats that as a failure.

Exit status is not the result. A missing, malformed or incomplete result object
fails the invocation. Exit `2` without functional `FAIL`, infrastructure
`COMPLETED` and cleanup `CLEAN` does not pass the wrong-version check. Exit `1`
without `COMMUNICATIONS_LOST` (tainted, not executed) and then
`PREREQUISITE_BLOCKED` (not executed) does not pass the hold sequence. The two
recorded invocations above already contain that evidence and are unchanged.

## Architectural blocker

Classification: `pre_contact_refusal`. This is not a genuine execution result
and it is not application-testing acceptance.

| Attempt | Target file | Refused with |
| --- | --- | --- |
| Other machine id, admitted port | `targets/genuine-admission.json` | `machine_id 'amigaos31-winuae-reference' does not match 'disposable-amigaos-a4000'` |
| Other port (checked before machine id) | `targets/genuine-endpoint.json` | `port 16802 is not 16801` |

Both commands exited `1`. The refusal is raised while the adapter is built,
before a channel is opened. No WinUAE process was started. The held target's
authoritative disposition was read afterwards and was still `TAINTED`, with
`recovery_verified` false and `operator_confirmed` false. Its state directory
was not used as a consumer state directory.

A fresh state directory for `disposable-amigaos-a4000` would not see that hold.
That would bypass recovery, so it was not done. A different id on the same disk
and endpoint would not be a separate machine, and the adapter refuses it anyway.

## Preserved

`v0.1.0rc1` and `v0.1.0rc2`, their tags and assets. Historical evidence,
including the earlier workflow summary, and the known product defects. The
authoritative `TAINTED` disposition. No physical ApolloOS contact, no WinUAE
launch and no recovery attempt.

## Reproduce

From `examples/amigaos31-reference-consumer`, in a virtual environment where the
published wheel is installed and the framework checkout is not on `PYTHONPATH`:

```bash
python workflow.py --wheel <published-wheel> --amigent <AmiGent checkout> --summary <new-file.json>
python workflow.py --wheel <published-wheel> --amigent <AmiGent checkout> --summary <second-new-file.json>
```

Each summary path must not exist. Each invocation must pass on its own, and the
first invocation directory must still exist after the second. `run-state/` is
local and not part of the commit. The committed summaries are the two runs
recorded above.
