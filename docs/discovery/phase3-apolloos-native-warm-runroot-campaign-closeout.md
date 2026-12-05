# Phase 3 — Warm RUN_ROOT campaign (close-out)

> **Status:** Warm campaign **accepted** — eventual **3/3** at **74/74**,
> **normal cleanup 3/3**, first-attempt **2/3**. Interaction and RAM-confinement
> corrections accepted. ADR-0012 Shell-route only.

## 1. Acceptance

| Item | Status |
| --- | --- |
| AppWindow observation-driven interaction | **Accepted** |
| RAM confinement (no global `T:` Assign) | **Accepted** |
| Warm eventual 74/74 × 3 | **Accepted** |
| Normal cleanup (staging + RUN_ROOT) × 3 | **Accepted** |
| First-attempt success 2/3 | **Accepted** |
| Prior baselines (25/25, 48/48, 71/71×5, warm 74×3 functional) | Retained |

## 2. Campaign metrics (r5)

| Metric | Value |
| --- | --- |
| Catalogue | **74** cases / 9 batches |
| Eventual successes | **3/3** |
| First-attempt successes | **2/3** |
| Normal cleanup (both drawers absent) | **3/3** |
| Free-bytes Δ (warm settle) | ≈ **−55 KiB** after first residual |
| First warm free Δ | ≈ **−140 KiB** (includes RexxMast / prior residual) |
| AppWindow host path | One deliberate drag; AppMessage authoritative |

Local evidence:
`.atestframework/.../warm-campaign-runroot-r5/` (`CAMPAIGN_SUMMARY.json`).

Fixture:
[`fixtures/phase3-apolloos-native-coverage/warm_runroot_campaign_summary.json`](fixtures/phase3-apolloos-native-coverage/warm_runroot_campaign_summary.json).

## 3. RUN_ROOT ownership and lock class

| Finding | Classification |
| --- | --- |
| Executing the harness **from** `RAM:atest-run/` left an empty drawer “object in use” | **Genuine framework/ops defect** — staging-lock class **migrated** |
| `RUN_ROOT` in session ownership, collision detection, and verified cleanup | **Corrected** — marker drawer + absent-after checks |
| Reboot-clear must treat `atest-run` like staging | **Corrected** |
| Execute from verified `T:` / `RAM:T/` (no Assign); ARexx on `T:`; Shell `cd SYS:` | **Correction** — do not execute from a drawer that must be Deleted |
| RexxMast SystemTags only with CurrentDir=`SYS:` (may pin `T:`/`SYS:`, not session drawers) | **Accepted fallback** when Shell pre-start misses |

## 4. Memory trend

### r5 (accepted)

| Run | Free Δ (bytes) | Cleanup |
| --- | --- | --- |
| warm1 first (fail `app_availmem_recovery`) | −139776 | normal |
| warm1 retry PASS | −55000 | normal |
| warm2 / warm3 PASS | −55000 (where measured) | normal |

### r6 (explicit `RAM:T/`, warm baseline)

| Run | Δ vs warm baseline | Step vs prior after |
| --- | --- | --- |
| warm1 | −92016 | — |
| warm2 | −147168 | **−55152** |
| warm3 | −202320 | **−55152** |

**Finding:** the ≈55 KiB figure is a **cumulative per-run loss** after the first warm run, not a one-time stable residual. Tolerances were not inflated.

### Root cause (ADR-0012 isolation)

| Probe | Δ free (bytes) | Interpretation |
| --- | --- | --- |
| soft_prep only | **0** | Prep is not the leak |
| stage harness + delete (no execute) | **0** | File staging is not the leak |
| idle Shell-route (no batches) | **−53896** exact ×3 | Framework overhead without subsystems |
| NewShell → EndShell only | **−53208** exact ×3 | Dominates the quantum |
| r6 warm `all` step | **−55152** | Shell cycle + small suite/RexxMast extras |

**Classification:** **ApolloOS defect candidate** — after verified `EndShell` (Shell window absent, RAM: clean), ≈**53208** bytes remain unreclaimed. Subsystem batches are not required. Framework staging cleanup is not the holder.

**Disposable AmigaOS 3.1 compare:** NewShell→EndShell and NewCLI→EndCLI reclaim to within 512 B slack; window gone and process not listed (`tasks()`). Defect report: [`phase3-apolloos-newshell-reclaim-defect.md`](phase3-apolloos-newshell-reclaim-defect.md).

Smallest reproducer: Workbench Execute → `C:NewShell` → `EndShell` → measure `sysinfo.total_free`.

Fixtures: [`warm_ramt_r6_memory_finding.json`](fixtures/phase3-apolloos-native-coverage/warm_ramt_r6_memory_finding.json), [`newshell_reclaim_defect.json`](fixtures/phase3-apolloos-native-coverage/newshell_reclaim_defect.json).

## 5. Genuine defects

| Item | Classification |
| --- | --- |
| `app_availmem_recovery` | **Retained intermittent candidate** (r5 warm1 first); r6 fail count 0; auto mem samples on recur |
| Cumulative ≈55 KiB free loss per warm run (r6) | **Root-caused** — NewShell/EndShell unreclaimed ≈53208 B (ApolloOS defect candidate); not a subsystem leak |
| Case-oracle reproducible failures | **None** |

## 6. Outstanding limitations

- Classic / general EXEC still blocked; `resource_safe_ready` false.
- Shell `Run` of RexxMast remains timing-sensitive; harness SYS: fallback retained.
- Physical evidence remains under `.atestframework/` (gitexcluded).
