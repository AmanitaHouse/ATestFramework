# Objective — ApolloExplorer disposable lifecycle adoption

> **Status:** **Closed**: successful independent framework adoption and genuine
> defect detection
> ([acceptance](apolloexplorer-disposable-lifecycle-adoption-acceptance.md))  
> **Objective id:** `APOLLOEXPLORER_DISPOSABLE_LIFECYCLE_ADOPTION`  
> **Date:** 2026-12-06  
> **Predecessor:** `GENUINE_DISPOSABLE_LIFECYCLE_OBSERVATION` (**accepted**; PR #35)  
> **Policy:** Disposable WinUAE only. No physical ApolloOS contact. No catalogue
> expansion. No manufactured evidence. No admission bypass. No reclaim-clamp
> relaxation. ApolloExplorer-specific logic remains in the consumer repository.

## Goal

Adopt ApolloExplorer as an independent consumer of the accepted application
lifecycle observation mechanisms: after **verified disposable-target recovery**
and re-admission, demonstrate genuine server startup, readiness, fixture-backed
protocol behaviour, orderly termination, target health, and resource
reclamation — without repurposing confined micro-app admission or synthesising
oracle tokens.

## Required outcomes

1. **Verified recovery before re-admission** on the authoritative machine
   disposition store (historic TAINTED `e0186352` retained in incomplete-run
   history). Recovery evidence must be measured, not manufactured.
2. **Correct** the launcher `SystemTags` / `SYS_Asynch` handle-ownership defect
   in the consumer (parent must not `Close` transferred handles).
3. **Integrate** ApolloExplorer with `lifecycle.application` /
   `observe_application_lifecycle` and sealed `LifecycleObjectiveAuthorisation`.
4. **Demonstrate** on disposable WinUAE:
   - genuine server startup
   - readiness (listen / protocol handshake)
   - fixture-backed protocol behaviour
   - orderly termination
   - target health (no Software Failure / alert acceptance gate)
   - filesystem and memory reclaim within the existing 64-byte clamp
5. **Preserve** rejected-run evidence (`b70adab4`) and authoritative disposition
   history.

## Explicit non-goals

- Physical ApolloOS contact
- Unrestricted EXEC / AmiGent capability invention
- Embedding AE protocol knowledge in ATestFramework
- Silent bypass of admission, disposition, or reclaim gates
- Final release / catalogue expansion / moving `v0.1.0rc1`

## Repository boundary

| Concern | Home |
| --- | --- |
| Framework lifecycle contract, admission, disposition, reclaim | ATestFramework |
| AE protocol, fixtures, launcher, consumer adapter, AE evidence | ApolloExplorer `atest/` |
| SystemTags async ownership rules (generic) | [`systemtags-async-handle-ownership.md`](systemtags-async-handle-ownership.md) |

## Acceptance posture

Closed on 2026-12-06. Framework PR #36 (`36c762a`) and ApolloExplorer PR #2
(`d6b8583`) were squash-merged by the operator. Run `289d6efd` failed honestly
on memory reclaim (`209,728` bytes against the 64-byte clamp). The operator
accepted this as a valid defect-detection outcome. `disposable-amigaos-a4000`
remains **TAINTED**. See
[`apolloexplorer-disposable-lifecycle-adoption-acceptance.md`](apolloexplorer-disposable-lifecycle-adoption-acceptance.md).
