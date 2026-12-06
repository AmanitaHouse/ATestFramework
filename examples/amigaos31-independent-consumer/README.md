# AmigaOS 3.1 independent disposable consumer

Consumer workflow demonstrating genuine bounded AmigaOS 3.1 application/utility
execution on an **independently provisioned and admitted** WinUAE disposable
target under [`ADR-0014`](../../docs/adr/0014-independent-disposable-target-registration-and-admission.md).

Unlike [`examples/amigaos31-reference-consumer/`](../amigaos31-reference-consumer/README.md)
(which replays statically inspected facts offline on the published `0.1.0rc2`
wheel), this consumer installs a **non-editable wheel built from the exact
`0.1.0rc3.dev0` development revision**, selects an independently registered
host target (`registered_target`), launches WinUAE exclusively inside
`ManagedSession`, executes Commodore AmigaOS 3.1 `C:Avail` (`avail 40.1`) on the
live Workbench environment, evaluates an independent memory-pool conservation
oracle, inspects all 9 durable lifecycle artefacts, verifies `RAM:` cleanup and
memory reclamation, and verifies process termination and loopback endpoint
release on exit.

## Install the development revision wheel (non-editable)

Build a wheel from the exact committed revision under test and install it into a
dedicated consumer virtual environment with `PYTHONPATH` unset:

```bash
python -m venv .venv-consumer
# Windows: .venv-consumer\Scripts\Activate.ps1
# Linux:   source .venv-consumer/bin/activate
python -m pip install -U pip
python -m pip install "pillow>=10" "capstone>=5"
python -m pip install --no-deps atestframework-0.1.0rc3.dev0-py3-none-any.whl
atest --version    # atest 0.1.0rc3.dev0 (distinct from published 0.1.0rc2)
```

Do **not** pass `--editable`, and do **not** put the framework checkout on
`PYTHONPATH`. `workflow.py` verifies `direct_url.json`, the wheel archive
SHA-256, that the wheel digest differs from published `0.1.0rc2`
(`65b247e7c2daa5bdd6a02981bbb46407cd696cfcac0bde86723c1c805aa28225`), and
that `atestframework` loads from inside the virtual environment prefix.

## Consumer target selection (`consumer-target.json`)

Consumer target configuration selects a host-registered disposable target by
`registered_target`; it never supplies admission authority (`objective_authorised`),
loopback port overrides, secrets, or disposition bypass directories:

```json
{
  "adapter": "disposable_lifecycle",
  "target_id": "consumer-amigaos31-avail-workload",
  "registered_target": "amigaos31-a4000-indep-1",
  "registry_dir": "%ATEST_TARGET_REGISTRY_DIR%",
  "adapter_options": {
    "amigent_src": "D:\\Development\\per\\amigent\\src"
  }
}
```

## Run the genuine workflow

With the target provisioned and registered via
`tools/provision_amigaos31_disposable_target.py` (see
[`docs/targets/amigaos31-independent-disposable-provisioning.md`](../../docs/targets/amigaos31-independent-disposable-provisioning.md)):

```bash
python workflow.py \
  --wheel <path-to-0.1.0rc3.dev0-wheel> \
  --expected-commit <40-hex-commit-sha> \
  --target amigaos31-a4000-indep-1 \
  --registry-dir <host-target-registry-dir> \
  --amigent <path-to-amigent-src> \
  --summary <new-summary-file.json>
```

`--summary` is write-once and refuses to overwrite an existing file. Every
emulator launch runs inside `python -m atestframework.session.cli run`
(`ManagedSession`) with mandatory verified teardown.
