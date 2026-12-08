# AmigaOS 3.1 independent disposable consumer

Consumer workflow demonstrating genuine bounded AmigaOS 3.1 application/utility
execution on an **independently provisioned and admitted** WinUAE disposable
target under [`ADR-0014`](../../docs/adr/0014-independent-disposable-target-registration-and-admission.md).

Unlike [`examples/amigaos31-reference-consumer/`](../amigaos31-reference-consumer/README.md)
(which replays statically inspected facts offline on the published `0.1.0rc2`
wheel), this consumer installs a **non-editable `0.1.0rc3` wheel**. The published
preview is [`v0.1.0rc3`](https://github.com/AmanitaHouse/ATestFramework/releases/tag/v0.1.0rc3).
Historical live runs used `0.1.0rc3.dev0` wheels and did not execute that release
wheel. The workflow selects an independently registered
host target (`registered_target`), launches WinUAE exclusively inside
`ManagedSession`, executes Commodore AmigaOS 3.1 `C:Avail` (`avail 40.1`) on the
live Workbench environment, evaluates an independent memory-pool conservation
oracle, inspects the durable lifecycle artefacts (the historical nine-artefact
contract, or the current ten-artefact contract that adds one verified
`baseline_observation`), verifies `RAM:` cleanup and memory reclamation, and
verifies process termination and loopback endpoint release on exit.

## Install the development revision wheel (non-editable)

Build a wheel from the exact committed revision under test and install it into a
dedicated consumer virtual environment with `PYTHONPATH` unset:

```bash
python -m venv .venv-consumer
# Windows: .venv-consumer\Scripts\Activate.ps1
# Linux:   source .venv-consumer/bin/activate
python -m pip install -U pip
python -m pip install "pillow>=10" "capstone>=5"
python -m pip install --no-deps atestframework-0.1.0rc3-py3-none-any.whl
atest --version    # atest 0.1.0rc3 (published preview; distinct from 0.1.0rc2)
```

Do **not** pass `--editable`, and do **not** put the framework checkout on
`PYTHONPATH`. `workflow.py` verifies `direct_url.json`, the wheel archive
SHA-256, that the wheel digest differs from published `0.1.0rc2`
(`65b247e7c2daa5bdd6a02981bbb46407cd696cfcac0bde86723c1c805aa28225`), and
that `atestframework` loads from inside the virtual environment prefix.

## Consumer target selection (`consumer-target.json`)

Consumer target configuration selects a host-registered disposable target by
`registered_target` only. It never supplies admission authority
(`objective_authorised`), a registry location, loopback port overrides,
secrets, or disposition bypass directories. The registry is always the host's
authoritative admission registry, pinned by the host admission authority
anchor; a `registry_dir` naming any other location is refused:

```json
{
  "adapter": "disposable_lifecycle",
  "target_id": "consumer-amigaos31-avail-workload",
  "registered_target": "<registered-machine-id>",
  "adapter_options": {
    "amigent_src": "<amigent-src>"
  }
}
```

## Run the genuine workflow

With the target provisioned and registered in the authoritative host registry
via `tools/provision_amigaos31_disposable_target.py` (see
[`docs/targets/amigaos31-independent-disposable-provisioning.md`](../../docs/targets/amigaos31-independent-disposable-provisioning.md)):

```bash
python workflow.py run \
  --wheel <path-to-0.1.0rc3-wheel> \
  --expected-commit <40-hex-commit-sha> \
  --target <registered-machine-id> \
  --amigent <path-to-amigent-src> \
  --summary <new-summary-file.json>
```

`--summary` is write-once and refuses to overwrite an existing file. Every
emulator launch runs inside `python -m atestframework.session.cli run`
(`ManagedSession`) with mandatory verified teardown.

## Acceptance verdict

The verdict is derived from retained evidence by
[`acceptance.py`](acceptance.py), never from emulator teardown. Verified
teardown is reported separately; it is necessary but never sufficient.

| Verdict | Exit code | Meaning |
| --- | --- | --- |
| `FUNCTIONAL_PASS` | 0 | Workload passed, reclamation stayed within the sealed tolerance with no other issue, disposition stayed `CLEAN`, and the wrong-expected follow-up produced a clean functional `FAIL`. |
| `DEFECT_DETECTION_DEMONSTRATED` | 2 | Post-cleanup reclamation exceeded the sealed tolerance and that was the only failure; the target was tainted with this run's identifier and the follow-up was refused before contact. This is **not** a functional application PASS. |
| `REJECTED` | 1 | Any required criterion is unmet or unverifiable, including any failure in addition to reclamation. |

Every verdict other than `REJECTED` requires all of the following:

- each pre-launch refusal is for its stated reason, not merely a non-zero exit;
- the held legacy target is refused and preserved byte for byte;
- every evidence index item is durably persisted;
- durable artefacts reload with verified digests under the historical
  nine-artefact contract or the current ten-artefact contract (exactly one
  verified current-run `baseline_observation`, bound to the Stage 3 reading);
  missing, duplicate, inconsistent or fabricated baseline evidence is refused;
- evidence completeness is `COMPLETE`, and the retained `result.json` matches the reported result;
- the **actual** command return code recorded in `05_execute` evidence is 0, and the independent `C:Avail` oracle is satisfied;
- the disposition was `CLEAN` before the run;
- the retained evidence means what the verdict claims, not merely that it is present and intact: the Stage 6 assertions were satisfied, the post-cleanup observations show a target verified healthy, orderly termination and owned files confirmed absent, and reclamation was measured consistently against a sealed tolerance of at most 64 bytes.

## Offline reassessment

`reassess` re-derives the verdict for an existing summary without contacting
any target. It reads retained evidence only and writes a new, write-once
report:

```bash
python workflow.py reassess \
  --summary <existing-summary.json> \
  --disposition-dir <retained-disposition-dir> \
  --out <new-acceptance-report.json>
```

The retained summaries and evidence for every provisioned target (indep-1 to
indep-5) and their reassessment reports are in
[`docs/discovery/fixtures/independent-disposable-target-admission/`](../../docs/discovery/fixtures/independent-disposable-target-admission/).

## Reclamation diagnosis (diagnostic only)

`diagnose_reclamation.py` runs `specs/reclamation_diagnosis.json` once inside
one `ManagedSession` on a target whose grant names `diagnose_reclamation`
(provisioned with `--permit-reclamation-diagnosis`). Before launch it requires
both outside-session probes to be refused at the managed-session gate. It never
produces an acceptance verdict; the unchanged Stage 8 reclaim verification
still decides the target's disposition. The plan and results are in
[`docs/discovery/amigaos31-reclamation-diagnosis.md`](../../docs/discovery/amigaos31-reclamation-diagnosis.md).

## Execution environment qualification (diagnostic only)

`qualify_execution_environment.py --plan <id>` runs
`specs/environment_qualification.json`, with only its pre-registered plan
identifier set, once inside one `ManagedSession`. The target's grant must name
`qualify_execution_environment` and every command the plan types (provision
with `--permit-environment-qualification`). The operation admits only the
sequences, command texts and plans fixed in
[`docs/discovery/amigaos31-execution-environment-qualification-plan.md`](../../docs/discovery/amigaos31-execution-environment-qualification-plan.md);
it never uses `EXEC` and never produces an acceptance verdict or an approved
baseline. Pre-launch probes and the unchanged Stage 8 verification apply as for
the reclamation diagnosis.

## Qualified application lifecycle

`qualified_application_lifecycle.py` is the bounded ADR-0015 consumer harness.
Its `preflight` subcommand is host-only and writes a check-by-check invocation
JSON. A registered-target, exact-commit preflight report is mandatory input to
`run`, along with the protected historical target records. The run uses one
`ManagedSession` to retain the cold Stage 3 reading, execute
`Q-amigaos31-a4000-workbench-newshell`, seal a fresh application-ready reading
after a passing qualification, and run the existing `C:Avail` lifecycle
against that reading at exactly 64 bytes. Any qualification rejection or
mandatory hold stops before application contact; teardown remains mandatory.
See the
[pre-registered live plan](../../docs/discovery/qualified-application-lifecycle-acceptance-plan.md).
