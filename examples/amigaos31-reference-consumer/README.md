# AmigaOS 3.1 reference consumer

An independent consumer of the published **ATestFramework 0.1.0rc2** wheel.
It does not use the framework checkout, and it does not launch WinUAE.

This is an offline reference increment. It is not acceptance of genuine
AmigaOS application testing. `C:Avail` is represented by the version string
read from the reference file (`$VER: avail 40.1 (9.2.93)`). Replaying that
string is not execution of Avail. The `C:` file count is a host-side directory
count. The profile and the admission blocker are in
[`docs/targets/amigaos31-winuae-reference-profile.md`](../../docs/targets/amigaos31-winuae-reference-profile.md)
and
[`docs/discovery/amigaos31-reference-consumer-workflow-acceptance.md`](../../docs/discovery/amigaos31-reference-consumer-workflow-acceptance.md).

## Install the published wheel

Use the wheel attached to the
[v0.1.0rc2 release](https://github.com/AmanitaHouse/ATestFramework/releases/tag/v0.1.0rc2).
Its SHA-256 is
`65b247e7c2daa5bdd6a02981bbb46407cd696cfcac0bde86723c1c805aa28225`.

```bash
python -m venv .venv
# Windows: .venv\Scripts\Activate.ps1
# Linux:   source .venv/bin/activate
python -m pip install -U pip
python -m pip install atestframework-0.1.0rc2-py3-none-any.whl
atest --version    # atest 0.1.0rc2
```

Do not pass `--editable`. Do not put the framework checkout on `PYTHONPATH`.

## Run the workflow

From this directory, with the virtual environment active:

```bash
python workflow.py --wheel <path-to-the-published-wheel> --amigent <AmiGent checkout> --summary <new-file.json>
```

`--wheel` is required. The summary path must not already exist. Each invocation
creates `run-state/invocations/<new-id>/` and does not delete or reuse earlier
invocations. The command:

1. Requires the published wheel's SHA-256 and checks that the running
   non-editable install comes from that file. `PYTHONPATH` is removed.
2. Runs the simulated suite twice inside that invocation and compares the outcomes.
3. Replays the recorded version against a wrong expected string. Exit `2` is
   required, and the result JSON must show functional `FAIL` and cleanup `CLEAN`.
4. Requires the first communications-fault run to be `COMMUNICATIONS_LOST`, and the
   next run in that same invocation to be `PREREQUISITE_BLOCKED`. Exit `1` alone
   does not satisfy either check.

Missing, malformed or incomplete result JSON fails the invocation.
5. Attempts disposable admission twice, once with another machine id and once with
   another port, and expects both to be refused before contact.

Run it twice. Each invocation must pass on its own, and the first invocation's
state directory must still be there afterwards.

## Evidence classes

| Class | What this increment does |
| --- | --- |
| Static inspection | The `$VER` strings and the 56-file `C:` count were read from the reference volume on the host. |
| Simulated replay | The suite replays those recorded facts, removes scratch, and checks simulated reclaim. A replay of the Avail version string is not Avail execution. |
| Genuine execution | Not performed. |

| Replay | Expectation |
| --- | --- |
| `amigaos31.avail_identity` | Pass. Scratch directory removed and simulated memory restored. |
| `amigaos31.sys_c_listing` | Pass. Entry count 56, replayed under `RAM:atest/`. |
| `amigaos31.lifecycle_reclaim` | Pass. Reclaim is checked from the simulated lifecycle evidence. |
| `amigaos31.avail_wrong_version` | Functional failure, exit 2, scratch still reclaimed. |
| Same replay on `amigaos31_reference_comms_fault` | First run `COMMUNICATIONS_LOST`; next run `PREREQUISITE_BLOCKED` and not executed. |

## Architectural blocker

The published disposable adapter admits only machine id
`disposable-amigaos-a4000` and only loopback port `16801`. This increment
records both refusals and does not widen them. The held target is not used,
and its disposition is not modified.
