# ADR-0014: Independent Disposable Target Registration and Admission

- **Status:** Accepted
- **Decision Basis:** Agreed Requirement (`INDEPENDENT_DISPOSABLE_TARGET_ADMISSION` under [`ADR-0012`](0012-objective-level-operator-authorisation.md))
- **Date:** 2026-12-06
- **Amends / clarifies:** [`ADR-0002`](0002-target-platform-progression-and-environments.md), [`ADR-0006`](0006-common-test-lifecycle.md), [`ADR-0012`](0012-objective-level-operator-authorisation.md), [`ADR-0013`](0013-application-lifecycle-acceptance-contract.md)
- **Does not supersede:** published developer previews `0.1.0rc1` and `0.1.0rc2`, preserved ApolloOS/ApolloExplorer defect records, or the authoritative `TAINTED` disposition of `disposable-amigaos-a4000`

## Context

Prior disposable-target execution (`GENUINE_DISPOSABLE_LIFECYCLE_OBSERVATION`, `APOLLOEXPLORER_DISPOSABLE_LIFECYCLE_ADOPTION`) hardcoded a single machine identity (`disposable-amigaos-a4000`) and a single loopback endpoint (`127.0.0.1:16801`) in `atestframework.adapt.amigent.disposable_endpoint` and `atestframework.session.winuae`. When ApolloExplorer lifecycle run `289d6efd-75cd-4106-8347-935935f17f9e` detected an unreclaimed `209,728`-byte allocation and left `disposable-amigaos-a4000` `TAINTED`, the offline AmigaOS 3.1 reference increment (`AMIGAOS_REFERENCE_CONSUMER_WORKFLOW`, PR #41) demonstrated that Phase 5 multi-target expansion was architecturally blocked:

1. Replacing the hardcoded `machine_id` and `port` with caller-supplied values would allow a consumer configuration to rename a held environment, point a fresh `--state-dir` at shared disks, or attach to an unverified process.
2. Existing loopback-capable entry points (`confined_echo_shell` / `PhysicalEchoShellAdapter`, `disposable_lifecycle` / `DisposableLifecycleAdapter`, and `tools/disposable_winuae_session.py`) did not uniformly bind target registration, full writable-storage isolation, authoritative disposition, objective authorisation, and live `ManagedSession` process ownership before launch and before target contact.
3. Unmodified Commodore AmigaOS 3.1 `SYS:C` ships `Echo` as a Kickstart ROM Shell resident rather than a disk executable `C:Echo`, whereas `C:Avail` (`$VER: avail 40.1 (9.2.93)`) is a documented Commodore disk utility in `SYS:C`. Admitting arbitrary commands or general `amiga_exec` remains prohibited.

## Decision

### Agreed Requirements

1. **Authoritative host-side target registration (`DisposableTargetRegistry`):**
   Introduce a transport-independent registration and admission layer in `atestframework.admit.disposable_registry` binding:
   - immutable `machine_id` (`validate_target_id`);
   - verified emulator executable path and SHA-256 digest;
   - verified emulator configuration path and SHA-256 digest;
   - structured `ProvisioningProvenance` (forbidding unverified clones of held targets or provenance rooted inside held writable storage);
   - complete canonicalised writable storage inventory (`WritableStorageMount`) and declared read-only media (`ReadOnlyMediaRef`);
   - canonical `authoritative_disposition_dir` owning the machine's `DispositionStore` and exclusive lock;
   - unique loopback `Endpoint` (`127.0.0.1:<port>`);
   - permitted capabilities, permitted adapters, and explicit host-side `ObjectiveAuthorisationGrant` records.

2. **Consumer configuration selects; host registration authorises:**
   Consumer `TargetConfig` selects a registered target via `registered_target` (with optional `registry_dir` locating the host registry). Consumer configuration cannot invent admission authority, override the registered endpoint or machine identity, substitute a fresh `--state-dir` to evade a hold, or self-authorise objectives or capabilities.

3. **Transport-independent core with WinUAE integration layer:**
   Keep target registration, path canonicalisation, alias/overlap algebra, disposition binding, and session-binding verification transport- and emulator-independent in `atestframework.admit.disposable_registry`. Confine `.uae` configuration parsing (`use_gui=no`, `bsdsocket_emu=true`, debugger/automount prohibition, extraction of `filesystem2`, `filesystem`, `uaehf*`, `hardfile*`, `floppy*`, `statefile*`, `flash_file`, `rtc_file`, `cart_file`, `cdimage*`, `tape*`, `sd*`, and `kickstart_*rom_file`) and live WinUAE OS command-line inspection (`winuae.exe` and `winuae64.exe`) to `atestframework.session.winuae`.

4. **Writable storage isolation and filesystem alias rejection:**
   - Reject shared, aliased, or ancestor/descendant-overlapping writable storage across distinct targets, and reject any `.uae` configuration containing relative, missing, unparseable, or undeclared writable storage or host-drive automounting.
   - Canonicalise host paths using `os.path.realpath` (resolving POSIX symbolic links and Windows NTFS junctions, directory symbolic links, mount points, and 8.3 names), `os.path.normcase`, `(st_dev, st_ino)` file-identity comparison where supported, and bounded traversal of writable directory trees to detect nested symbolic links or Windows reparse points (`FILE_ATTRIBUTE_REPARSE_POINT`) escaping or aliasing another target's storage.
   - Permit shared read-only Kickstart ROMs and explicitly read-only installation media provided they exist, match any pinned SHA-256 digest, and never overlap any target's writable storage.

5. **Machine-bound disposition and preservation of `disposable-amigaos-a4000`:**
   - Bind `DispositionStore` and exclusive `in_progress` locking to `registration.authoritative_disposition_dir` under `registration.machine_id`. Changing workload `target_id`, consumer working directory, endpoint, or `--state-dir` cannot bypass a hold; mismatched `--state-dir` or `DispositionStore` roots are refused before launch and before target contact.
   - Preserve `disposable-amigaos-a4000` (`127.0.0.1:16801`, writable trees under `disposable-r92-a4000`, authoritative `TAINTED` record bound to `289d6efd-75cd-4106-8347-935935f17f9e`) as a protected sentinel without migrating, modifying, or clearing its state. Any attempt to launch `disposable-amigaos-a4000` or alias its storage or port fails closed before emulator launch.

6. **Closing legacy and alternative real-target loopback bypasses:**
   - Require every real-target AmiGent adapter (`DisposableLifecycleAdapter`, `PhysicalEchoShellAdapter`, `PhysicalDosRegressionAdapter`, `PhysicalNativeCoverageAdapter`, `PhysicalFormalObservationAdapter`) targeting a loopback address (`127.0.0.0/8`, `::1`, `localhost`) to pass registered disposable target admission, authoritative disposition verification, and live `ManagedSession` ownership verification before any channel contact.
   - Require `ManagedSession` (`AGENTS.md` Section 4) for every emulator launch, embedding target-binding metadata (`machine_id`, `config_path`, `config_sha256`, `emulator_sha256`, `objective_id`) in the session record and verifying live PID, creation token, image, OS command-line `.uae` argument, and exclusive TCP listener ownership before application testing, followed by mandatory verified teardown (`TeardownReport.verified`).

7. **Pre-application runtime verification and bounded `C:Avail` capability addition:**
   - Before executing a disposable workload, verify and retain observations of running emulator identity, endpoint ownership, target screen health, actual OS runtime (`sysinfo`, `volumes`), actual AmiGent channel capabilities (`tasks`, `list_dir`, `screen_text`, `ui_tree`), and memory baseline. Unknown or incomplete observations fail closed.
   - Keep `observe_amiga_dos_command` locked to `C:Echo ATEST_ORACLE_OK`. Add a narrowly bounded command parameter on `observe_application_lifecycle` restricted to the sealed two-entry allowlist `{"C:Echo ATEST_ORACLE_OK", "C:Avail"}` (zero arguments for `C:Avail`, `RAM:` working directory, 512-byte capture ceiling, `NewShell` / `C:Execute` / `EndShell` staging cleanup, task-termination check, and unchanged 64-byte reclaim clamp), paired with a deterministic `Avail` memory-table parser and oracle (`avail_memory_table_valid`). General `amiga_exec` / `EXEC` remains strictly prohibited.

8. **Threat model:**
   These controls protect against accidental bypass, stale or mismatched sessions, configuration drift, filesystem aliasing, and unverified target admission. They do not claim host-OS sandboxing against arbitrary trusted Python code running with the operator's credentials.

## Rationale

- **Registry over caller-supplied overrides:** Widening `require_disposable_endpoint` to accept arbitrary `machine_id` and `port` values from consumer JSON would permit silent hold evasion and shared-disk corruption.
- **Layered verification:** Separating generic registration/alias checks from WinUAE `.uae` and WMI/`/proc` inspection preserves `ADR-0001` transport/provider independence while still catching WinUAE-specific hazards such as duplicate `filesystem2`/`uaehf` definitions, `statefile` writes, and `automount_drives=true`.
- **Clean AmigaOS 3.1 compatibility without general `EXEC`:** Admitting `C:Avail` as a single allowlisted read-only Commodore utility avoids both fabricating a non-Commodore `C:Echo` binary on a clean AmigaOS 3.1 system volume and opening unrestricted command execution.

## Consequences

### Positive

- Multiple genuinely independent disposable environments can be provisioned, registered, audited, launched under `ManagedSession`, and exercised by installed-wheel consumers without weakening `TAINTED` holds.
- Pre-launch and pre-contact failures occur deterministically before any emulator or target mutation when identity, storage, configuration digest, disposition, endpoint, session, or objective authorisation is invalid.

### Negative and Trade-Offs

- Provisioning a new disposable target requires explicit host-side registration and objective grant metadata before `atest` or `ManagedSession` will admit it.
- Writable directory mounts containing symlinks or Windows junctions pointing outside the mount root or into another target's storage are refused rather than silently followed.

### Operational Implications

- Post-`0.1.0rc2` development builds carry PEP 440 development version `0.1.0rc3.dev0` so non-editable wheel installations of development revisions remain structurally distinct from the published `0.1.0rc2` artefacts.
- All emulator executions continue to run exclusively inside `ManagedSession` with verified process, descendant, and endpoint teardown.

## Assumptions

- Host filesystems report stable canonical paths via `os.path.realpath` (`GetFinalPathNameByHandleW` on Windows, symlink resolution on POSIX) for mounted directories and files.
- WinUAE `bsdsocket.library` emulation binds guest TCP listeners on `127.0.0.1:<port>` within the launched `winuae.exe` / `winuae64.exe` process.

## Unresolved Matters

- Reclaim-verified recovery of the held `disposable-amigaos-a4000` target remains deferred to a separately authorised objective.
- Non-WinUAE emulator backends (for example FS-UAE or Amiberry) can register configurations once dedicated configuration/process verifiers are added, which are out of scope for this objective.
- Parallel execution across multiple simultaneously running disposable sessions remains deferred under [`ADR-0007`](0007-sequential-test-execution-default.md).

## Related Documents

- [`ADR-0001`](0001-amigent-independence-and-mcp-abstraction.md)
- [`ADR-0006`](0006-common-test-lifecycle.md)
- [`ADR-0012`](0012-objective-level-operator-authorisation.md)
- [`ADR-0013`](0013-application-lifecycle-acceptance-contract.md)
- [`docs/targets/amigaos31-winuae-reference-profile.md`](../targets/amigaos31-winuae-reference-profile.md)
