# Application adoption proposal — independent consumer of developer preview

> **Status:** **Proposal** (pending operator ratification)  
> **Date:** 2026-12-06  
> **Package under assessment:** published `atestframework==0.1.0rc1`  
>   ([`docs/releases/0.1.0rc1-developer-preview.md`](../releases/0.1.0rc1-developer-preview.md);  
>   tag `v0.1.0rc1`)  
> **Does not:** expand the 138-case ApolloOS catalogue; reopen identity/release  
>   workstreams; authorise framework code changes; authorise physical contact;  
>   select a binding implementation objective without operator ratification

## 1. Phase objective

Demonstrate **practical reusability** of the published developer preview by an
**existing Amiga application project** that:

1. Installs the framework as a normal package (not via `PYTHONPATH=src` into
   ATestFramework).
2. Keeps its tests, oracles, target configs, evidence and disposition **outside**
   the ATestFramework repository.
3. Exercises application-relevant behaviour with **independent behavioural
   oracles**.
4. Records genuine consumer gaps **before** any proposal to change the framework.

This is the natural follow-on to accepted Phase 3b/3c reusability and live
consumer portability milestones
([`phase3-framework-reusability-closeout.md`](phase3-framework-reusability-closeout.md),
[`phase3-live-consumer-portability-closeout.md`](phase3-live-consumer-portability-closeout.md)).
Those milestones used a **framework-authored** sibling demo
(`atest-consumer-demo`). This phase requires a **pre-existing application**.

## 2. Epistemic discipline

| Category | Use in this document |
| --- | --- |
| **Independently verified** | Local filesystem / git observations stated below |
| **Accepted** | Published preview capabilities and prior close-outs cited |
| **Proposal** | Candidate ranking, first objective bounds, acceptance criteria |
| **Assumption** | Provisional fit of ApolloExplorer lifecycle to adapters (untested) |
| **Operator-confirmed** | None yet for this phase |

Framework deficiencies found during adoption are **consumer findings**. They do
**not** automatically authorise extending ATestFramework.

## 3. Candidate screening

### 3.1 Independently verified local inventory

| Path | Observation | Suitability |
| --- | --- | --- |
| `D:\Development\per\ApolloExplorer` | AmanitaHouse fork of ApolloExplorer; Amiga server sources under `Amiga/`; ApolloCrossDev Makefile; PC clients | **Primary recommendation** |
| `D:\Development\per\atest-consumer-demo` | Framework bootstrap demo for portability | **Excluded** — not an existing application |
| AmiGent trees under `D:\Development\per\amigent*` | Daemon / MCP host infrastructure | **Excluded** — not the application under test |
| `mindlink`, `keen`, `clover` | Non-Amiga or unrelated trees | **Excluded** |

### 3.2 Primary recommendation — ApolloExplorer

**Independently verified:**

- Repository: `https://github.com/AmanitaHouse/ApolloExplorer.git` (upstream
  `WDrijver/ApolloExplorer`).
- Amiga server entry and modules: `Amiga/ApolloExplorerServerAmiga.c`,
  client/discovery threads, `DirectoryList`, `VolumeList`, `SendFile`,
  `ReceiveFile`, `MakeDir`, `DeletePath`, `protocol.*`.
- Build: `Amiga/Makefile` targets `ApolloExplorerSrv` / `ApolloExplorerTool`
  via ApolloCrossDev GCC (68040 flags present in Makefile).
- Product role: Amiga-side server plus PC client for network file browse/transfer
  (README: MIT; Apollo V4 networking FAQ).

**Why it fits this phase (Proposal):**

- It is a real, shipped-style Amiga application with a clear host↔target
  contract (custom protocol), not a framework micro-demo.
- Behaviours map to measurable fixtures (volume list, directory list,
  mkdir/delete under a scratch path, file round-trip) with oracles that can be
  grounded in protocol/docs/PC-client expectations — independent of
  ATestFramework observation.
- Lifecycle (server start, readiness, shutdown, resource reclaim) is
  application-owned and therefore a meaningful adoption stress for the preview.

**Assumptions (unverified until a ratified objective runs):**

- A disposable AmigaOS environment can host a built `ApolloExplorerSrv` without
  undocumented ApolloOS-only requirements.
- Confined Shell-route / observation adapters in the preview can stage or
  observe enough of the lifecycle for a **minimal** first objective without
  unrestricted EXEC.

## 4. Published preview capabilities vs ApolloExplorer needs

Mapping uses **Accepted** capabilities from the 0.1.0rc1 preview notes and
consumer guide
([`docs/user/installation-and-suites.md`](../user/installation-and-suites.md)).

| ApolloExplorer need (Proposal) | Preview capability (Accepted) | Fit |
| --- | --- | --- |
| Install framework out-of-tree | `pip install …@v0.1.0rc1`; `atest` CLI; `list-adapters` | Strong |
| Separate target config from tests | `TargetConfig` JSON; credential refs (`key_path` / `key_env`) | Strong |
| Simulated / offline rehearsal | `simulated`, `isolated_observation`, application-oriented suite examples | Strong for host workflow rehearsal |
| Disposable AmigaOS execution | `disposable_amigaos_observation`; prior live disposable Echo/app paths | Partial — app server lifecycle not demonstrated |
| Physical ApolloOS | `confined_echo_shell` + ADR-0012 objective authorisation | Deferred — prefer disposable first |
| Custom ops/assertions | Trusted `register_operation` / `register_assertion` / `register_adapter` | Available; use only if needed |
| Native binary binding | Confined app bind (hash/size/`workload_id`); trusted code, not sandboxed | Partial — AE server is a long-lived network service, not a micro-app smoke |
| Evidence + disposition | `.atestframework/host-state/` in consumer tree; shared `machine_id` | Strong for consumer isolation |
| Independent oracles | Framework records assertions; oracle **content** must come from app fixtures/protocol | Consumer responsibility |
| Server readiness / shutdown / reclaim | No first-class “daemon lifecycle” adapter in preview | **Gap / consumer finding risk** |
| AE custom TCP/UDP protocol as transport | Not a built-in adapter; would be extension or external oracle harness | **Gap / consumer finding risk** |
| Unrestricted EXEC / arbitrary launch | Explicitly refused in preview | Must not be assumed |

Prefer **unmodified** published framework. If gaps block adoption, record them as
findings; propose framework changes only after ratification — never as a silent
side-effect of writing tests.

## 5. Installation and integration requirements (Proposal)

Consumer layout (independent of ATestFramework git tree):

```text
ApolloExplorer/   (or a sibling apolloexplorer-atest consumer owned by that project)
  .venv/
  pyproject.toml          # depends on atestframework @ v0.1.0rc1
  targets/*.json          # adapter + machine_id + state_dir + key refs
  tests/*.json            # prepare / execute / assertions / cleanup
  fixtures/               # predetermined inputs + expected oracle artefacts
  extensions/             # only if required; trusted host code
  .atestframework/        # local evidence/disposition (gitignored)
```

Install sketch (Accepted install pattern):

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
python -m pip install -U pip
python -m pip install "atestframework @ git+https://github.com/AmanitaHouse/ATestFramework.git@v0.1.0rc1"
atest list-adapters
```

Constraints:

- Do not embed secrets in JSON.
- Do not put ApolloExplorer suites into ATestFramework `examples/` or the
  138-case catalogue.
- Do not treat `atest-consumer-demo` as the adoption vehicle.

## 6. Application lifecycle management (Proposal)

Adoption must treat ApolloExplorer server lifecycle as a first-class concern:

| Stage | Intent | Measurable signal (Proposal) |
| --- | --- | --- |
| Build/stage | Produce known binary (hash recorded) | Build log + SHA-256 of `ApolloExplorerSrv` |
| Start | Launch under disposable AmigaOS within authorised bounds | Process/port or protocol readiness probe |
| Ready | Server accepts discovery/client handshake | Predetermined fixture exchange succeeds |
| Exercise | Bounded ops (e.g. volume/dir under scratch) | Oracle match on fixture expectations |
| Shutdown | Orderly stop of **session-owned** server | Process absent / port closed |
| Reclaim | Scratch paths and memory disposition restored | Cleanup assertions + disposition CLEAN |

**Assumption:** readiness and reclaim may initially be verified by a combination
of disposable-target observation and **external** PC-side protocol checks
(independent oracle), not by inventing AmiGent EXEC.

If the published adapters cannot express start/ready/stop/reclaim without
unrestricted EXEC or persistent writes, that is a **consumer finding**, not an
implicit framework change request.

## 7. Independent behavioural oracles

Oracles must not collapse to “ATestFramework said PASS.”

**Proposal — controlled fixtures with predetermined expected results:**

1. **Fixture pack** under the consumer: known scratch directory tree, known
   small file bytes, known volume-name expectations for the disposable image.
2. **Expected artefacts** checked in (or generated by a sealed fixture builder):
   expected directory listing digests, expected file SHA-256, expected protocol
   response fields from ApolloExplorer protocol headers/docs.
3. **Dual path where feasible:**
   - Simulation / FakeAmiga-shaped runs validate **consumer wiring** only
     (install, suite, extensions, cleanup bookkeeping).
   - Disposable AmigaOS runs validate **genuine application execution** against
     the same fixture expectations.
4. **Fail closed** if the disposable environment drifts from the fixture
   baseline (image/identity mismatch) — do not rewrite expectations to match
   a dirty target.

## 8. Measurable adoption acceptance criteria

Distinguish **simulation** from **genuine application execution**.

### 8.1 Simulation / wiring gate (necessary, not sufficient)

| ID | Criterion |
| --- | --- |
| S1 | Consumer installs `0.1.0rc1` from the published tag without framework editable install |
| S2 | `atest list-adapters` succeeds in the consumer venv |
| S3 | At least one suite run on `simulated` (or isolated observation) completes with three-dimensional results and evidence under the **consumer** `.atestframework/` |
| S4 | Documentation gaps encountered are logged as findings (not silently worked around in the framework repo) |

### 8.2 Genuine application execution gate (disposable AmigaOS)

| ID | Criterion |
| --- | --- |
| G1 | Known-hash `ApolloExplorerSrv` (or agreed subset) is present on the disposable target by an authorised staging path |
| G2 | Server reaches **ready** against a predetermined readiness oracle |
| G3 | At least one fixture-backed behavioural case matches the predetermined expected result (not only framework observation PASS) |
| G4 | Session-owned server is shut down and scratch reclaim verified (cleanup dimension clean; disposition not left Held without record) |
| G5 | No ApolloOS catalogue cases added; no unrestricted EXEC; no silent framework patches |

**Physical ApolloOS** is **out of scope** for the proposed first objective.
Success on disposable AmigaOS does **not** claim physical readiness.

## 9. Proposed minimal first implementation objective (deferred selection)

> **Status:** **Proposal only** — not authorised for execution until the operator
> ratifies the candidate **and** this objective (or an amended one).

**Preferred first objective (bounded):**

1. **Consumer:** ApolloExplorer-owned tree (in-repo `atest/` or sibling consumer
   owned by that project) installing published `0.1.0rc1`.
2. **Target class:** **disposable AmigaOS** before any physical ApolloOS.
3. **Scope:** one readiness probe + one fixture-backed behavioural case
   (e.g. directory list or mkdir/reclaim under a disposable scratch path) +
   shutdown/reclaim verification.
4. **Adapters:** published preview only; extensions only if unavoidable; record
   gaps first.
5. **Non-scope:** catalogue expansion; physical ApolloOS; unrestricted EXEC;
   framework feature work unless separately authorised after findings.

Until ratification, **no implementation objective is selected**.

## 10. Usability and documentation gaps (expected consumer findings)

To be filled during adoption; initial **Proposal** watch-list from preview docs:

- Install examples emphasise `file://` paths; git-tag install for released
  consumers should be equally prominent in consumer-facing docs.
- Application **daemon lifecycle** (long-lived server) is weaker than Echo /
  micro-app smoke narratives.
- Independent oracle authoring (fixture packs) is underspecified relative to
  Echo’s documented oracle lock.
- Mapping AE’s custom protocol into `atest` operations may push consumers toward
  extensions quickly — document when that is appropriate vs when the harness
  should stay outside AmiGent EXEC.

## 11. Non-goals and constraints (retained)

- No expansion of the 138-case ApolloOS catalogue; retain NewShell / ScrollRaster
  defects as-is.
- No reopen of identity correction or release rewriting.
- Prefer unmodified published framework; deficiencies → findings first.
- Consumer remains independent of the ATestFramework repository.
- No physical ApolloOS contact without a later, explicit authorised objective
  (ADR-0012).
- Do not assume undocumented AmiGent or ApolloOS capabilities; Workbench remains
  the desktop target; distinguish CLI-without-Workbench from boot-without-
  Startup-Sequence.
- Preserve existing local evidence/disposition artefacts; do not wipe as part of
  adoption housekeeping.

## 12. Operator decisions requested

1. Ratify **ApolloExplorer** as the adoption application (or name an alternate
   existing Amiga application).
2. Ratify or amend the **minimal disposable-AmigaOS first objective** in
   Section 9.
3. Confirm consumer home: in-tree under ApolloExplorer vs a dedicated sibling
   consumer repository owned by that project.

Until those decisions, this document remains a **Proposal** only.
