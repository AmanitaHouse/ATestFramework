# AI Agent Instructions — ATestFramework

These harness-independent instructions govern AI-agent participation (Cursor, ChatGPT, and any other assistants) in the **ATestFramework** repository. They supplement [`CONTRIBUTING.md`](CONTRIBUTING.md) and the foundational documentation in [`docs/`](docs/) without duplicating their contents.

---

## 1. Local State Continuity

The mandatory reading and maintenance of `.atestframework/STATE.md` in this section apply to **agents with local filesystem access** to the operator's working tree. Remote agents rely instead on GitHub and relevant operator-supplied context (see Section 1.1).

- **Consult before acting:** Read `.atestframework/STATE.md` at the beginning of every substantive working session.
- **Update after acting:** Update `.atestframework/STATE.md` following substantive work and whenever relevant decisions or context are received from the operator or the ATestFramework ChatGPT project.
- **Inter-agent synchronisation:** When synchronising with remote agents, provide only the relevant extracts or state changes. Do not routinely reproduce the entire file.
- **Never commit local state:** `.atestframework/` is excluded by both `.gitignore` and `.git/info/exclude` and must never be staged or committed.

### 1.1 Local and Remote Agent Access

Agents differ in what they can see (see also [`CONTRIBUTING.md`](CONTRIBUTING.md), Section 5):

- **Local agents** (such as Cursor operating within the operator's working tree) can access the local working tree, including uncommitted changes, unpushed commits, `.atestframework/STATE.md`, and other excluded local files and configuration.
- **Remote agents** (such as the ATestFramework ChatGPT project through its GitHub integration) can access only content pushed to GitHub — branches, commits, and Pull Requests — and information supplied to them directly. They cannot see the local working tree, unpushed work, `.atestframework/STATE.md`, or excluded local files, and are therefore not required to read or maintain `.atestframework/STATE.md`; they rely on GitHub and relevant operator-supplied context, including any state extracts provided.
- When exchanging findings, state the branch or commit relied upon, and do not assume another agent shares the same view of the repository.
- Where a remote integration exposes write operations, the remote agent remains restricted to inspection and review unless the operator explicitly authorises otherwise. The authorisation gates in Section 3 apply equally to local and remote agents.

## 2. Authoritative Sources and Epistemic Discipline

- **Authoritative documents:** Treat version-controlled documentation in `docs/`, accepted ADRs in [`docs/adr/`](docs/adr/README.md), and [`CONTRIBUTING.md`](CONTRIBUTING.md) as authoritative. `.atestframework/STATE.md` supplements rather than supersedes them.
- **Epistemic categories:** Consistently distinguish:
  - **Accepted decisions / agreed requirements**
  - **Proposals** (pending operator ratification)
  - **Assumptions** (provisional, unverified)
  - **Operator-confirmed information** (stated by the operator, not yet independently measured or interrogated)
  - **Independently verified observations** (directly observed or tested)
- **No silent resolution:** Surface uncertainties, tensions, and open questions explicitly rather than resolving them silently.
- **No premature commitments:** Do not assume undocumented ApolloOS or AmiGent capabilities, do not assume Directory Opus is the ApolloOS desktop (Workbench is the target desktop), distinguish *CLI without Workbench running* from *booting without `Startup-Sequence`*, and do not select implementation technologies without explicit design evaluation and operator approval.
- **Language:** Use **Australian English** throughout documentation and repository prose.

## 3. Repository Governance and Authorisation Gates

- Observe the branch-based Pull Request governance defined in [`CONTRIBUTING.md`](CONTRIBUTING.md).
- Respect working branch boundaries: do not commit directly to `main` (outside an explicitly authorised repository bootstrap).
- **Git identity:** Create commits and annotated tags only as **AmanitaHouse**
  `<226066545+AmanitaHouse@users.noreply.github.com>`. Do not use personal
  workstation identities (for example `deryk`). Distinguish GitHub web-flow
  committer metadata (`GitHub <noreply@github.com>`) from incorrect local
  identities. Run `tools/check-git-identity.sh commit` (or the PowerShell
  equivalent) before committing; the pre-push hook verifies ranges being
  pushed; use `tools/tag-annotated.sh` for annotated tags. Do **not** rewrite
  published history or move release tags without explicit operator
  authorisation after a verified isolated correction.
- **Authorisation scope ([`ADR-0012`](docs/adr/0012-objective-level-operator-authorisation.md)):**
  The operator authorises **objectives**, not individual routine steps. Within
  an already authorised objective, **routine** commits, branch pushes, opening
  or updating Pull Requests, and PR metadata edits are **implicit** and do
  **not** require a separate operator approval for each action. Request further
  authorisation only for a **material expansion of scope or risk**.
- **Still reserved for explicit operator authorisation** (even inside an
  authorised objective):
  - **Final merge into `main`** (typically squash-and-merge).
  - Deleting branches.
  - Modifying GitHub repository or branch protection settings.
  - Destructive Git operations (including history rewrite and force-push).
  - Physical target contact and other material risk expansions under ADR-0012.
- **Pull Request updates — no interactive forms:** When PR creation or
  modification falls within an authorised objective, update Pull Requests
  **directly** via `gh` / the GitHub REST API (for example `gh pr edit`,
  `gh api`). Do **not** use interactive MCP/Cursor PR update forms,
  confirmation cards, or other intermediate administrative approval steps that
  block completion. Only **final squash-and-merge** (or equivalent merge into
  `main`) remains reserved for explicit operator authorisation.
- **Physical target safety:** Do **not** inspect, interrogate, modify, or execute tests against the physical ApolloOS target (or any other physical target hardware) without explicit operator authorisation and compliance with the framework's safety gates.

## 4. Emulator Session Lifecycle (Standing Requirement)

Test-owned emulators (for example disposable WinUAE) must never be left running.
This is enforced by the harness, not by agent recollection:

- **Launch only through a managed session.** Start emulators only via
  `atestframework.session.ManagedSession` — for disposable WinUAE,
  `python tools/disposable_winuae_session.py run -- <command...>`, or a
  consumer harness that opens its own `ManagedSession`. Do not launch
  emulators with `Start-Process`, ad hoc scripts or IDE terminals, and do not
  attach tests to an emulator that no managed session owns: target-contacting
  tools refuse to run outside one (`require_managed_session`).
- **Mandatory teardown.** The session tears the emulator down on successful
  completion, failure, timeout (watchdog), exception and cancellation
  (SIGINT, SIGTERM, SIGBREAK, SIGHUP, interpreter exit). Teardown runs even
  when the session record cannot be written. If the harness itself dies, the
  operating system kills the emulator and its workload: on Windows the
  process is created inside a kill-on-close job object (no post-launch
  assignment window), on Linux the parent-death signal is armed before
  `exec`. Cancellation signals arriving during launch are deferred until the
  process is recorded, then delivered. The next session start, or
  `disposable_winuae_session.py reap`, closes and records any orphan.
- **Verified completion.** Report a session as complete only after positive
  verification that the process and every descendant have terminated and
  the session endpoint is entirely free (`TeardownReport.verified`). Unknown
  descendant state, or any listener left on the endpoint, is a failure,
  never a pass.
- **Preserve unrelated instances.** Never terminate an emulator the session
  did not launch, including an unrelated listener found on the session
  endpoint during teardown. An occupied endpoint causes refusal, not termination; never
  use name-based kills such as `Get-Process winuae | Stop-Process` or
  `taskkill /IM`. Closing an existing instance requires verified ownership
  (`disposable_winuae_session.py close --pid N`).
- **Leaving an emulator running** after testing requires explicit operator
  authorisation, recorded against the session
  (`ManagedSession.leave_running_with_operator_authorisation`).

## 5. Sensitive Data Protection

- Never store secrets, API keys, tokens, or credentials in version-controlled files or in `.atestframework/STATE.md`.
- Keep local state (`/.atestframework/`), local environment files (`.env`, `.env.*`), local and workspace MCP configuration (`/.mcp.local.json`, `/.cursor/mcp.json`), and generated artefacts excluded from version control (see [`CONTRIBUTING.md`](CONTRIBUTING.md), Section 6). Other shared Cursor configuration remains eligible for version control.
