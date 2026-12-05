# Real-target portability close-out (post Phase 3b)

> **Status:** Independently verified consumer workflows (2026-12-05)  
> **Prior:** Phase 3b consumer workflow accepted  
> [`phase3-framework-reusability-closeout.md`](phase3-framework-reusability-closeout.md)  
> **Preserved:** 138-case ApolloOS catalogue + NewShell / ScrollRaster defect reports

## Demonstrated

| Requirement | Evidence |
| --- | --- |
| Same defs via standard CLI + separate target-config | `tools/demo_portable_real_targets.py` → `PORTABLE_REAL_TARGETS_PASS` |
| Physical ApolloOS (confined Echo; no unrestricted EXEC) | `confined_echo_shell` + `amiga_dos_echo_oracle_formal.json` → `PHYSICAL_ECHO_PASS` |
| Disposable AmigaOS observation (verified FakeAmiga-shaped path) | `disposable_amigaos_observation` + `portable_observe_ram.json` |
| Adapter registration without core factory edits | `atestframework.adapt.registry.register_adapter` |
| Suite label / accounting / exit_code agree | `SUITE_PASS` / `SUITE_ASSERTION_FAIL` / `SUITE_INFRA_FAIL` / `SUITE_CONTRACT_MISMATCH` |
| Application-oriented suite | `examples/suites/app_oriented/` |
| Extensions are trusted executable code | [`docs/user/installation-and-suites.md`](../user/installation-and-suites.md) |

## Safety preserved

- `confined_echo_shell` admits only the locked absolute `C:Echo ATEST_ORACLE_OK` Shell-route.
- Classic / unrestricted EXEC remains refused.
- Disposable live WinUAE Echo is optional when MCP materials and port are available; observation uses the verified offline AmigaOS-shaped FakeAmiga path when live disposable MCP is down.

## Reproduce

```bash
python tools/demo_portable_real_targets.py
# Physical Echo on Windows uses WSL AmiGent session materials.
```
