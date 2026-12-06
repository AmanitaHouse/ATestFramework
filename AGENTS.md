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

## 4. Sensitive Data Protection

- Never store secrets, API keys, tokens, or credentials in version-controlled files or in `.atestframework/STATE.md`.
- Keep local state (`/.atestframework/`), local environment files (`.env`, `.env.*`), local and workspace MCP configuration (`/.mcp.local.json`, `/.cursor/mcp.json`), and generated artefacts excluded from version control (see [`CONTRIBUTING.md`](CONTRIBUTING.md), Section 6). Other shared Cursor configuration remains eligible for version control.
