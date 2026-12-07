# Host Admission Authority Portability

> **Status:** Closed (2026-12-07). Delivered under `HOST_ADMISSION_AUTHORITY_PORTABILITY` ([`ADR-0012`](../adr/0012-objective-level-operator-authorisation.md)) on branch `feature/host-admission-authority-portability` (based on `main` `04072a4`), independently reviewed, and squash-merged into `main` as `0dfa9fc` (PR #44, head `ea17f7e`, all required checks successful).
> **Decision record:** [`ADR-0014`](../adr/0014-independent-disposable-target-registration-and-admission.md), requirement 14.
> **Evidence:** [`fixtures/host-admission-authority-portability/`](fixtures/host-admission-authority-portability/). User-profile and repository paths are replaced by `%USERPROFILE%`, `<repo>` and `<apolloexplorer>`.

No target was provisioned, no emulator was executed, no physical target was contacted, and no hold was cleared or recovered. The installed host anchor was only read; it was not relocated, recreated, replaced or re-anchored.

---

## 1. Finding

When the host admission authority was installed under `INDEPENDENT_DISPOSABLE_TARGET_ADMISSION`, the host's Microsoft Store Python wrote the anchor into its package-private storage. It did not write it to the real per-user folder. The anchor was moved by hand to the real location ([`independent-disposable-target-admission-acceptance.md`](independent-disposable-target-admission-acceptance.md), section 7). The framework itself neither detected nor prevented this. Different interpreters on the same host could therefore see different authorities, which breaks the single-authority invariant of ADR-0014 requirement 9.

## 2. Platform Behaviour (Genuine, Windows 11 Build 22631)

A probe ran under every Windows interpreter available on the host. It used only a scratch folder in the real per-user folder (`ATestFramework-portability-probe`, removed afterwards), and an unpackaged process observed where each file physically landed ([`platform-probe.json`](fixtures/host-admission-authority-portability/platform-probe.json)).

| Interpreter | Version | Package identity |
| --- | --- | --- |
| Conventional CPython (bundled runtime) | 3.12.14 | none |
| Conventional CPython (.NET Emscripten pack) | 3.13.3 | none |
| Microsoft Store Python through its `python.exe` alias | 3.13.14 | `PythonSoftwareFoundation.Python.3.13_qbz5n2kfra8p0` |
| Microsoft Store Python by its full install path | 3.13.14 | the same package |
| Virtual environment created from the Store Python | 3.13.14 | the same package |

A further conventional CPython 3.11.4 (another .NET Emscripten pack) took part in the host verification in section 5.

Observed behaviour:

- **Resolution is the same for all.** Every interpreter resolves the `LocalAppData` known folder, and the `LOCALAPPDATA` variable, to the same real path.
- **Package identity follows the binary, not the launch route.** Starting the Store Python by its full install path, or through a virtual environment, does not escape the package.
- **Packaged writes are virtualised selectively.** A folder created by a packaged interpreter is created in `%LOCALAPPDATA%\Packages\<package>\LocalCache\Local\…`, and so is every file then written inside it. That is how the original anchor was redirected. Modifying an existing real file, or creating a file in an existing real folder, reached the real location in this probe.
- **Packaged readers prefer the private copy.** When a real file and a package-private copy both exist, packaged interpreters read the private copy, and the folder listing shows a single entry. Conventional interpreters see only the real file.
- **The open handle reveals redirection.** For a redirected file, `GetFinalPathNameByHandleW` on the open handle, and therefore `Path.resolve()`, names the package-private location.
- **WSL resolves a separate location.** WSL interpreters on the same host (Debian system Python 3.13.5 and the repository's `.venv`) resolve `~/.local/state/atestframework/` in the Linux home, a separate and absent anchor location. Nothing previously prevented a WSL process from establishing a second authority there.

## 3. Correction

[`ADR-0014`](../adr/0014-independent-disposable-target-registration-and-admission.md), requirement 14, is implemented in `src/atestframework/admit/host_authority.py` and `tools/establish_host_admission_authority.py`:

- **One location boundary.** `verify_authority_location` is shared by normal admission (`load_host_authority`, hence every `DisposableTargetRegistry`), `--verify-only` and establishment.
- **Conflicting copies refuse.** A package-private copy of the authority folder in any app package refuses every path until it is removed, whether or not the real anchor exists. A package-private area that cannot be inspected also refuses.
- **Reads and writes are checked through their open handle.** Every anchor read must resolve to the real per-user location. The establishment write is checked the same way, and a redirected write is removed and refused. Links and junctions that relocate the anchor or its folder are refused.
- **Packaged interpreters read but never establish.** They can admit through the anchor, but establishment and verify-only refuse them.
- **WSL is refused** on every path.
- **Verify-only mirrors installation.** It reports the real anchor location, the interpreter and its package identity, and the installation outcome: `anchor_would_be_written`, or `existing_anchor_retained`, which is what establishment does with an existing anchor.

### 3.1 Establishment-Path Corrections (Merge Review of `69cf0ee`)

The review raised two cases. Both were reproduced at `69cf0ee` in isolated scratch environments and corrected narrowly.

- **Linked authority folder with no anchor.**
  - *Reproduced:* verify-only reported `anchor_would_be_written` (exit 0). Establishment wrote the anchor through the link, detected the redirection afterwards and removed the file.
  - *Corrected:* the shared location boundary now requires an existing authority folder to be a real directory in place. Verify-only refuses without writing, and establishment refuses before creating anything. The folder is checked again immediately before the exclusive create.
- **Final-path query fails after exclusive creation.**
  - *Reproduced:* the query ran after the payload had been written and flushed to disk. Its failure propagated without cleanup, leaving a complete 211-byte anchor that a later `DisposableTargetRegistry()` accepted, although its location had never been verified.
  - *Corrected:*
    - the location is verified through the handle while the file is still empty, and the content is written only afterwards;
    - any failure after the exclusive create removes the file this attempt created, and only while the path still refers to that same file (identity compared against the handle);
    - a pre-existing anchor is never touched: the exclusive create refuses it, and the attempt stops there;
    - a file that cannot be removed is empty, and is refused as corrupt on every path until it is removed.

## 4. Supported Platform Boundary

| Environment | Admission | Verify-only and installation |
| --- | --- | --- |
| Windows, conventional (unpackaged) CPython | supported | supported |
| Windows, packaged interpreter (Microsoft Store Python, any launch route or venv) | supported; reads verified | refused |
| Windows, any interpreter while a package-private authority copy exists | refused | refused |
| WSL | refused | refused |
| Linux (not WSL) | supported | supported |

## 5. Verification

### 5.1 Simulated Regression Coverage

There are eight new cases in `tests/unit/test_independent_disposable_admission.py`, making 48 in the module. Two cover the establishment-path corrections in section 3.1:

- `test_linked_authority_folder_refused_before_any_establishment_write`: a real NTFS junction on Windows, or a symbolic link on Linux, points the authority folder elsewhere before any anchor exists.
  - Verify-only, the tool and the library establishment all refuse.
  - No file is ever created (the final-path query is never reached), and the link target stays empty.
- `test_incomplete_establishment_never_leaves_an_authoritative_anchor`:
  - after a simulated final-path query failure, raised either as `TargetAdmissionError` or `OSError`, no anchor remains and admission reports it absent;
  - when removal also fails, the leftover is empty and refused as corrupt by admission, verify-only and establishment;
  - a completed establishment still succeeds afterwards;
  - a failed attempt that reaches the exclusive create while an anchor already exists leaves that anchor's bytes unchanged.

Four substitute package identity, the package-private area and WSL detection inside the test process:

- `test_packaged_interpreter_reads_but_never_establishes_authority`: a packaged interpreter is refused on every establishment path and writes nothing, yet admits through an anchor that a conventional interpreter established. Verify-only reports `anchor_would_be_written`, then `existing_anchor_retained`, and the anchor bytes are unchanged.
- `test_package_private_authority_copy_conflicts_on_every_path`: this covers the discovered state, where an anchor exists only in a package-private copy. Neither packaged nor conventional interpreters admit, verify or establish. A conflicting copy beside an established anchor refuses until it is removed, and the anchor is untouched. An uninspectable package area refuses.
- `test_redirected_anchor_write_and_read_refused`: a redirected establishment write is removed and refused, and a redirected read is refused.
- `test_wsl_interpreters_cannot_establish_or_admit`.

Two further cases use genuine operating-system behaviour on the CI and local platforms:

- `test_linked_anchor_location_refused_by_the_operating_system_path` uses a real NTFS junction on Windows and a symbolic link on Linux.
- `test_authority_location_is_independent_of_interpreter_environment` checks that:
  - the real location ignores redirected `LOCALAPPDATA`, `APPDATA`, `USERPROFILE`, `HOME` and `XDG_STATE_HOME`;
  - the real package-identity query matches the running interpreter (packaged for the local Store Python, unpackaged on CI);
  - the real final-path query matches the expected path.

### 5.2 Genuine Host Verification

[`host-verification.json`](fixtures/host-admission-authority-portability/host-verification.json) was captured with the corrected implementation.

The scratch phases used a scratch authority folder, `ATestFramework-portability-scratch`, in the real per-user folder:

1. A conventional interpreter established a scratch authority through the library. It was written to the real location, with no package-private copy.
2. All six interpreter routes loaded it. Each read the same bytes, at the real final path.
3. The Store Python's establishment attempt was refused before anything was written.
4. The scratch anchor was removed. The Store Python then performed the pre-correction write sequence, which genuinely landed only in its package-private `LocalCache`. This reproduces the discovered state.
5. Conventional 3.13.3, the Store venv and the Store Python by full path all refused location, admission and establishment because of the package-private copy. With the copy scan bypassed:
   - the conventional interpreter reported the anchor absent and could not see the copy, so without the scan it would have allowed a second authority to be established;
   - the packaged interpreters were refused by the final-path check, because the read resolved into `LocalCache`.
6. All scratch locations were removed.

Under all six interpreter routes, the installed anchor was checked read-only:

- **Location and loading:** no package-private copy; SHA-256 `d4fa3f88…3577` read at the real final path; the anchor loads, and the registry opens at the anchored root.
- **Historical targets:**
  - `disposable-amigaos-a4000` is refused because its authoritative disposition is `TAINTED` (application lifecycle evidence failed);
  - `amigaos31-a4000-indep-1` to `indep-5` are refused because they were registered without durable disposition initialisation.
- **Boundaries:** an alternative registry root and the `ATEST_TARGET_REGISTRY_DIR` override are refused. Re-anchoring is refused: by the existing anchor for conventional interpreters, and by the packaged-interpreter boundary for packaged ones.
- **Verify-only with the prepared configuration:** `existing_anchor_retained` at the real location from the conventional interpreters, and refused from the packaged ones.

### 5.3 Test Suites

- Linux (WSL Debian, fresh clone at `5eb0d86`): 886 tests, 0 failures, 5 skipped.
- Windows (local, Store Python): all 48 admission tests pass. The only failures are the six git identity guard tests, which fail locally because `bash` resolves to WSL on this host. They pass in Host CI.
- Host CI on Windows and Ubuntu for Python 3.11 and 3.15 runs on the pull request.

## 6. Preservation

- The installed anchor is byte-for-byte unchanged (SHA-256 `d4fa3f88a2c62d2eff4c67940595014360d172f228aea225e36c4df782373577`), with no package-private copy.
- The digest of 8,992 host-state files is identical to the post-installation digest. It covers the registry, the legacy store and preserved copy, the independent targets, the physical-enablement disposition, `DH0`/`DH1` and the three protected configurations.
- The protected disposition record hashes are unchanged:
  - legacy: `6d56a4fd…928b`;
  - preserved copy: `b82f3f63…6f0f`;
  - `indep-2` to `indep-5`: `14f717e6…a864`, `8a90cb05…5776`, `ea93bda9…e723`, `29f18930…c6cc9`;
  - `indep-1` has no record.
- Release tags `v0.1.0rc1` (`a2c483e` → `43efdd7`) and `v0.1.0rc2` (`6c5259a` → `468cf49`) are unchanged locally and on GitHub. The reclamation tolerance is 64 bytes in source and at run time. No WinUAE process was running.

## 7. Limitations

- **Per user account.** Another Windows account has its own per-user anchor.
- **Verified only on the observed configuration.** This is MSIX virtualisation of `LocalAppData` on Windows 11 build 22631 with the Store Python package. Other relocation mechanisms, such as App-V, folder redirection or roaming profiles, were not exercised. The final-path check is a general safeguard, but it is unverified there.
- **Detection relies on interpreter behaviour.** Package identity comes from `GetCurrentPackageFamilyName`. A process deliberately constructed to evade it, by trusted code running with the operator's credentials, is outside the ADR-0014 threat model.
- **No conventional interpreter is installed for everyday use on this host.** Verification used bundled conventional runtimes. Re-establishing the anchor on this host would need a conventional Python. The current anchor needs no re-establishment.
- **WSL cannot admit disposable targets.** Isolated tests still run under WSL.
- **macOS is outside the supported hosts.** Without `/proc`, the read check falls back to `realpath`.
