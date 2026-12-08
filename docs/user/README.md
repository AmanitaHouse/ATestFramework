# Consumer documentation

For Amiga developers who want to test their own software with ATestFramework from
their own project.

| Document | Read it to |
| --- | --- |
| [Quick start](quick-start.md) | Install the package, write and run a first test, read the result. |
| [Writing tests](test-definition-reference.md) | Look up test-definition fields, operations, assertions, evidence and safety rules. |
| [Results and evidence](results-and-evidence.md) | Interpret exit status, result dimensions, evidence files and target holds. |
| [Installation, suites and extensions](installation-and-suites.md) | Configure targets, run suites, register custom operations, assertions and adapters. |
| [Application lifecycle and managed sessions](application-lifecycle-and-managed-sessions.md) | Test application start-up, shutdown and resource reclamation; run emulators with verified teardown. |
| [Capabilities and limitations](capabilities-and-limitations.md) | See what is supported, what is deliberately restricted and what is not yet available. |
| [Independent disposable onboarding](independent-disposable-onboarding.md) | Select a registered disposable target. The proposed `0.1.0rc3` package is not published; `0.1.0rc2` remains the published preview. |
| [Troubleshooting](troubleshooting.md) | Resolve installation, validation, target and session errors. |

A complete runnable consumer project is in
[`examples/consumer/`](../../examples/consumer/README.md).
