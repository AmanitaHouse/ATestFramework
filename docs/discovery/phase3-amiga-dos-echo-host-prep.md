# Phase 3 — host-only prep for first formal AmigaDOS Echo behavioural test

> **Status:** Formal op + Simulated/FakeAmiga cases + confined Shell-route
> admission **implemented**. Physical EXEC / general EXEC remain **blocked**.
> Physical contact uses the confined Echo Shell-route only (absolute
> `C:Echo ATEST_ORACLE_OK`), under ADR-0012 objective authorisation.

## 1. Reuse

| Asset | Role |
| --- | --- |
| [`phase3-amiga-dos-echo-oracle.md`](phase3-amiga-dos-echo-oracle.md) | Locked oracle (`rc=0`, normalised stdout `ATEST_ORACLE_OK`) |
| Absolute invoke | `C:Echo ATEST_ORACLE_OK` — absolute form of the locked command (not a different oracle) |
| Preferred Shell-open | `Workbench/Execute command...` → `NewShell` |
| Standalone milestone | Accepted ALL PASS and closed after CLEAN reboot recovery |

## 2. Done

| Artefact | Purpose |
| --- | --- |
| `observe_amiga_dos_command` | Formal LifecycleRunner op; command locked to absolute Echo oracle |
| `return_code_equals` + `output_equals` | Locked assertions (exact normalised stdout + rc=0) |
| `examples/tests/amiga_dos_echo_oracle_formal.json` | Formal specification |
| SimulatedAdapter + FakeAmiga host cases | PASS; transcript FAIL; bad rc FAIL |
| `echo_shell_route_admission` / runner | Confined Shell-route; refuses `amiga_exec` |
| Lock controls | Shell cwd `RAM:`; absolute `C:Execute` / `C:Echo`; EndShell before staging delete |

## 3. Remaining

1. Maintainer bind of standalone evidence into confined `resource_safe_ready` (general EXEC still out of scope).
2. Further FakeAmiga MCP isolation matrix if desired (host Simulated cases already cover PASS/FAIL).

## 4. Explicit non-goals

No standalone harness re-run, no general EXEC readiness prerequisite for this
confined route, no silent oracle command substitution.
