# Independent Disposable AmigaOS 3.1 Target Provisioning and Admission

> **Governance:** [`ADR-0014`](../adr/0014-independent-disposable-target-registration-and-admission.md), [`ADR-0013`](../adr/0013-application-lifecycle-acceptance-contract.md), [`ADR-0012`](../adr/0012-objective-level-operator-authorisation.md), [`AGENTS.md`](../../AGENTS.md) §4  
> **Scope:** Host-side provisioning, registration, storage isolation, disposition binding, and managed-session execution of independent WinUAE AmigaOS 3.1 reference targets.

---

## 1. Purpose

Earlier framework revisions (`0.1.0rc2` and prior) restricted real disposable
lifecycle testing to a single hardcoded machine identity
(`disposable-amigaos-a4000`) and loopback port (`127.0.0.1:16801`). Once that
machine entered an authoritative `TAINTED` hold, no independent disposable
target could be admitted without either recovering the held machine or modifying
framework constants.

Under [`ADR-0014`](../adr/0014-independent-disposable-target-registration-and-admission.md),
ATestFramework replaces that single-machine restriction with **verified,
reusable host-side target registration and admission** (`atestframework.admit.disposable_registry`),
paired with WinUAE configuration and live-process verification
(`atestframework.session.winuae`) and packaged session management
(`python -m atestframework.session.cli`).

The historical `disposable-amigaos-a4000` target (`127.0.0.1:16801`) and its
authoritative `TAINTED` disposition are preserved untouched as a protected
sentinel.

---

## 2. Legitimate Host Provisioning Sources

An independent AmigaOS 3.1 disposable target requires four read-only host
inputs, none of which is modified during provisioning or execution:

1. **WinUAE executable (standalone 64-bit):**
   - Verified host binary: `D:\Program Files\WinUAE\winuae64.exe` (WinUAE 6.0.3.0, SHA-256 `f3e55700fd811cd543fdfebf6c3221cfaa3d385828f110c6d3eb534c64503123`).
   - Compatible with `config_version=5.3.1` `.uae` configurations (`use_gui=no`, `bsdsocket_emu=true`).
   - Unrelated bundled emulators (such as AmiKit XE WinUAE 4.9.1) are neither assumed compatible nor touched.
2. **Read-only Kickstart 3.1 ROM:**
   - Verified host image: `D:\Development\per\amiga\amiga-os-310-a4000.rom` (524,288 bytes, Kickstart 40.68 A4000, ROM ID `D6BAE334`, SHA-256 `71236ed62c85394a3ad7d0d8d65405bac7a10083e06ba6b82120dacc7a00fe9a`).
   - Shared read-only across targets; verified disjoint from all writable storage.
3. **Clean Commodore AmigaOS 3.1 system file tree (`--base-os-dir`):**
   - Read-only upstream reference tree (`D:\Development\per\amiga\A4000Test\DH0`: Kickstart 40.68 / Workbench 40.42, 50 standard Commodore 3.1 utilities in `C:` including `Avail` 40.1 and `Version` 40.3, Cloanto Classic Support `S:Startup-Sequence` 40.5).
   - `tools/provision_amigaos31_disposable_target.py` structurally refuses any `--base-os-dir` that overlaps a held or registered target, verifies required Commodore 3.1 binaries, verifies absence of synthetic disk `C:Echo`, and excludes workstation developer customisations (`S/UserStartup`, `S/sasc`, `WBStartup/StormScreenManager*`).
4. **AmiGent daemon binary (`--amigentd-bin`):**
   - Verified binary (`amigentd`, SHA-256 `6d5f6d0e9e91b37eeb75c1d5fd379781826e587d82bd93fbf414656bd5d8466a`), copied to `<target_root>/DH0/C/amigentd` with a freshly generated per-target 128-bit random key (`S:amigent.key` and `<target_root>/host-amigent.key`).

### Clean `S:UserStartup` (No Pre-Opened Interactive Shell)

Provisioned targets write `DH0:S/amigent.key` and a minimal `DH0:S/UserStartup`
using **pure Amiga LF (`\n`) line endings** so that boot starts **only**
`C:amigentd` on the target's dedicated loopback port. The first provisioned
target (`amigaos31-a4000-indep-1`) had CRLF line endings in `S:UserStartup`,
and its session failed to start. LF-only output was enforced afterwards, and
later targets started. The causal link between the line endings and the
launch failure is an inference that has not been verified.

```text
FailAt 21
Run >NIL: C:amigentd PORT 16802 KEY S:amigent.key QUIET
```

Unlike the earlier `disposable-r92-a4000` bootstrap, no interactive `ATEST`
Shell window is pre-opened during boot. Pre-opening a boot Shell and closing it
during `execute` via `EndShell` releases ~34 KiB above the Stage-3 baseline and
trips the 64-byte reclamation clamp. With a clean Workbench boot, the confined
Shell route opens `NewShell` (Kickstart 40.68 ROM resident) on demand via
`Workbench / Execute command...`, runs the staged script from `RAM:`, closes
that same Shell via `EndShell`, and removes `RAM:` staging cleanly.

---

## 3. Host Admission Authority (One-Time Configuration)

Disposable admission has exactly one authority per host user: an anchor file
(`host-admission-authority.json`) in the operating system's per-user local
application data location. On Windows this is the `LocalAppData` known folder
under `ATestFramework\`. On POSIX it is `~/.local/state/atestframework/`. The
anchor pins:

- the authoritative registry root;
- the explicitly declared protected targets.

Neither environment variables nor consumer configuration can relocate it.
Until it exists, every disposable admission is refused.

Every interpreter uses the same real anchor location. The supported platform
boundary is:

- **Installing the anchor** (and `--verify-only`) on Windows requires a
  conventional, unpackaged Python interpreter. The Microsoft Store Python is
  refused however it is launched, including from a virtual environment
  created from it. Windows may redirect its writes under the per-user folder
  into a package-private copy (`%LOCALAPPDATA%\Packages\<package>\LocalCache`)
  that other interpreters cannot see.
- **Admission** works from conventional and packaged interpreters alike. Each
  read of the anchor must resolve to the real per-user file.
- **A package-private copy** of the `ATestFramework` authority folder, in any
  app package, refuses admission, verification and installation until it is
  removed. So do anchors relocated by links or junctions.
- **WSL** resolves a different per-user location on the same host, so
  disposable admission and installation are refused there.
- **The authority is per Windows user account.**

Installing the anchor is routine authorised configuration carried out by the
local agent (Cursor) within an authorised objective
([`ADR-0012`](../adr/0012-objective-level-operator-authorisation.md)). It is
not a manual operator task. The configuration is prepared in a local file
(kept under `.atestframework/`, never committed) and verified before
installation:

```bash
python tools/establish_host_admission_authority.py \
  --config <prepared-host-admission-authority.json> --verify-only
```

The prepared file has schema
`atestframework.prepared_host_admission_authority.v1` and contains:

- `registry_root`: the existing authoritative registry root;
- `protected_targets`: one declaration per held target, with its
  `machine_id`, `endpoint_port` and `authoritative_disposition_dir`, every
  emulator configuration in `config_paths`, and every writable path those
  configurations mount in `writable_paths`;
- `completeness_scan_roots`: every directory on the host that holds emulator
  configurations or disposition state. At least one is required, and together
  they must cover the directory containing the registry root and every
  declared or registered configuration and disposition directory.

`--verify-only` runs every establishment check and reports the anchor that
would be written. It writes nothing: not the anchor, not the registry root.
It reports the real anchor location, the interpreter and its package
identity, and what installation would do (`anchor_would_be_written`, or
`existing_anchor_retained` when an anchor is already installed). It applies
the same location boundary as installation, and refuses any of the following:

- a packaged interpreter, WSL, a package-private copy of the authority
  folder, an authority folder that is a link or junction (even before any
  anchor exists), or an anchor read that resolves elsewhere;

- a registry root that does not exist, or is an alias;
- a missing disposition record;
- an unparseable configuration or a configuration include;
- an aliased or hard-linked configuration;
- declared writable storage that differs from the storage the configurations
  actually mount;
- declarations that repeat an identity or port;
- a registry root, or a registered target, that overlaps protected storage,
  configurations, disposition or ports;
- omitted or empty scan roots, or scan roots that do not cover the paths
  above;
- any configuration under a scan root that mounts protected storage without
  being declared for that target, or whose mounted storage cannot be
  determined;
- any held (not `CLEAN`) disposition record under a scan root that belongs to
  neither a declared protected target nor a registered target. A copy of a
  declared store is accepted wherever it sits, but only if its record is
  strictly older than the declared record and no record cites recovery
  evidence inside one of the target's other stores. Directory proximity
  confers no authority, so exchanging a store with its copy is refused;
- any directory, configuration or disposition record under a scan root that
  cannot be read, and any link that resolves outside the scan roots.

Omitting or emptying `protected_targets` therefore cannot install an anchor
while a held target's state exists under the scan roots.

The tool always scans this repository's `.atestframework/host-state`. While
the reserved legacy target is held in
`.atestframework/host-state/disposable-lifecycle-acceptance/disposition`, the
tool requires the legacy declaration to name exactly that store. Choosing
another registry root or narrower scan roots cannot leave it out. Install the
anchor only through this tool; the library functions do not apply these
framework host-state rules.

Running the same command without `--verify-only` installs the anchor after
repeating every check. The anchor is written once and exclusively.
Re-anchoring to another root, and adding declarations later, are both refused.

A consumer-supplied registry location is refused unless it is canonically the
anchored root. This covers target configuration `registry_dir`,
`--registry-dir` and `ATEST_TARGET_REGISTRY_DIR`.

## 4. Provisioning and Registration Command

From a framework checkout, with the host admission authority established:

```bash
python tools/provision_amigaos31_disposable_target.py \
  --machine-id <new-machine-id> \
  --target-root .atestframework/host-state/independent-disposable/<new-machine-id> \
  --winuae-exe "D:\Program Files\WinUAE\winuae64.exe" \
  --rom-file "D:\Development\per\amiga\amiga-os-310-a4000.rom" \
  --base-os-dir "D:\Development\per\amiga\A4000Test\DH0" \
  --amigentd-bin "D:\Development\per\amigent\src\amigent\amiga\bin\amigentd" \
  --port <unused-loopback-port> \
  --objective-id INDEPENDENT_DISPOSABLE_TARGET_ADMISSION \
  --authorised-under ADR-0012
```

Provisioning is **write-once**: `--target-root` must not already exist. The
target is registered in the authoritative registry. Registration durably
initialises the target's authoritative disposition as a `CLEAN` record bound
to the registration, and it refuses a disposition directory that already
holds state. Provisioning then executes `verify_prelaunch_target_admission`
before reporting `provisioned_and_verified`.

Registrations created before durable initialisation existed are refused and
are not migrated. This covers `amigaos31-a4000-indep-1` to `indep-5`.

---

## 5. Storage Isolation, Disposition Binding, and Threat Model

During registration, pre-launch admission, and live session verification,
`DisposableTargetRegistry` and `WinUAEVerifier` enforce:

- **Complete writable storage accounting:** `filesystem2`, `filesystem`,
  `uaehf*` (`dir` and `hdf`), `hardfile2`, `hardfile`, non-write-protected
  `floppy0..3`, `statefile*`, `flash_file`, `rtc_file`, `tape0`, and `sd0` are
  extracted from the `.uae` file and must match `registration.writable_storage`
  one-for-one. Host automount flags (`automount_*=true`), `use_debugger=true`,
  `use_gui!=no`, `bsdsocket_emu!=true`, and relative host paths are refused.
- **Filesystem alias & overlap rejection:** Every writable mount is resolved
  through `os.path.realpath`, `os.path.normcase`, `(st_dev, st_ino)` file
  object identity, parent/child containment, POSIX symbolic links, Windows NTFS
  reparse points/junctions (`FILE_ATTRIBUTE_REPARSE_POINT`), and recursive
  directory link scans (rejecting any nested link or junction escaping its
  mount root). Overlapping any other registered target or protected sentinel is
  refused.
- **Fail-closed protected storage:** The following are refused:
  - configuration include keys (`config_hardware_path`, `config_host_path`,
    `config_all_path`);
  - aliased or hard-linked configurations and keys;
  - hard-linked files nested inside writable storage;
  - writable storage that contains or overlaps the registry root, the anchor,
    or any target's configuration, key or disposition records, including its
    own.

  Every other registered or protected target's storage boundary must remain
  verifiable; otherwise admission is refused.
- **Authoritative disposition binding:** Each registered machine owns a fixed
  `authoritative_disposition_dir`, initialised at registration. Passing a
  different `--state-dir`, consumer workspace or `target_id` workload alias
  cannot bypass a `TAINTED`, `UNKNOWN` or unconfirmed hold. A missing, corrupt,
  unbound or relocated record refuses admission. It is never treated as
  `CLEAN`, and it is never recreated.
- **ManagedSession and loopback bypass closure:** `LifecycleRunner` binds every
  real-target loopback adapter run to the registered target before contact.
  This covers `disposable_lifecycle`, `confined_echo_shell`,
  `PhysicalDosRegressionAdapter` and `PhysicalNativeCoverageAdapter`. The
  binding requires:
  - the authoritative disposition store and the registered `machine_id`;
  - an admissible disposition;
  - the registered objective grant: adapter, capabilities, prepare, execute
    and cleanup operations, and commands.

  Each contact then requires that genuine binding plus live `ManagedSession`
  process and endpoint ownership. `tools/disposable_winuae_session.py` and the
  session CLI use the same authority.
- **Threat model:** Protects against accidental bypass, configuration drift,
  filesystem aliasing, and unverified admission. Host-side registration and
  trusted Python extensions are not claimed to be a security sandbox against
  arbitrary trusted host code.
