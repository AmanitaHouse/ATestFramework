# AmigaOS 3.1 reference consumer

An independent consumer of the published **ATestFramework 0.1.0rc2** wheel.
It does not use the framework checkout, and it does not launch WinUAE.

The utility under test is AmigaDOS `C:Avail` (recorded file version
`$VER: avail 40.1 (9.2.93)`). `SYS:C` is observed only as a host-side file
count. Neither fact comes from executing the utility. The profile and the
admission limit are in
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

The summary path must not already exist. The command:

1. Checks the wheel hash and that the install is not editable.
2. Runs the simulated suite twice and compares the outcomes.
3. Runs the wrong `C:Avail` version and expects exit `2`.
4. Runs the communications-fault target, then the same test again, and expects the second run to be held.
5. Attempts the genuine disposable adapter with machine id `amigaos31-winuae-reference` and expects refusal before any emulator contact.

`run-state/` is created beside this file and is local evidence, not part of the package.

## What is simulated

| Test | Expectation |
| --- | --- |
| `amigaos31.avail_identity` | Pass. Scratch directory removed and simulated memory restored. |
| `amigaos31.sys_c_listing` | Pass. Entry count 56, the host-counted `C:` total, replayed under `RAM:atest/`. |
| `amigaos31.lifecycle_reclaim` | Pass. Reclaim is checked from the lifecycle evidence. |
| `amigaos31.avail_wrong_version` | Functional failure, exit 2, scratch still reclaimed. |
| Same identity test on `amigaos31_reference_comms_fault` | Infrastructure failure, target held; the next run does not execute. |

## What is not executed

The genuine target configuration names `disposable_lifecycle` and a machine id
other than `disposable-amigaos-a4000`. The published framework refuses that id
while building the adapter. The held target is not used, and its disposition
is not modified.
