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
using **pure Amiga LF (`\n`) line endings** (never Windows CRLF `\r\n`, which
causes AmigaDOS `ReadArgs` to reject `QUIET\r`) so that boot starts **only**
`C:amigentd` on the target's dedicated loopback port:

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

## 3. Provisioning and Registration Command

From a framework checkout:

```bash
python tools/provision_amigaos31_disposable_target.py \
  --machine-id amigaos31-a4000-indep-1 \
  --target-root .atestframework/host-state/independent-disposable/amigaos31-a4000-indep-1 \
  --registry-dir .atestframework/host-state/target-registry \
  --winuae-exe "D:\Program Files\WinUAE\winuae64.exe" \
  --rom-file "D:\Development\per\amiga\amiga-os-310-a4000.rom" \
  --base-os-dir "D:\Development\per\amiga\A4000Test\DH0" \
  --amigentd-bin "D:\Development\per\amigent\src\amigent\amiga\bin\amigentd" \
  --port 16802 \
  --objective-id INDEPENDENT_DISPOSABLE_TARGET_ADMISSION \
  --authorised-under ADR-0012
```

Provisioning is **write-once** (`--target-root` must not already exist) and
immediately executes `verify_prelaunch_target_admission` before reporting
`provisioned_and_verified`.

---

## 4. Storage Isolation, Disposition Binding, and Threat Model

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
- **Authoritative disposition binding:** Each registered machine owns a fixed
  `authoritative_disposition_dir`. Passing a different `--state-dir`, consumer
  workspace, or `target_id` workload alias cannot bypass a `TAINTED`, `UNKNOWN`,
  or unconfirmed hold.
- **ManagedSession & loopback bypass closure:** All loopback real-target entry
  points (`disposable_lifecycle`, `confined_echo_shell`,
  `PhysicalDosRegressionAdapter`, `PhysicalNativeCoverageAdapter`, and
  `tools/disposable_winuae_session.py`) verify registration, authoritative
  disposition, and live `ManagedSession` process/endpoint ownership before TCP
  contact.
- **Threat model:** Protects against accidental bypass, configuration drift,
  filesystem aliasing, and unverified admission. Host-side registration and
  trusted Python extensions are not claimed to be a security sandbox against
  arbitrary trusted host code.
