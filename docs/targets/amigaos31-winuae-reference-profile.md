# AmigaOS 3.1 / WinUAE reference profile

> **Status:** File and configuration inspection only. This objective did not boot
> the profile, and it did not admit it for genuine execution.  
> **Objective:** `AMIGAOS_REFERENCE_CONSUMER_WORKFLOW` under
> [ADR-0012](../adr/0012-objective-level-operator-authorisation.md)  
> **Consumer:** [`examples/amigaos31-reference-consumer/`](../../examples/amigaos31-reference-consumer/README.md)

The profile is the existing disposable WinUAE configuration
`A4000Test-shell-route-disposable.uae` and the system volume it mounts as
`DH0:System`. That volume is the disk of `disposable-amigaos-a4000`. The target
remains `TAINTED`. This document records what the files contain. It does not
authorise a boot, a new state directory for that identity, or a change to the
disposition record.

## Observed: operating system files

| Item | Observation |
| --- | --- |
| Startup script | `S:Startup-Sequence` begins `$VER: Startup-Sequence_HardDrive 40.5 (30.12.99)` and states that it is the Amiga Forever Classic Support edition startup for hard drive systems. |
| Kickstart configured | `kickstart_rom_file` names `amiga-os-310-a4000.rom`. `kickstart_rom_file_id=D6BAE334,KS ROM v3.1 (A4000)`. The ROM file is 524,288 bytes. The ROM was not executed, so the running `exec.library` version was not observed. |
| `C:Avail` | 736 bytes. Embedded `$VER: avail 40.1 (9.2.93)`. Not executed. Avail's role, reporting available memory, is the documented AmigaDOS purpose of that command; no Avail report was captured. |
| `C:Version` | 4,448 bytes. Embedded `$VER: Version 40.3 (1.4.99)`. Not executed. |
| `C:List` | 5,108 bytes. Embedded `$VER: list 37.5 (8.11.91)`. Not executed. |
| `C:` population | 56 files by a host directory listing. Five names are not Commodore AmigaDOS commands: `amigentd`, `bounded_daemon_capture_smoke`, `bounded_output_systemtags_harness`, `ram_probe`, `uae-configuration`. Their behaviour was not observed. |

## Observed: emulator configuration

| Key | Value in the configuration file |
| --- | --- |
| `config_version` | `5.3.1` |
| `use_gui` | `no` |
| `bsdsocket_emu` | `true` |
| `chipset` | `aga` |
| `chipset_compatible` | `A4000` |
| `cpu_model` | `68040` |
| `fpu_model` | `68040` |
| `chipmem_size` | `4` |
| `a3000mem_size` | `8` |
| `filesystem2` / `uaehf0` | directory hardfile, read-write, `DH0:System` |
| `filesystem2` / `uaehf1` | directory hardfile, read-write, `DH1:Work` |

`use_gui=no` and `bsdsocket_emu=true` are the two lines the framework's
disposable session check requires. Their presence was read from the file. The
session was not started.

The configuration stamp `5.3.1` is a WinUAE 5 configuration version. A bounded
search of Program Files, the Development tree, Documents, Desktop and
`D:\Emulators` did not find a WinUAE 5 `winuae.exe`. AmiKit XE includes WinUAE
4.9.1 (`FileVersion` 4.9.1.0). That binary is a separate install. It is not
identified as the emulator for this configuration, and it was not started.

Memory sizes are the raw configuration values. This audit does not convert
them into bytes.

## Phase 5 architectural blocker

The published disposable lifecycle path hardcodes one machine id and one
endpoint. `require_disposable_endpoint` admits only
`disposable-amigaos-a4000`, and only loopback port `16801`. The managed
session endpoint is the same port. This increment demonstrates both refusals
before contact and does not change them. Until that restriction is replaced
by a real isolation and provenance check, under a later objective, genuine
AmigaOS application testing on an independent reference environment is blocked.
The held id stays `TAINTED`.

## Target identity and isolation

| Item | Value |
| --- | --- |
| Framework machine id admitted for disposable lifecycle | `disposable-amigaos-a4000` only |
| Admitted endpoint | loopback port `16801` only |
| Disposition of that id | `TAINTED` (`recovery_verified: false`, `operator_confirmed: false`) |
| Independent id used by this consumer | `amigaos31-winuae-reference` |

A different identifier does not make a second environment. This configuration
uses the held target's disk and the only endpoint the disposable adapter
admits. No separate system volume, emulator process, endpoint or disposition
record was established. Genuine execution was therefore not attempted. The
published adapter refuses `amigaos31-winuae-reference` while it is still
building the adapter, before a channel is opened. See the acceptance record.

## AmiGent capabilities

Observed on this volume: a file named `amigentd` is in `C:`. Nothing on this
profile was run, so protocol version, loaded commands and read-only behaviour
were not observed.

The published `0.1.0rc2` disposable lifecycle adapter declares
`lifecycle.application`, `obs.amiga_dos_command`, `sim.baseline`, `sim.cleanup`
and `sim.filesystem`. The only AmigaDOS command that observation admits is
`C:Echo ATEST_ORACLE_OK`. `C:Avail` is not an admitted command. `amiga_exec`
remains refused. Those are properties of the published package, verified by
the admission refusal and by the package source at the `v0.1.0rc2` tag. They
are not measurements of a running Amiga.

## Comparison with the preserved ApolloOS profile

The ApolloOS column cites an earlier authorised physical session, not a new
measurement. This objective did not contact physical ApolloOS.

| Item | This profile | ApolloOS profile |
| --- | --- | --- |
| How it was observed | Configuration file and host-side file reads. Not booted. | Live session recorded in [`amigent-capability-integration.md`](../discovery/amigent-capability-integration.md): ApolloOS, Kickstart 51.51, 68080, AmiGent protocol 5. Daemon revision and live assignments were unavailable in that session. |
| CPU | Configuration `cpu_model=68040`. Not confirmed by a running `exec`. | 68080, from that session. |
| Kickstart identity | Configuration string `KS ROM v3.1 (A4000)`, ROM id `D6BAE334`. | Kickstart 51.51, from that session. |
| Chipset | Configuration `chipset=aga`, `chipset_compatible=A4000`. | Not re-measured here. SAGA is an AmiGent Apollo path described in the capability inventory; that inventory does not claim SAGA pixel handling was observed in Stage 1 or 2. |
| Catalogue | None on this profile. | 138-case native catalogue baseline, retained, expansion suspended. |
| Known product defects | Not exercised. | `newshell_endshell_unreclaimed_53208` and `gfx_scroll_raster_destroys_ink` remain recorded. `AE-RECLAIM-289d6efd` remains recorded against ApolloExplorer and is not an AmigaOS 3.1 finding. |

## Assumptions not made

- That the running system reports Workbench or `exec.library` 40 because the Kickstart file is a 3.1 ROM.
- That `C:Avail` prints a particular memory table. It was not run.
- That AmiKit's WinUAE 4.9.1 can load this 5.3.1 configuration.
- That `amigentd` on this volume speaks the same protocol as the ApolloOS daemon.
- That a new target id in a new state directory would be an isolated machine. The published adapter refuses any disposable id other than the held one, and a fresh state directory for the held id would hide the hold. Neither was done.
