# ADR-0016: Confined Echo Physical Execution Contract

- **Status:** **Ratified** (2026-12-13) as a bounded contract-design decision.
  The bounded policy and architectural direction are accepted. Ratification
  does not establish that the required production observations are available.
  It does not authorise approval issuance, admission enablement or physical
  contact.
- **Decision Basis:** Operator ratification of 2026-12-13 under
  [`ADR-0012`](0012-objective-level-operator-authorisation.md), after the
  clarifications in this record
- **Date:** 2026-12-13

This ratification does not by itself change running code. Offline
implementation is the subsequent objective
`PHYSICAL_ECHO_EXECUTION_CONTRACT_IMPLEMENTATION`. Contact remains refused
until a later objective is explicitly authorised to touch the physical target.

## Context

ADR-0011 permits exactly one contracted tool: `amiga_baseline`, `amiga_list`
with `path=RAM:` and `recursive=False`, or defaults-only `amiga_screen_text`.
`SessionAuthorisation` refuses any other `permitted_operation`.
`formal_observation` additionally requires a test-specification digest and
authorises only `amiga_list`. A nonempty digest is not permission to run
`C:Echo ATEST_ORACLE_OK`.

The common functional workload is
`examples/tests/amiga_dos_echo_oracle_formal.json`. Its canonical digest,
from `test_specification_digest` of the loaded definition, is
`2e4f2f48c37cdf401f8f85446edfb71109fca499c8ac531c2fc1a435ac136669`.
That specification identifies the behavioural oracle. It does not require
`lifecycle.application` and it does not require Stage 8 verification.
Classic `amiga_exec` remains refused.

The common semantic contract is exact normalised stdout `ATEST_ORACLE_OK`
and an actual observed command return code of zero. The confined route's
current script uses `IF WARN` to write a classified `0` or `10`. AmigaDOS
`IF WARN` is a severity band. A written `0` means the band was not warn or
worse under the script's `FAILAT`. It is not the preceding command's numeric
return code. The same classification is what
`build_confined_shell_script` uses for the shared disposable Echo route.
Historical disposable, Avail, Sort, Copy and ApolloExplorer results and
verdicts stay as recorded. This decision does not reopen those objectives
and does not treat their WARN-class files as proof of an exact return code.

Disposable live acceptance of the Echo workload is outstanding. Run
`0277f5b2-6da1-4996-8e60-32b85c3db8c5` halted at qualification before Echo
executed, and `amigaos31-a4000-echo-1` remains `TAINTED`. That rejection is
not portability evidence. Offline controlled-transport success is not
physical evidence.

`PhysicalEchoShellAdapter.physical_contact_allowed` returns false for every
non-loopback target. `CONFINED_ECHO_REAL_CONTACT_ENABLED` is false. Adding
the operation name to `PERMITTED_OPERATIONS` does not change that refusal.
`apollo-v4-sa-phys-1` remains contact-disabled.

The registered physical path already has issuance, a durable claim, single-use
provider-launch consumption and sealed `AdmittedExecutionOwnership`. Those
mechanisms match a registered machine, endpoint and TLS identity, and they
refuse fictional, simulated, path-verification and unit-test-nominal records.
`SessionAuthorisation.contract_digest` does not currently include an
`objective_id`. A caller-supplied objective label is not authority until that
identifier is inside the authoritative digest and is checked again at
issuance, claim and ownership. A second approval store is not required.

Ordinary Echo route helper allowlists are not physical admission. Authority
is enforced at each actual contact, not only when the adapter is constructed
or when the provider is first launched. TLS identity is verified on the
admitted transport itself.

## Decision

Add one permitted operation, `confined_echo_oracle`, and one operation class,
`confined_echo_execution`. Do not extend `formal_observation`. Do not add a
general EXEC authority. Do not add a parallel approval mechanism.

`confined_echo_execution` is a narrowly bounded autonomous execution class
under ADR-0012. It does not require continuous operator supervision, and it
does not require the operator to collect telemetry the admitted framework
can obtain. The future live objective still needs its own authorisation.
Acknowledgement of residual host-egress risk for that objective is specific
to it. Prior discovery approvals do not supply that acknowledgement.

The operation class does not retry, reconnect, fall back, rediscover or
start physical recovery. An uncertain or abnormal condition stops further
workload activity, preserves the evidence already collected, and applies the
disposition that evidence supports. Only cleanup that is authorised,
demonstrably safe, and limited to session-owned objects may continue, and
only inside the existing authority and the operation deadline.

### Functional oracle

Acceptance of the command requires both:

- exact normalised stdout `ATEST_ORACLE_OK`;
- the actual observed return code of that command, and that value must be zero.

The WARN-class file is not that return code. The offline implementation
investigates native return-code capture from existing source material and
documentation. If exact capture cannot be established through supported
native facilities, the return-code requirement is **BLOCKED**. The
implementation must not invent a status and must not weaken the oracle to
the WARN-class value.

### Two bound definitions

The functional workload digest and the production lifecycle definition are
different objects. Both are bound through the existing session contract.

| Digest | What it binds |
| --- | --- |
| Functional workload | Canonical digest of `examples/tests/amiga_dos_echo_oracle_formal.json` |
| Production lifecycle | An explicit lifecycle extension: approved staging-script bytes and their digest, supporting operations, Shell policy, Stage 8 verification, and the evidence required below |

A staging-mutating workload cannot obtain overall acceptance with
`CLEANUP_NOT_REQUIRED`. The production path reuses `LifecycleRunner`,
lifecycle authorisation and durable evidence. Independent assessment reads
the persisted evidence. It separately requires functional output, command
completion, staging ownership and absence, resident-Shell quiescence, target
health, resource reclamation within 64 bytes, evidence completeness,
disposition and managed-session closure.

The AmigaOS 3.1 ADR-0015 initialisation signature is not applied to ApolloOS.
The ApolloOS NewShell defect `newshell_endshell_unreclaimed_53208` stays
recorded. This contract does not issue `NewShell`, `NewCLI`, `EndShell` or
`EndCLI`, and it does not require the intentionally resident `ATEST-FW`
Shell to terminate.

### Authority bindings

An approval under this class is valid only when `contract_digest` includes
every row below, and issuance, the durable claim and
`AdmittedExecutionOwnership` carry the same values.

| Binding | Required value |
| --- | --- |
| Registered machine | `framework_target_id`, roster, machine selector and endpoint match the registered physical binding. The registered target is `apollo-v4-sa-phys-1` |
| TLS identity | Fingerprint matches the registered peer, checked on the admitted transport |
| Runtime, registration, preflight | Existing `runtime_identity_digest`, `registration_contract_digest` and `preflight_contract_digest` |
| Objective | `objective_id` `PHYSICAL_CONFINED_ECHO_ORACLE`, present in the digest. This ratification does not authorise that live objective |
| Definitions | Both digests in the table above |
| Application command | Exactly `C:Echo ATEST_ORACLE_OK` |
| Staging script | Exact approved bytes and their digest. The current `IF WARN` script is not approved as the return-code oracle |
| Supporting operations | The exact set below, with exact arguments |
| Ownership | Managed session, one run, one exclusive in-progress exclusion, one provider-launch consumption |
| Deadlines | Provider maximum 120 seconds. Operation maximum 60 seconds, covering connection, TLS verification, bounded preparation, command execution, observation and cleanup |

Supporting operations, each named in the contract rather than implied by a
helper allowlist:

- sysinfo for the residency-inclusive baseline, target responsiveness and the final measurement;
- screen text for failure requesters, the idle prompt and command completion at window level;
- UI tree for dedicated-Shell identity, input focus and consistent identity along the route;
- non-recursive `RAM:` listing before staging acquisition and after cleanup;
- owned-file create, read and delete limited to `RAM:atest-apollo-behav` and its `run`, `stdout` and `rc` children;
- bounded input into the identified Shell only;
- session-owned cleanup of those children.

The Shell current directory is an explicit binding. The admitted value is
`RAM:` while staging is used, unless a later bound value names another
directory outside the staging drawer. The Shell must never have the staging
drawer as its current directory. A current-directory change that is not in
the contract is refused.

### Observations the lifecycle must record

A window title is not sufficient evidence of identity, readiness or
quiescence. The route records one unambiguously identified dedicated Shell
and shows that the same identity is the input focus at every input step.
Required observations are: input focus on that Shell, an idle prompt before
input, no pending input, and the bound current directory. Ambiguous identity,
unrelated focus, pending input, a failed observation or an ownership
collision refuses the route.

Staging absence requires a successful `RAM:` enumeration before acquisition
and again after cleanup. An empty result from an unsuccessful or ambiguous
enumeration is not absence. On the real physical path, absence is not
inferred from adapter defaults or from controlled-transport state.

Target health is responsiveness together with absence of observable failure
requesters. A successful sysinfo response alone is not health.

Window-level command completion and quiescence are recorded separately from
task-level or process-level observations. Where a production interface cannot
establish a mandatory item, that item stays **BLOCKED**. A boolean success
flag is not a substitute.

### Revocation

Revocation uses the existing approval record. Before claim, a status other
than `issued` refuses admission. During an active execution, revocation,
expiry, completion, or a foreign or otherwise inadmissible authority refuses
any further target transmission, including cleanup that has not already been
shown to be safe and session-owned. The claim remains single-use. No new
approval store is created.

Ratification does not set `CONFINED_ECHO_REAL_CONTACT_ENABLED`, does not set
`physical_admission_enabled`, and does not make `physical_contact_allowed`
return true.

## Rationale

`formal_observation` is the list-only class. Extending it would make an Echo
digest look like list permission. A new class with one operation keeps that
refusal intact and gives the autonomous execution rule a place that is not
discovery.

The dedicated `ATEST-FW` Shell stays resident because ApolloOS
`NewShell`/`EndShell` does not reclaim the recorded 53,208-byte quantum.
Residency is part of the baseline. It is not proved by the window title.

ApolloKnowledgeBase `guides/testing-on-v4-hardware.md` shows `C:Echo` with an
argument writing that argument on a V4. That supports the command form. It
does not show `ATEST_ORACLE_OK` on `apollo-v4-sa-phys-1`. This decision does
not contact the target.

Treating `IF WARN` output as return code zero would weaken the locked oracle.
The phase 3 oracle already requires return code zero and describes the
manual's `0` as the success class. Those are not the same observation. The
implementation has to find a supported native capture or report the
requirement blocked.

## Consequences

### Positive

- One existing authority path can carry this workload once the offline
  implementation exists and a later objective authorises contact.
- List-only formal observation, general EXEC, and the fail-closed contact
  flag stay separate.
- Functional acceptance and lifecycle acceptance cannot collapse into one
  digest or into `CLEANUP_NOT_REQUIRED`.

### Negative and Trade-Offs

- Exact return-code capture may be **BLOCKED** if supported native facilities
  cannot provide the command's numeric code.
- Several Shell and health observations may likewise be **BLOCKED** on the
  current production interface. Ratification does not assert that they are
  available.

### Operational Implications

- No physical contact, grant issuance or admission enablement follows from
  this ratification.
- The disposable Echo qualification is unchanged and is not evidence that
  this physical contract has succeeded.
- Historical Avail, Sort, Copy and ApolloExplorer acceptances are unchanged.

## Assumptions

- The production AmiGent used for restricted physical sessions may be able to
  list `RAM:`, read a UI tree, type into an existing Shell, and read and
  delete owned `RAM:` files. Each of those remains a required observation.
  Where the interface does not supply it, the lifecycle records **BLOCKED**
  and does not pass.
- The resident `ATEST-FW` Shell is an intended long-lived Shell.

## Unresolved Matters

- Whether supported native facilities can capture the actual command return
  code. The offline implementation reports **BLOCKED** if they cannot.
- Which of focus, idle prompt, current directory, successful enumeration,
  failure-requester absence and task identity the production interface can
  actually return.
- Live execution of `PHYSICAL_CONFINED_ECHO_ORACLE` is not authorised.
- `CONFINED_ECHO_REAL_CONTACT_ENABLED` remains false.

## Related Documents

- [ADR-0011](0011-initial-supervised-physical-operating-model.md)
- [ADR-0012](0012-objective-level-operator-authorisation.md)
- [ADR-0015](0015-execution-environment-initialisation-and-qualification.md) — bounded adoption for the AmigaOS 3.1 disposable profile only; not applied to ApolloOS by this decision
- [`../discovery/physical-echo-execution-contract-review.md`](../discovery/physical-echo-execution-contract-review.md)
- [`../discovery/phase3-amiga-dos-echo-oracle.md`](../discovery/phase3-amiga-dos-echo-oracle.md)
- [`../discovery/portable-compatibility-echo-execution-contract-proposal.md`](../discovery/portable-compatibility-echo-execution-contract-proposal.md)
