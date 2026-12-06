# Application lifecycle and managed sessions

Two consumer interfaces are new in `0.1.0rc2` (they are absent from `0.1.0rc1`):

- **Generic application lifecycle** (`atestframework.lifecycle`): test that an
  application starts, becomes ready, does its work, shuts down in an orderly way and
  gives back what it took. The contract is
  [ADR-0013](../adr/0013-application-lifecycle-acceptance-contract.md).
- **Managed sessions** (`atestframework.session`): launch an emulator (or any
  session-owned process) so that it is always torn down and the teardown is
  verified. The standing requirement is in [`AGENTS.md`](../../AGENTS.md), Section 4.

Both are in the installed package. ApolloExplorer adopted them as an independent
consumer
([acceptance](../discovery/apolloexplorer-disposable-lifecycle-adoption-acceptance.md)).

## Application lifecycle

### What a lifecycle test checks

A lifecycle test uses the capability `lifecycle.application` and the execute
operation `observe_application_lifecycle`. The run records evidence for five
phases (startup, readiness, execution, shutdown, reclamation) and only succeeds when:

- the evidence is bound to this run, objective, target and session;
- termination was **orderly** (not a crash, a closed port or a process still running);
- every path the application created was acquired under an authorised operation
  and removed again, verified against the runner's own ownership ledger;
- free memory returned to the framework-captured baseline within the sealed
  reclaim tolerance (at most 64 bytes, `ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES`);
- final evidence was durably persisted after cleanup.

Malformed, stale, contradictory or unbound evidence fails closed. A failed
reclamation is a genuine defect finding, not an infrastructure error.

### Test definition

```json
{
  "id": "my.app_lifecycle",
  "description": "Application lifecycle: startup, readiness, shutdown, reclaim",
  "environment": "cli_without_workbench",
  "required_capabilities": ["lifecycle.application", "sim.baseline", "sim.cleanup", "sim.filesystem"],
  "resources": {"min_free_bytes": 100, "max_scratch_bytes": 65536},
  "safety": {"write_scope": "ram_volatile"},
  "prepare": [],
  "execute": [{"op": "observe_application_lifecycle", "scenario": "ok"}],
  "assertions": [{"kind": "output_equals", "value": "LIFECYCLE_PROTOCOL_OK"}],
  "evidence": [{"kind": "stdout"}, {"kind": "application_lifecycle"}, {"kind": "baseline"}],
  "cleanup": [],
  "cleanup_verify": []
}
```

Rules enforced at load time: `write_scope` must be `ram_volatile`, the
`application_lifecycle` evidence kind is mandatory, and lifecycle tests cannot be
mixed with directory observation or the confined micro-app operations. The
lifecycle itself accounts for the paths the application creates, so `prepare` and
`cleanup` may be empty. A real-target test declares the environment the adapter
reports (typically `workbench`) and any `prepare`/`cleanup` operations it needs,
for example a staging directory with `mkdir` and `rmdir`; those operations must
also be permitted by the authorisation.

### Running offline (simulated)

The `simulated` adapter seals a **fictional** authorisation for itself, so the test
above runs with no target:

```bash
atest run tests/app_lifecycle.json --target-config targets/simulated.json
```

`scenario` selects simulated behaviour; `ok` is the orderly path. This is how
[`examples/consumer/tests/app_lifecycle.json`](../../examples/consumer/tests/app_lifecycle.json)
is exercised in Host CI. A fictional authorisation never authorises a real target.

### Running against a real target

A non-fictional run needs an authorisation **supplied by the caller**, sealed for
exactly this objective, target, session, test and set of operations. Adapters
cannot authorise themselves, and the CLI does not create real authorisations.
Use the Python API:

```python
from atestframework.disposition.store import DispositionStore
from atestframework.lifecycle import LifecycleRunner, seal_lifecycle_objective_authorisation
from atestframework.model import load_test_file

defn = load_test_file("tests/app_lifecycle.json")
auth = seal_lifecycle_objective_authorisation(
    objective_id="objective.my-app.lifecycle",
    target_id="my-disposable-target",
    session_id="session-20261206T000000Z",
    test_id=defn.id,
    permitted_prepare=[{"op": o.op, "args": dict(o.args)} for o in defn.prepare],
    permitted_execute=[{"op": o.op, "args": dict(o.args)} for o in defn.execute],
    permitted_cleanup=[{"op": o.op, "args": dict(o.args)} for o in defn.cleanup],
    fictional=False,
    max_reclaim_tolerance_bytes=0,
)
runner = LifecycleRunner(DispositionStore(state_dir), adapter,
                         target_id="my-disposable-target", machine_id="my-disposable-target")
result = runner.run(defn, lifecycle_authorisation=auth)
```

`adapter` is a lifecycle-capable adapter: the built-in `disposable_lifecycle`
(disposable WinUAE through AmiGent), or a consumer adapter registered with
`register_adapter` that knows how to start and stop your application. Application
protocol knowledge belongs in the consumer project, not in the framework.

### Building blocks for consumer adapters

| Name | Purpose |
| --- | --- |
| `LIFECYCLE_CAPABILITY` | `"lifecycle.application"`. |
| `LifecycleObjectiveAuthorisation`, `seal_lifecycle_objective_authorisation`, `PermittedOperation` | Sealed authorisation; direct construction is refused. |
| `ApplicationLifecycleEvidence`, `build_orderly_lifecycle_evidence`, `validate_application_lifecycle_evidence` | Evidence model, builder for harness-produced evidence, and the validator the runner applies. |
| `TerminationClass` | `ORDERLY`, `CRASH`, `PORT_CLOSED_WITHOUT_ORDERLY`, `STILL_RUNNING`, `UNKNOWN`. |
| `EvidenceProvenance`, `ObservationArtefact`, `RetainedArtefactStore`, `sha256_hex` | `observed` evidence must reference retained artefacts whose digests the framework re-verifies. |
| `VerifiedAcquisition`, `SessionOwnershipLedger` | Runner-controlled ownership; adapter claims alone are never trusted. |
| `ReferenceLifecycleFixture` | Offline reference adapter demonstrating the full evidence chain. |

## Managed sessions

### Why

A test-owned emulator must never be left running, and an emulator the session did
not start must never be terminated. `ManagedSession` enforces both:

- the process is recorded before anything else happens and is torn down on normal
  completion, failure, watchdog timeout, exception, cancellation (SIGINT, SIGTERM,
  SIGBREAK, SIGHUP) and interpreter exit;
- if the harness dies, the operating system kills the emulator (Windows job object
  with kill-on-close; Linux parent-death signal), and the next session start reaps
  the orphan;
- completion is reported only when the process, every descendant and the endpoint
  are verified gone (`TeardownReport.verified`); unknown counts as failure;
- an occupied endpoint causes refusal, never termination.

Managed sessions require a Windows or Linux host.

### Using a session

```python
from pathlib import Path
from atestframework.session import Endpoint, ManagedSession, SessionSpec

spec = SessionSpec(
    name="my-emulator",
    argv=["/path/to/emulator", "--config", "/path/to/disposable.cfg"],
    record_dir=Path(".atestframework/sessions"),
    endpoint=Endpoint("127.0.0.1", 16801),   # waited for; must be free at start
    max_duration=1800,                       # watchdog, seconds
    identity_image_needle="emulator",        # executable name check for reaping
)
with ManagedSession(spec) as session:
    run_tests_against("127.0.0.1", 16801)
    # session.mark_outcome("failure") records a failed workload
# Leaving the block tears down and verifies; SessionTeardownError if not verified.
```

| Name | Purpose |
| --- | --- |
| `SessionSpec`, `Endpoint` | What to launch, where to record it, which endpoint it serves, timeouts. |
| `ManagedSession` | Context manager; `start()`, `teardown(reason)`, `teardown_report`, `mark_outcome()`. |
| `BoundProcess` | Run a helper or workload process that cannot outlive the harness. |
| `require_managed_session(endpoint)` | Call at the start of a tool that contacts a session-owned target; refuses unless a running session owns that endpoint (via `ATEST_MANAGED_SESSION_RECORD`). |
| `reap_orphaned_sessions(record_dir)` | Close recorded sessions whose harness is gone (exact process identity only). |
| `close_verified_process(identity, ...)` | Close an already-running process only after verifying its exact identity. |
| `load_session_records`, `process_identity`, `ProcessIdentity` | Inspection. |
| `SessionError`, `SessionRefused`, `SessionLaunchError`, `SessionTeardownError`, `SessionCancelled` | Failures; `SessionCancelled` derives from `BaseException` so workloads cannot swallow it. |
| `ManagedSession.leave_running_with_operator_authorisation(ref)` | The only way to leave a session running, recorded against an operator authorisation. |

### Selecting a registered disposable target from CLI (`0.1.0rc3.dev0+`)

Under [ADR-0014](../adr/0014-independent-disposable-target-registration-and-admission.md),
an operator provisions and registers an independent disposable target in the
host `DisposableTargetRegistry` (see
[`docs/targets/amigaos31-independent-disposable-provisioning.md`](../targets/amigaos31-independent-disposable-provisioning.md)).
Consumer target configuration then **selects** that registered target via
`registered_target`. It does not supply `host`, `port`, secrets, `state_dir`
overrides, `objective_authorised` or a registry location:

```json
{
  "adapter": "disposable_lifecycle",
  "target_id": "my-amigaos31-workload",
  "registered_target": "<registered-machine-id>",
  "adapter_options": {
    "amigent_src": "D:\\Development\\per\\amigent\\src"
  }
}
```

The registry is always the host's single authoritative admission registry,
pinned by the operator-established host admission authority anchor. A
`registry_dir`, `--registry-dir` or `ATEST_TARGET_REGISTRY_DIR` naming any
other location is refused. `disposable_lifecycle` without `registered_target`
is refused.

When invoked inside `python -m atestframework.session.cli run --target <machine_id> --objective <objective_id> -- atest run ...`,
`atest` verifies the registration digests, storage isolation, authoritative
disposition, active `ManagedSession` process/listener ownership, and objective
grant before sealing the non-fictional `LifecycleObjectiveAuthorisation` for the
run. On standard Commodore AmigaOS 3.1, `observe_application_lifecycle` also
admits bounded `"command": "C:Avail"` paired with the `avail_memory_table_valid`
assertion (`EXEC` remains prohibited).

### Disposable WinUAE

`atestframework.session.winuae` provides `registered_disposable_winuae_spec`,
`inspect_uae_configuration`, `verify_winuae_live_process`, `WinUAEVerifier`,
`disposable_winuae_spec`, `resolve_winuae_paths` (`ATEST_WINUAE_EXE`,
`ATEST_WINUAE_CONFIG`), `verify_disposable_uae_config` (requires
`bsdsocket_emu=true` and `use_gui=no`; the configuration is checked, never
rewritten) and `DISPOSABLE_ENDPOINT` (`127.0.0.1:16801` legacy sentinel).

The installed package includes `python -m atestframework.session.cli`
(`inspect`, `verify-prelaunch`, `run`, `reap`) so non-editable wheel consumers
can launch registered WinUAE targets inside `ManagedSession` with verified
teardown without depending on repository-only scripts. From a framework
checkout, `python tools/disposable_winuae_session.py` also forwards `--target`
to the registry-backed session CLI and enforces authoritative disposition before
launch.

## Not claimed

- Long-running application or daemon lifecycle support beyond one orderly
  start-to-shutdown cycle.
- Automatic recovery or re-admission of a held target.
- Emulators other than WinUAE have no ready-made specification; `SessionSpec` is
  generic, but other emulators have not been exercised.
