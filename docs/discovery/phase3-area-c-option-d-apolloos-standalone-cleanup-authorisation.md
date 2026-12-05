# ApolloOS R10 — narrow post-harness recovery and cleanup (unissued)

> **Unissued.** One operator approval for **TLS recovery + owned staging
> cleanup only**. Harness milestone already **accepted ALL PASS** — do **not**
> re-run the harness, re-stage tip binaries for invoke, or reopen harness
> development.
>
> No classic `amiga_exec`. No persistent `C:`/`S:`/SYS writes. No automatic
> retries of failed deletes. No unrestricted MCP. Human = **authorisation only**.

## 0. Context

| Item | Value |
| --- | --- |
| Accepted harness | `ALL PASS` / `sa-harness-out.txt` (840 B) |
| Acceptance doc | `phase3-area-c-option-d-apolloos-standalone-physical-acceptance.md` |
| Incomplete host cleanup | `RAM:atest-apollo-load` reported in use; TLS fail-closed afterward |
| Owned names | `RAM:atest-apollo-load/` (and contents); confirm `RAM:atest-apollo-standalone/` absent |
| Prior halt/STOP | Remain retained (not rewritten) |

## 1. Authorised objective

Establish safe TLS recovery, identify remaining owned RAM objects, resolve any
Shell current-directory lock on the load drawer, remove owned staging
artefacts, and verify absence before declaring **CLEAN**.

## 2. Sequence (conditional decisions in scope; no mid-run approvals)

| Step | Action | Constraint |
| --- | --- | --- |
| R0 | `amigent.safety.resume(host)` once at session start | Authorised recovery after prior fail-closed |
| R1 | Channel probe: non-recursive `amiga_list` `RAM:` | Stop if unreachable after one resume+probe |
| R2 | If screen usable: `ui_tree` + `screen_text` — note Shell cwd risk | Read-only unless R3 needs it |
| R3 | If load dir in use: ensure Shell is not cwd-locked — preferred: Left Amiga+E → `NewShell`/`NewCLI` only if no idle Shell; then `cd RAM:` or `cd SYS:` **once** via type→verify→one Return **only** if content-confirmed idle Shell; else STOP | No harness invoke; no second cd retry |
| R4 | Delete owned artefacts in order: files under `RAM:atest-apollo-load/`, then the drawer; if `RAM:atest-apollo-standalone/` present, delete owned contents then drawer | Owned names only |
| R5 | `amiga_list` `RAM:` — require both `atest-apollo-load` and `atest-apollo-standalone` **absent** | Else STOP unclean |
| R6 | Record `CLEAN` close-out under objective-execution evidence | Milestone closeable |

## 3. Explicit refusals

Harness re-run, tip re-put for invoke, classic EXEC, `amiga_run`/`job`,
persistent SYS writes, automatic delete retries, unrestricted MCP, clearing or
rewriting prior `UNCERTAIN-HALT` / recovery `STOP` / misdirected-input evidence
as success.

## 4. Operator approval block

```text
APPROVED: ApolloOS R10 post-harness TLS recovery and owned staging cleanup

contract_sha256: <issued zero-masked digest>
objective: TLS recover; remove owned RAM:atest-apollo-* staging; verify CLEAN
harness_rerun: forbidden
classic_amiga_exec: forbidden
persistent_writes: forbidden
automatic_retries: forbidden
prior_halt_evidence: retained
framework_target: apollo-v4-sa-phys-1
human_role: authorisation only
resource_safe_ready: false
general_exec: blocked
daemon_frozen: true
operator: <name>
date: <YYYY-MM-DD>
```

After APPROVED, execute §2 once autonomously. Declare CLEAN only after R5.
