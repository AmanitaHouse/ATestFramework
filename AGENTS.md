# AI Agent Instructions — ATestFramework

These harness-independent instructions govern AI-agent participation (Cursor, ChatGPT, and any other assistants) in the **ATestFramework** repository. They supplement [`CONTRIBUTING.md`](CONTRIBUTING.md) and the foundational documentation in [`docs/`](docs/) without duplicating their contents.

---

## 1. Local State Continuity

- **Consult before acting:** Read `.atestframework/STATE.md` at the beginning of every substantive working session.
- **Update after acting:** Update `.atestframework/STATE.md` following substantive work and whenever relevant decisions or context are received from the operator or the ATestFramework ChatGPT project.
- **Inter-agent visibility:** Do not assume that external chat tools (such as ChatGPT) have direct access to this local repository. Provide concise summaries or relevant extracts of `.atestframework/STATE.md` when synchronising.
- **Never commit local state:** `.atestframework/` is excluded by both `.gitignore` and `.git/info/exclude` and must never be staged or committed.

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
- **Explicit operator authorisation is required before performing any of the following:**
  - Creating commits, pushing branches, or deleting branches.
  - Opening, modifying, or merging Pull Requests.
  - Modifying GitHub repository or branch protection settings.
  - Running destructive Git operations.
- **Physical target safety:** Do **not** inspect, interrogate, modify, or execute tests against the physical ApolloOS target (or any other physical target hardware) without explicit operator authorisation and compliance with the framework's safety gates.

## 4. Sensitive Data Protection

- Never store secrets, API keys, tokens, or credentials in version-controlled files or in `.atestframework/STATE.md`.
- Keep local state (`/.atestframework/`), local environment files (`.env`, `.env.*`), local MCP configuration (`/.mcp.local.json`), and generated artefacts excluded from version control.
