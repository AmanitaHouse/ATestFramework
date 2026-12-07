# ADR-0014: Independent Disposable Target Registration and Admission

- **Status:** Accepted
- **Decision Basis:** Agreed Requirement (`INDEPENDENT_DISPOSABLE_TARGET_ADMISSION` under [`ADR-0012`](0012-objective-level-operator-authorisation.md))
- **Date:** 2026-12-06
- **Amends / clarifies:** [`ADR-0002`](0002-target-platform-progression-and-environments.md), [`ADR-0006`](0006-common-test-lifecycle.md), [`ADR-0012`](0012-objective-level-operator-authorisation.md), [`ADR-0013`](0013-application-lifecycle-acceptance-contract.md)
- **Does not supersede:** published developer previews `0.1.0rc1` and `0.1.0rc2`, preserved ApolloOS/ApolloExplorer defect records, or the authoritative `TAINTED` disposition of `disposable-amigaos-a4000`

## Context

Prior disposable-target execution (`GENUINE_DISPOSABLE_LIFECYCLE_OBSERVATION`, `APOLLOEXPLORER_DISPOSABLE_LIFECYCLE_ADOPTION`) hardcoded a single machine identity (`disposable-amigaos-a4000`) and a single loopback endpoint (`127.0.0.1:16801`) in `atestframework.adapt.amigent.disposable_endpoint` and `atestframework.session.winuae`. When ApolloExplorer lifecycle run `289d6efd-47ce-4180-87c8-0d5f14abb998` on the disposable WinUAE **AmigaOS 3.1** target detected `209,728` bytes not reclaimed after `ApolloExplorerSrv` exited and left `disposable-amigaos-a4000` `TAINTED`, the offline AmigaOS 3.1 reference increment (`AMIGAOS_REFERENCE_CONSUMER_WORKFLOW`, PR #41) demonstrated that Phase 5 multi-target expansion was architecturally blocked:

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
   Consumer `TargetConfig` selects a registered target via `registered_target`. The registry is always the host's single authoritative admission registry (requirement 9); a consumer-supplied `registry_dir`, `--registry-dir` or `ATEST_TARGET_REGISTRY_DIR` naming any other location is refused. Consumer configuration cannot invent admission authority, override the registered endpoint or machine identity, substitute a fresh `--state-dir` to evade a hold, or self-authorise objectives or capabilities.

3. **Transport-independent core with WinUAE integration layer:**
   Keep target registration, path canonicalisation, alias/overlap algebra, disposition binding, and session-binding verification transport- and emulator-independent in `atestframework.admit.disposable_registry`. Confine `.uae` configuration parsing (`use_gui=no`, `bsdsocket_emu=true`, debugger/automount prohibition, extraction of `filesystem2`, `filesystem`, `uaehf*`, `hardfile*`, `floppy*`, `statefile*`, `flash_file`, `rtc_file`, `cart_file`, `cdimage*`, `tape*`, `sd*`, and `kickstart_*rom_file`) and live WinUAE OS command-line inspection (`winuae.exe` and `winuae64.exe`) to `atestframework.session.winuae`.

4. **Writable storage isolation and filesystem alias rejection:**
   - Reject shared, aliased, or ancestor/descendant-overlapping writable storage across distinct targets, and reject any `.uae` configuration containing relative, missing, unparseable, or undeclared writable storage or host-drive automounting.
   - Canonicalise host paths using `os.path.realpath` (resolving POSIX symbolic links and Windows NTFS junctions, directory symbolic links, mount points, and 8.3 names), `os.path.normcase`, `(st_dev, st_ino)` file-identity comparison where supported, and bounded traversal of writable directory trees to detect nested symbolic links or Windows reparse points (`FILE_ATTRIBUTE_REPARSE_POINT`) escaping or aliasing another target's storage.
   - Permit shared read-only Kickstart ROMs and explicitly read-only installation media provided they exist, match any pinned SHA-256 digest, and never overlap any target's writable storage.

5. **Machine-bound disposition and preservation of `disposable-amigaos-a4000`:**
   - Bind `DispositionStore` and exclusive `in_progress` locking to `registration.authoritative_disposition_dir` under `registration.machine_id`. Changing workload `target_id`, consumer working directory, endpoint, or `--state-dir` cannot bypass a hold; mismatched `--state-dir` or `DispositionStore` roots are refused before launch and before target contact.
   - Preserve `disposable-amigaos-a4000` (disposable WinUAE AmigaOS 3.1, `127.0.0.1:16801`, writable trees under the historically named `disposable-r92-a4000` directory, authoritative `TAINTED` record bound to `289d6efd-47ce-4180-87c8-0d5f14abb998`) as a protected sentinel without migrating, modifying, or clearing its state. Any attempt to launch `disposable-amigaos-a4000` or alias its storage or port fails closed before emulator launch.

6. **Closing legacy and alternative real-target loopback bypasses:**
   - Require every real-target AmiGent adapter (`DisposableLifecycleAdapter`, `PhysicalEchoShellAdapter`, `PhysicalDosRegressionAdapter`, `PhysicalNativeCoverageAdapter`, `PhysicalFormalObservationAdapter`) targeting a loopback address (`127.0.0.0/8`, `::1`, `localhost`) to pass registered disposable target admission, authoritative disposition verification, and live `ManagedSession` ownership verification before any channel contact.
   - Require `ManagedSession` (`AGENTS.md` Section 4) for every emulator launch, embedding target-binding metadata (`machine_id`, `config_path`, `config_sha256`, `emulator_sha256`, `objective_id`) in the session record and verifying live PID, creation token, image, OS command-line `.uae` argument, and exclusive TCP listener ownership before application testing, followed by mandatory verified teardown (`TeardownReport.verified`).

7. **Pre-application runtime verification and bounded `C:Avail` capability addition:**
   - Before executing a disposable workload, verify and retain observations of running emulator identity, endpoint ownership, target screen health, actual OS runtime (`sysinfo`, `volumes`), actual AmiGent channel capabilities (`tasks`, `list_dir`, `screen_text`, `ui_tree`), and memory baseline. Unknown or incomplete observations fail closed.
   - Keep `observe_amiga_dos_command` locked to `C:Echo ATEST_ORACLE_OK`. Add a narrowly bounded command parameter on `observe_application_lifecycle` restricted to the sealed two-entry allowlist `{"C:Echo ATEST_ORACLE_OK", "C:Avail"}` (zero arguments for `C:Avail`, `RAM:` working directory, 512-byte capture ceiling, `NewShell` / `C:Execute` / `EndShell` staging cleanup, task-termination check, and unchanged 64-byte reclaim clamp), paired with a deterministic `Avail` memory-table parser and oracle (`avail_memory_table_valid`). General `amiga_exec` / `EXEC` remains strictly prohibited.

8. **Threat model:**
   These controls protect against accidental bypass, stale or mismatched sessions, configuration drift, filesystem aliasing, and unverified target admission. They do not claim host-OS sandboxing against arbitrary trusted Python code running with the operator's credentials.

### Admission-integrity amendments (PR #42 correction pass)

The following requirements correct weaknesses demonstrated during review of the first implementation. They take precedence over any earlier wording above.

9. **Single host admission authority:**
   - One per-user host admission authority anchor (`host-admission-authority.json`) pins the authoritative registry root and the verified protected-target declarations. It is located through the operating system's per-user local application data location (Windows known-folder `LocalAppData`; on POSIX, `~/.local/state/atestframework/` resolved from the password database) and is not overridable by environment variables or consumer configuration.
   - The anchor is created once, exclusively, through `tools/establish_host_admission_authority.py`. Re-anchoring to a different root, or adding protected declarations after establishment, is refused.
   - The exact anchor configuration is prepared and verified before installation. `--verify-only` runs every establishment check without writing the anchor, the registry root or any other file. The checks are: the registry root exists canonically; each protected declaration verifies against its configurations; declarations do not repeat an identity or port; the registry root and every registered target stay clear of protected storage, configurations, disposition and ports; and no emulator configuration under the declared completeness scan roots mounts protected storage unless it is declared for that target. A configuration whose mounted storage cannot be determined refuses the scan.
   - Completeness scan roots are mandatory on every establishment path (API, command-line flags and prepared file). They must cover the directory containing the registry root and every declared or registered configuration and disposition directory. Every held disposition record found under them must belong to a registered target's store, a declared protected target's store, or a provably older copy of that declared store. Location never confers authority: a copy is accepted only when its record is strictly older than the declared record, and no record of that target cites recovery evidence inside one of its other stores. Exchanging a store with its copy is therefore refused. An unreadable directory, configuration or record, or a link resolving outside the scan roots, refuses rather than being skipped. Omitted or empty protected declarations therefore cannot anchor a host on which held state exists.
   - The production trust boundary is installation of the per-user anchor through `tools/establish_host_admission_authority.py`, as authorised configuration. That tool always adds the framework's own host state (`.atestframework/host-state`) to the scan roots. While the reserved legacy target is held in the framework's legacy store (`disposable-lifecycle-acceptance/disposition`, the store the legacy tools write), the tool requires the legacy declaration to name exactly that store. An alternative registry root or narrower scan roots cannot leave it out. The library functions carry no knowledge of the framework host state. Isolated tests use them with the anchor location redirected inside the test process, and they are not a supported installation path.
   - Installing the anchor is routine authorised configuration carried out by the local agent (Cursor) within an authorised objective ([`ADR-0012`](0012-objective-level-operator-authorisation.md)). It is not a manual operator task.
   - Without an anchor, all disposable admission is refused. A requested registry location that is not canonically identical to the anchored root is refused, so a duplicate registration under another root cannot bypass a hold.

10. **Durable disposition initialisation at registration:**
    - Registering a new target initialises its authoritative disposition durably: the directory structure is created and a `CLEAN` record is written carrying a `registration_binding` (`machine_id`, registry root, authoritative disposition directory, `registered_at`, `initialised_at`). The registration records `disposition_initialised_at`.
    - Registration refuses a disposition directory that already holds state; it never adopts or resets existing state.
    - Thereafter a missing, corrupt, unbound or relocated record, a missing directory, or a registration lacking durable initialisation refuses admission. Lost state is never defaulted to `CLEAN` and is never recreated by a refusal.

11. **Fail-closed protected storage:**
    - Protected targets are declared explicitly in the anchor with their configurations, writable storage and disposition directory. A declaration whose disposition record is missing, whose configurations cannot be parsed, or whose declared writable storage does not match the storage its configurations mount is an unverifiable boundary and refuses admission.
    - Configuration include keys (`config_hardware_path`, `config_host_path`, `config_all_path`), aliased paths (symbolic links, junctions, non-canonical spellings), hard-linked configurations or keys, and hard-linked files nested inside writable storage are refused.
    - A candidate's writable storage must not contain or overlap the registry root, the anchor, or any target's configuration, key or disposition records, including its own. Every other registered target's storage boundary must remain verifiable.

12. **Runner-level binding and objective scope enforcement:**
    - `LifecycleRunner` binds every real-target loopback adapter run to the registered target before scope validation, disposition handling and contact: the disposition store must be the registration's authoritative directory, ownership must be the registered `machine_id`, and the strict disposition must be admissible.
    - The registered objective grant is enforced in full: permitted adapters, capabilities, prepare, execute (`permitted_execute_ops`, none unless declared) and cleanup operations, and allowed commands. An endpoint or session verification alone never admits contact.
    - Each contact requires a genuine binding issued by the framework and live `ManagedSession` admission. `disposable_lifecycle` without `registered_target` is refused.
    - A binding is admission for one run under one managed session. Binding requires live `ManagedSession` admission and records that session's identifier, emulator PID and creation token. Once the run holds the execution exclusion, the runner attaches the binding to the run identifier. Every contact then requires the bound run still to hold the authoritative exclusion (same run identifier, in progress, owned by this process) under the same session. Before attachment, only scope validation is admitted, never contact.
    - The runner revokes the binding when the run ends on every path: completion, refusal, interruption and exception, including exceptions that propagate out of the run. A revoked binding, or a reference to it retained by an adapter or any other caller, admits no further contact.

13. **Acceptance verdict independent of teardown:**
    Consumer acceptance is derived from complete, valid retained evidence: the actual recorded command return code, every evidence index item durably persisted, digest-verified durable artefacts, the expected disposition transition and the expected follow-up outcome. Verified teardown is reported separately and never implies workload or evidence acceptance. Demonstrated defect detection (`DEFECT_DETECTION_DEMONSTRATED`) is distinct from a functional application PASS.
    - Acceptance validates what the retained evidence means, not merely its presence and digests. Each post-cleanup observation's raw data must entail its semantic claim and agree with the final lifecycle evidence for the same run.
    - `FUNCTIONAL_PASS` requires satisfied assertions, a target verified healthy, orderly termination, confirmed filesystem cleanup, and measured reclamation within the sealed tolerance (at most 64 bytes), with no lifecycle issue, failed stage or message.
    - `DEFECT_DETECTION_DEMONSTRATED` requires the same healthy, orderly and cleaned-up evidence, with reclamation beyond the sealed tolerance as the only failure. The single lifecycle issue, the Stage 8 detail, the run message and the taint reason must each be exactly the reclamation failure for the measured values. Any additional failure is `REJECTED`, so defect detection cannot mask it.

### Authority location amendment (`HOST_ADMISSION_AUTHORITY_PORTABILITY`)

14. **One authority location for every interpreter:**
    - The anchor location is the real per-user location in requirement 9 for every interpreter. Normal admission, `--verify-only` and establishment apply one shared location boundary (`verify_authority_location`).
    - On Windows, an interpreter with app package identity is subject to MSIX file system virtualisation. This covers the Microsoft Store Python however it is launched (alias, full install path, or a virtual environment created from it). A folder it creates under the per-user folder is redirected into the package-private `LocalCache`, and its later reads prefer that private copy over the real file. Conventional interpreters see only the real file. This was verified on the operator's host ([`discovery/host-admission-authority-portability.md`](../discovery/host-admission-authority-portability.md)).
    - Any package-private copy of the authority folder (`Packages\<package>\LocalCache\Local\ATestFramework`) in any app package is a conflicting anchor. It refuses admission, verification and establishment until it is removed, whether or not a real anchor exists. A virtualised anchor therefore can neither act as an authority nor allow another one to be established. A package-private area that cannot be inspected refuses.
    - Every anchor read must resolve, through its open handle (`GetFinalPathNameByHandleW` on Windows, `/proc/self/fd` on Linux), to the real per-user location. Links, junctions and virtualisation that relocate the anchor or its folder are refused.
    - An existing authority folder must be a real directory in place. A link, junction or non-directory there is refused by the shared boundary. Verify-only therefore refuses it without writing, and establishment refuses it before creating anything, checking again immediately before the exclusive create.
    - Establishment checks the created file's location through its handle while the file is still empty, and writes the anchor content only after that check. If anything fails after the exclusive create (the location check, the final-path query itself, the write or the flush to disk), establishment removes the file this attempt created and refuses. It removes the file only while that path still refers to the same file, and never removes a pre-existing anchor. If that file cannot be removed, it holds no verified content and is refused as corrupt on every path until it is removed.
    - Packaged interpreters may read the anchor and admit through it, but establishment and `--verify-only` refuse them, because their writes cannot be guaranteed to reach the real location. The supported installation interpreter on Windows is a conventional (unpackaged) Python.
    - WSL interpreters resolve a different per-user location on the same Windows host, so admission, verification and establishment refuse under WSL.
    - `--verify-only` reports the real anchor location, the interpreter and its package identity, and what establishment would do: write a new anchor, or retain an existing one unchanged.
    - An anchor installed before this amendment is used unchanged. It is never relocated, recreated or re-anchored to suit the implementation.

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
- Each host requires a one-time admission authority anchor, installed as routine authorised configuration after verify-only preparation, before any disposable target is admitted.
- On Windows the anchor can be established only from a conventional (unpackaged) Python interpreter; packaged interpreters such as the Microsoft Store Python can admit through it but not install it. Disposable admission is not available from WSL. The authority is per Windows user account.
- Registrations created before requirement 10 (`amigaos31-a4000-indep-1` to `indep-5`) lack durable initialisation and are refused. They are held or uninitialised in any case and are preserved unchanged; they are not migrated.

### Operational Implications

- Post-`0.1.0rc2` development builds carry PEP 440 development version `0.1.0rc3.dev0` so non-editable wheel installations of development revisions remain structurally distinct from the published `0.1.0rc2` artefacts.
- All emulator executions continue to run exclusively inside `ManagedSession` with verified process, descendant, and endpoint teardown.

## Assumptions

- Host filesystems report stable canonical paths via `os.path.realpath` (`GetFinalPathNameByHandleW` on Windows, symlink resolution on POSIX) for mounted directories and files.
- WinUAE `bsdsocket.library` emulation binds guest TCP listeners on `127.0.0.1:<port>` within the launched `winuae.exe` / `winuae64.exe` process.

## Unresolved Matters

- Reclaim-verified recovery of the held `disposable-amigaos-a4000` target remains deferred to a separately authorised objective.
- The `1,480`-byte reclamation failure observed on Commodore AmigaOS 3.1 (`indep-4` run `bae2f9cd`, `indep-5` run `3134c1b5`) has no verified cause. It is retained as observed, with no cause assigned, the 64-byte clamp unchanged and no Shell pre-warming.
- Non-WinUAE emulator backends (for example FS-UAE or Amiberry) can register configurations once dedicated configuration/process verifiers are added, which are out of scope for this objective.
- Parallel execution across multiple simultaneously running disposable sessions remains deferred under [`ADR-0007`](0007-sequential-test-execution-default.md).

## Related Documents

- [`ADR-0001`](0001-amigent-independence-and-mcp-abstraction.md)
- [`ADR-0006`](0006-common-test-lifecycle.md)
- [`ADR-0012`](0012-objective-level-operator-authorisation.md)
- [`ADR-0013`](0013-application-lifecycle-acceptance-contract.md)
- [`docs/targets/amigaos31-winuae-reference-profile.md`](../targets/amigaos31-winuae-reference-profile.md)
- [`docs/discovery/host-admission-authority-portability.md`](../discovery/host-admission-authority-portability.md)
