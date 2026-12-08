# Independent disposable onboarding

This guide is for a consumer who already has their own AmigaOS installation,
emulator and AmiGent tree. The framework does not ship ROMs, OS files, AmiGent
binaries, credentials, host authority records or workstation-local
configuration.

The published installable preview is
[`0.1.0rc3`](../releases/0.1.0rc3-developer-preview.md)
([`v0.1.0rc3`](https://github.com/AmanitaHouse/ATestFramework/releases/tag/v0.1.0rc3)).
The behaviour below is what that package does. `0.1.0rc2` admits only the
historical disposable identity `disposable-amigaos-a4000` on loopback port
`16801`, and that identity remains `TAINTED`.

Safe simulated use does not need any of this. Start with the
[Quick start](quick-start.md).

## What you select, and what you do not supply

Consumer target configuration names a machine that is already registered in
the host's single admission registry:

```json
{
  "adapter": "disposable_lifecycle",
  "target_id": "my-workload",
  "registered_target": "<registered-machine-id>",
  "adapter_options": {
    "amigent_src": "<path-to-amigent-src>"
  }
}
```

`registered_target` is the registered machine id. It is not a host, a port or
a path. Do not put `host`, `port`, `registry_dir`, `state_dir`, secrets or
`objective_authorised` in this file. A `registry_dir`, `--registry-dir` or
`ATEST_TARGET_REGISTRY_DIR` that is not the anchored registry is refused.
`disposable_lifecycle` without `registered_target` is refused.

## One authority, per user

Admission uses one anchor in the operating system's per-user state folder
(the Windows LocalAppData known folder, or `~/.local/state/atestframework/`
on Linux). A consumer process cannot point that anchor somewhere else.

Supported host boundary for establishing and reading that anchor:

- Windows or Linux, CPython 3.11 or later, unpackaged interpreters.
- On Windows, an interpreter running inside an app package (for example
  Microsoft Store Python, including a virtual environment created from it)
  may read an anchor that already exists at the real per-user path. It must
  not establish one. A package-private copy of the authority folder is
  refused.
- WSL is a different per-user location from Windows on the same machine and
  is refused rather than treated as a second authority.

The anchor is created from a framework checkout with
`tools/establish_host_admission_authority.py`. That script is not in the
wheel. Provisioning (`tools/provision_amigaos31_disposable_target.py`) is also
checkout-only. See
[`docs/targets/amigaos31-independent-disposable-provisioning.md`](../targets/amigaos31-independent-disposable-provisioning.md).

## Session ownership

Contact is allowed only inside a `ManagedSession` that owns the registered
endpoint. The installed package provides
`python -m atestframework.session.cli` (`inspect`, `verify-prelaunch`, `run`,
`reap`). The session launches the emulator, records the process before work
starts, and tears it down on success, failure, timeout, exception and
cancellation. Completion counts only when the process, its descendants and
the endpoint are verified gone. An endpoint that is already in use is
refused; the framework does not terminate a process it did not start.

From a checkout, `python tools/disposable_winuae_session.py` forwards to that
session CLI. The tool is not in the wheel.

## Qualification limits

[ADR-0015](../adr/0015-amigaos31-execution-environment-qualification-profile.md)
qualifies a standard Commodore AmigaOS 3.1 disposable profile before an
application lifecycle is accepted. A qualified pass on that profile does not
qualify ApolloOS, does not clear a held target, and does not authorise
unrestricted EXEC. The unidentified first-use allocation recorded with
qualification is not treated as reclaimed. The reclaim tolerance remains
64 bytes.

## What stays refused

- Genuine non-loopback confined Echo contact, including when an operation
  name is merely added to the physical permit list.
- Unrestricted `exec`, `amiga_exec` and `physical_exec`.
- A held disposition, a foreign machine identity, a missing authority anchor
  and a run with no managed-session record.
- The historical machine `disposable-amigaos-a4000`. Port `16801` is only
  that machine's legacy sentinel (`DISPOSABLE_ENDPOINT`). New registrations
  use their own loopback port.

## Evidence versus current behaviour

Historical runs (including Copy run `5da95ea3` and the qualified application
run `cc42b040`) were executed with earlier development wheels that reported
`0.1.0rc3.dev0`. They are evidence about those revisions. They are not runs
of a published `0.1.0rc3` wheel, because that wheel does not exist yet.
Simulated observations, including fictional lifecycle authorisation, are not
live target results.
