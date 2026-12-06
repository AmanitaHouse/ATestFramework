# Contributing to ATestFramework

This document defines the repository development governance, branching and Pull Request workflow, review standards, and AI-agent responsibilities for **ATestFramework**.

For project mission, scope, and design principles, see [`docs/CHARTER.md`](docs/CHARTER.md) and [`docs/DESIGN-PRINCIPLES.md`](docs/DESIGN-PRINCIPLES.md). For Architectural Decision Record conventions, see [`docs/adr/README.md`](docs/adr/README.md). For Amiga developer-documentation inventory and oracle citations (operator-local Books library; not copied into Git), see [`docs/reference/amiga-dev-library-inventory.md`](docs/reference/amiga-dev-library-inventory.md) and [`docs/reference/oracle-traceability.md`](docs/reference/oracle-traceability.md).

---

## 1. Development Governance Policy

The following rules govern all changes to this repository:

- **Authorised Git identity:** The only authorised human author, committer and
  annotated-tag tagger is **AmanitaHouse**
  (`226066545+AmanitaHouse@users.noreply.github.com`). Local commits and
  annotated tags must use that identity. GitHub web-flow / squash-merge
  metadata (`GitHub <noreply@github.com>` as *committer*) is distinct and
  permitted on GitHub-generated merges; it must not be used as a local
  identity. Preventive checks live in `.githooks/` (`pre-commit`, `pre-push`;
  `core.hooksPath`), `tools/check-git-identity.*` (resolved via `git var`),
  `tools/tag-annotated.sh`, and `.cursor/hooks/git-identity-guard.py`.
- **`main` is authoritative:** The `main` branch represents the authoritative, reviewed state of the project.
- **No direct commits to `main`:** Direct commits to `main` are prohibited, with the sole exception of an explicitly authorised initial repository bootstrap.
- **Branch-based workflow:** All substantive development work shall occur on appropriately named working branches created from an up-to-date `main`.
- **Reviewed Pull Requests:** Changes shall enter `main` exclusively through reviewed GitHub Pull Requests.
- **Merge strategy:** **Squash and merge** is the initial default merge strategy, keeping `main` history clean and aligned with logical bodies of work.
- **Human merge authority:** Final merge authorisation always remains with the human operator.
- **Logical scope and branch retirement:** Each working branch should represent a cohesive, logical body of work and shall be deleted (retired) once successfully merged into `main`.

---

## 2. Branch Naming Conventions

Use lowercase, kebab-case branch names prefixed by the primary type of work:

| Prefix | Use | Example |
| --- | --- | --- |
| `docs/` | Foundational, architectural, governance, or user documentation | `docs/phase-1-foundation` |
| `adr/` | New or updated Architectural Decision Records | `adr/capability-contract` |
| `feat/` | New framework capabilities or specifications | `feat/capability-abstraction` |
| `fix/` | Corrections to documentation, specifications, or code | `fix/lifecycle-taint-handling` |
| `test/` | Test specifications or validation suites | `test/cli-ram-baseline` |
| `chore/` | Repository housekeeping, CI, or tooling configuration | `chore/branch-governance` |

Guidelines:
- Keep branch names descriptive, concise, and scoped to one logical change.
- Avoid long-lived personal or catch-all branches.
- Retire the remote and local working branch promptly after merging into `main`.

---

## 3. Pull Request Workflow

1. **Synchronise with `main`:** Ensure local `main` is up to date with `origin/main` before branching.
2. **Create a working branch:** Branch from `main` using the naming conventions in Section 2 (for example, `docs/phase-1-foundation`).
3. **Develop and verify locally:**
   - Keep changes focused on the branch's stated objective.
   - Verify `git status` before staging so local project state (`.atestframework/`), generated artefacts, and sensitive or machine-specific local configuration (`.env`, `.mcp.local.json`, `.cursor/mcp.json`) are never staged.
4. **Push and open a GitHub Pull Request:**
   - Target `main` as the base branch.
   - Write a clear PR title (which becomes the squashed commit title on `main`).
   - Include a structured PR description covering:
     - Summary of changes and scope.
     - Related documents, ADRs, or issues.
     - Explicit distinction between **agreed requirements**, **proposals**, **assumptions**, and **unresolved matters** (where design or documentation is affected).
     - Verification steps performed.
5. **Review and iterate:** Address review comments on the working branch; keep review discussion transparent on the PR.
6. **Squash and merge (operator only):** Once review is complete, the human operator authorises and performs the squash and merge into `main`.
7. **Retire and synchronise:** Delete the merged working branch (remotely and locally) and fast-forward local `main` to `origin/main`.

---

## 4. Review and Quality Requirements

Before approving a Pull Request for merge into `main`, reviewers should verify:

- **Language and clarity:** Documentation uses **Australian English** consistently and adheres to shared definitions in [`docs/TERMINOLOGY.md`](docs/TERMINOLOGY.md).
- **Epistemic integrity:** Agreed requirements, proposals, assumptions, and open questions are clearly distinguished; open design matters are surfaced rather than silently resolved.
- **Constraint compliance:**
  - No undocumented ApolloOS or AmiGent capabilities are assumed.
  - Workbench (not Directory Opus) is treated as the target desktop environment.
  - *CLI without Workbench running* is distinguished from *booting without `Startup-Sequence`*.
  - Implementation technologies are not selected prematurely without dedicated evaluation and ADRs.
- **ADR hygiene:** Architectural changes include appropriate ADRs following [`docs/adr/README.md`](docs/adr/README.md), preserving existing ADR identifiers.
- **Repository hygiene:** No secrets, credentials, generated test evidence, or Git-ignored local state files (such as `.atestframework/STATE.md`) are included in the diff.

---

## 5. AI-Agent Responsibilities

ATestFramework uses AI assistants (such as Cursor and the ATestFramework ChatGPT project) under human operator oversight. All AI agents working on this repository must follow these rules:

- **Operator authorisation gate:** Do **not** commit, push, create or merge Pull Requests, delete branches, modify GitHub repository settings, or perform destructive Git operations without explicit operator authorisation.
- **Target hardware safety:** Do **not** modify or execute tests against physical target hardware without explicit operator authorisation and adherence to safety gates.
- **Local and remote agent access:**
  - *Local agents* (such as Cursor operating within the operator's working tree) can access the local working tree, including uncommitted and unpushed work and excluded local files such as `.atestframework/STATE.md`.
  - *Remote agents* (such as the ATestFramework ChatGPT project through its GitHub integration) can access only content pushed to GitHub and information supplied to them directly; they cannot see the local working tree or excluded local files.
  - Remote integrations that expose write operations are restricted to inspection and review unless the operator explicitly authorises otherwise; the operator authorisation gate applies equally to local and remote agents.
- **Local state continuity** (mandatory for agents with local filesystem access; remote agents rely on GitHub and relevant operator-supplied context):
  - Consult `.atestframework/STATE.md` at the beginning of substantive working sessions.
  - Update `.atestframework/STATE.md` after substantive work and upon receiving relevant decisions from the operator or the ATestFramework ChatGPT project.
  - Never stage or commit `.atestframework/STATE.md` or any file under `/.atestframework/`.
  - When synchronising with remote agents, provide only the relevant extracts or state changes from `.atestframework/STATE.md`; do not routinely reproduce the entire file.
- **Authoritative sources:** Treat version-controlled documentation in `docs/` and `docs/adr/` as authoritative; `.atestframework/STATE.md` supplements rather than supersedes them.
- **No silent decisions:** Surface uncertainties, trade-offs, and unverified assumptions explicitly rather than resolving them silently.

---

## 6. Local State and Sensitive Files

Repository ignore rules are defined in [`.gitignore`](.gitignore):

- **Excluded from version control:** Local project state (`/.atestframework/`), local environment files (`.env`, `.env.*`), local MCP configuration (`/.mcp.local.json`), machine-specific workspace MCP configuration (`/.cursor/mcp.json`), generated test evidence (`/results/`, `/artifacts/`, `/logs/`, `/reports/`, `/coverage/`), build outputs, and local caches.
- **Preserved for version control:** Shared editor configuration, other shared Cursor configuration (such as Cursor rules), agent/harness instructions, test fixtures, and sanitised templates (such as `.env.example` and `.env.template`).

Never store secrets, tokens, or credentials in version-controlled files or in `.atestframework/STATE.md`.
