# Results and evidence

Every run produces one result with **separate dimensions**. A functional PASS never
hides an infrastructure, cleanup or taint problem: the run is only successful when
every dimension is successful.

## Exit status

| Exit | Meaning |
| --- | --- |
| `0` | `functional` PASS, `infrastructure` COMPLETED, `cleanup` CLEAN or CLEANUP_NOT_REQUIRED, not tainted. |
| `2` | `functional` FAIL (an assertion failed) and every other dimension is clean. This is the "your software failed the test" signal. |
| `1` | Anything else: infrastructure failure, taint, cleanup problem, a blocked or held target, or invalid input (`atest: error: ...` on stderr, no traceback). Command-line usage errors also exit `1`. |

Automation should treat `2` as a test failure and `1` as "the result cannot be
trusted as a statement about the software under test".

## Result fields (`stdout` and `result.json`)

| Field | Values | Meaning |
| --- | --- | --- |
| `functional` | `PASS`, `FAIL`, `NOT_EXECUTED` | Assertion verdict. `NOT_EXECUTED` when the test never reached a trustworthy evaluation. |
| `infrastructure` | `COMPLETED`, `PREREQUISITE_BLOCKED`, `COMMUNICATIONS_LOST`, `RESOURCE_BREACH`, `SETUP_FAILED`, `INTERRUPTED`, `HOST_PERSISTENCE_FAILED`, `EVIDENCE_TRANSFER_FAILED`, `NOT_ATTEMPTED` | Whether the framework could carry out the run. |
| `cleanup` | `CLEAN`, `CLEANUP_NOT_REQUIRED`, `CLEANUP_FAILED`, `CLEANUP_WITHHELD`, `UNCERTAIN` | Whether the target was returned to its baseline. `CLEANUP_WITHHELD` means cleanup was deliberately not attempted because the target could not be trusted (for example after a communications loss). |
| `evidence_completeness` | `COMPLETE`, `PARTIAL`, `NONE`, `UNVERIFIED` | Whether all requested evidence was retrieved and durably persisted. |
| `tainted`, `taint_reason` | Boolean, text | The target's state is no longer known to be good. The target is held (see below). |
| `disposition_persist_failed` | Boolean | Taint could not be durably recorded on the host; treat as a failure. |
| `stages` | list | The nine lifecycle stages with `status` `completed`, `failed`, `skipped` or `withheld` and a `detail`. |
| `messages` | list | Human-readable explanations, including "functional PASS does not mask ..." when a PASS coexists with another failure. |
| `run_id`, `test_id`, `target_id` | text | Identity. `run_id` names the evidence directory. |

The nine stages are: 1 capability and prerequisite checks, 2 resource and safety
checks, 3 capture initial state, 4 prepare, 5 execute, 6 evaluate assertions,
7 retrieve evidence, 8 cleanup and verify, 9 record result. The first failing
stage's `detail` is usually the fastest route to the cause.

## Worked examples

These are real outputs from the [`examples/consumer`](../../examples/consumer/README.md)
project.

**Assertion failure** (exit `2`):

```json
{
  "functional": "FAIL",
  "infrastructure": "COMPLETED",
  "cleanup": "CLEAN",
  "evidence_completeness": "COMPLETE",
  "tainted": false
}
```

Stage 6 is `failed` with detail `output_equals: got 'hello-atest' want 'something-else'`.

**Infrastructure failure** (simulated communications loss during execution, exit `1`):

```json
{
  "functional": "NOT_EXECUTED",
  "infrastructure": "COMMUNICATIONS_LOST",
  "cleanup": "CLEANUP_WITHHELD",
  "evidence_completeness": "PARTIAL",
  "tainted": true,
  "taint_reason": "simulated communications loss at stage 5"
}
```

Stage 5 is `failed`, stages 6 and 7 are `skipped` and stage 8 is `withheld`.

**Held target** (the next run against the same `target_id`, exit `1`):

```json
{
  "functional": "NOT_EXECUTED",
  "infrastructure": "PREREQUISITE_BLOCKED",
  "cleanup": "CLEANUP_NOT_REQUIRED",
  "messages": ["target disposition is RECOVERY_REQUIRED: simulated communications loss at stage 5"]
}
```

Nothing is sent to the target; stage 1 fails and stages 2 to 9 are skipped.

## Evidence on disk

The state directory defaults to `.atestframework/host-state` under the current
directory; change it with `--state-dir` or the target configuration's `state_dir`.

```text
<state_dir>/
  runs/<run_id>/
    result.json              same content as stdout
    evidence_index.json      [{name, stage, status, note, payload_file}, ...]
    marker.json              run_id, target_id, test_id, started_at, completed_at, status
    evidence/
      03_baseline.json       stage-3 baseline (free memory, paths, environment)
      04_prepare.json
      05_execute.json
      06_assertions.json     {"passed": false, "detail": "..."}
      07_retrieved.json      requested evidence kinds (stdout, baseline, ...)
      08_cleanup.json        cleanup result and cleanup_verify outcomes
  targets/<target_id>.json   disposition record (CLEAN, RECOVERY_REQUIRED, ...)
  in_progress/  recovery/    exclusion markers and recovery evidence
```

Each evidence file is `{"name", "stage", "payload", "note"}`. An index entry with
`status` `durably_persisted` means the payload file was written atomically before the
run proceeded. Evidence is written on the **host**; nothing is retained on the target.

Reading results programmatically:

```python
import json
from pathlib import Path

run_dir = Path(".atestframework/host-state/runs") / run_id
result = json.loads((run_dir / "result.json").read_text(encoding="utf-8"))
for entry in json.loads((run_dir / "evidence_index.json").read_text(encoding="utf-8")):
    payload = json.loads((run_dir / "evidence" / entry["payload_file"]).read_text(encoding="utf-8"))
```

From Python, `atestframework.results.types.RunResult.from_dict(result)` restores the
typed result and `atestframework.results.success.dimensions_fully_successful(...)`
applies the same success rule as exit status `0`.

## Target disposition and holds

When a run is tainted, the target's record in `targets/<target_id>.json` becomes
`RECOVERY_REQUIRED` (with `taint_run_id`), and later runs against that `target_id`
are refused with `PREREQUISITE_BLOCKED` until the hold is cleared. Clearing requires
recorded, independent recovery verification **and** explicit operator confirmation
(`DispositionStore.record_recovery_verification`,
`record_operator_confirmation`, then `clear_taint`). There is deliberately no CLI
command that clears a hold. See [Troubleshooting](troubleshooting.md#target-held-prerequisite_blocked).
