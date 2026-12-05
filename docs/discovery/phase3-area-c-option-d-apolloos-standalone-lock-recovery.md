# ApolloOS R10 — bounded directory-lock recovery (executed; superseded by reboot)

> **Executed** EndShell-path recovery → **STOP** (no identifiable Shell owner).
> Later restore objective authorised controlled reboot and reached **CLEAN**.
> This document retains the lock-recovery contract and the honest UNCLEAN
> cleanup state of that phase; it does **not** rewrite original cleanup as
> success. See [`phase3-area-c-option-d-apolloos-standalone-physical-acceptance.md`](phase3-area-c-option-d-apolloos-standalone-physical-acceptance.md).
>
> Builds on accepted lifecycle assessment
> ([`phase3-area-c-option-d-apolloos-standalone-lock-lifecycle-assessment.md`](phase3-area-c-option-d-apolloos-standalone-lock-lifecycle-assessment.md)).
>
> No harness re-run. No classic `amiga_exec`. No forced lock break. No general
> infrastructure development.

## 0. Context

| Item | Value |
| --- | --- |
| Harness milestone | Accepted **ALL PASS** (unchanged; not re-run); later **closed** after CLEAN reboot recovery |
| Cleanup (this phase) | **UNCLEAN** — empty `RAM:atest-apollo-load` exclusive in-use |
| Assessment | Likely live CurrentDir holder; lifecycle verification deficient |
| Suspect | Session Shell(s), esp. content-unverified `060ccd30` (ids may change) |
| Prior halt / STOP / misdirect evidence | **Retained** |

## 1. Objective

Identify any **session-owned** Shell whose current directory is the staging
drawer `RAM:atest-apollo-load` (or clearly that drawer under another RAM: form),
move it to `RAM:`, terminate it with **`EndShell`**, **verify** termination,
then delete the owned staging directory and verify absence (**CLEAN** for this
drawer). If the lock owner cannot be identified safely → **STOP**, retain
evidence, report the blocker (no reboot, no force).

## 2. Session-owned Shell definition

A Shell window is **in scope** only if all hold:

1. Front Workbench screen; window title contains `Shell` (or content shows a
   Shell/CLI process banner / AmigaDOS prompt), and
2. It is plausibly from this physical standalone session (ApolloOS Shell /
   NewShell lineage; empty-title dock chrome alone is **out**), and
3. Content/`cd`/`dir` observation shows CurrentDir is the staging drawer
   **or** prompt path clearly names `atest-apollo-load` / equivalent.

Workbench, dock, image viewers, and non-Shell windows are **out of scope**.
Do not EndShell or close them.

## 3. Authorised sequence (conditional; no mid-run approvals)

| Step | Action | Pass / fail |
| --- | --- | --- |
| L0 | `safety.resume` once; channel `amiga_list` `RAM:` | Note whether `atest-apollo-load` present; if already absent → record CLEAN for drawer and stop |
| L1 | `ui_tree` + `screen_text`; optional one screenshot per Shell window box | Catalogue Shell ids/titles/active |
| L2 | For each in-scope Shell: activate (title-bar click on **that** window’s geometry; depth-cycle if overlapping) → `screen_text` / prompt | Identify cwd |
| L3 | If cwd unclear: type exact `cd` with **no arguments** (AmigaDOS prints current directory) → verify typed → one Return → read printed path from `screen_text` | Positive ID only if path is the staging drawer (`atest-apollo-load` / equivalent) |
| L4 | If positively identified: type `cd RAM:` → verify → one Return → confirm prompt/path left staging | Else skip EndShell for that window |
| L5 | Type exact `EndShell` → verify on screen → one Return | **Do not** use close-gadget as primary |
| L6 | **Verify termination:** `ui_tree` shows that window id **absent**; optional `screen_text` no longer lists it | If still present → STOP for that Shell (no force close as first response); report blocker |
| L7 | Repeat L2–L6 for other in-scope Shells that still hold staging cwd | Max: all in-scope Shells once each; no delete-retry loops |
| L8 | Channel delete `RAM:atest-apollo-load` (contents first if any, then drawer) | Owned name only |
| L9 | `amiga_list` `RAM:` — `atest-apollo-load` and `atest-apollo-standalone` **absent** | Else STOP unclean with evidence |

If at L3–L4 no Shell positively holds the staging cwd, and delete at L8 still
fails with in-use → **STOP**: lock owner not safely identified; retain
evidence; report blocker. Do **not** reboot, kill other tasks, or force UnLock.

## 4. Future tests (mandatory lifecycle before cleanup)

For future Shell-route / staging tests, treat as **mandatory** before host
cleanup deletes:

1. Verified process / command termination (not only ALL PASS text),
2. Output redirection closure (or equivalent evidence),
3. Resource / CurrentDir release for staging paths,
4. Verified Shell termination when the session opened Shells (`EndShell` +
   window absence) — never close-gadget-only.

Record this policy in the session close-out when this recovery completes or
stops.

## 5. Explicit refusals

Harness re-run; tip re-put for invoke; classic EXEC; `amiga_run`/jobs;
terminating non-Shell or unrelated tasks; forced lock release; reboot as first
response; automatic retries of EndShell/delete on the same window without new
observation; unrestricted MCP; persistent SYS writes; clearing prior halt
evidence.

## 6. Operator approval block

```text
APPROVED: ApolloOS R10 bounded staging-directory lock recovery

contract_sha256: <issued zero-masked digest>
objective: identify Shell holding RAM:atest-apollo-load; cd RAM:; EndShell verified; delete staging; verify absent
harness_rerun: forbidden
force_unlock: forbidden
reboot_first: forbidden
unrelated_terminate: forbidden
classic_amiga_exec: forbidden
prior_evidence: retained
framework_target: apollo-v4-sa-phys-1
human_role: authorisation only
resource_safe_ready: false
general_exec: blocked
daemon_frozen: true
operator: <name>
date: <YYYY-MM-DD>
```

After APPROVED, execute §3 once autonomously. Declare CLEAN only after L9.
On unidentified owner → STOP and report.
