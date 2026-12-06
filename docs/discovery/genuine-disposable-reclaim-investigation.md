# Disposable AmigaOS reclaim investigation (sanitised)

> **Status:** Command-delivery corrected; observation-mechanism run **accepted**  
> **Accepted run:** `ba06198e-7acc-4757-a566-409f243ba4e1` (reclaim Δ **0**)  
> **Historic TAINTED:** `e0186352` preserved; admission hold retained  
> **Clamp:** 64 bytes (**not** relaxed)  
> **PR #35:** merged (`991766d`); objective closed

## Infrastructure failure and fix

Operator observation: `EndShell` typed without Return, then concatenated
`EndShellEndShell`. Corrected by `shell_command_delivery` (empty line, exact
command, Return confirm, no append). Echo success uses capture — not typed
oracle text. Disposable lifecycle opts into Shell **task** termination;
confined physical routes remain window-only (capability-aware).

## Differentials (retained)

| Phase | Result |
| --- | --- |
| Idle / observation-only | Δ 0 |
| RAM fixture | Path confirmed absent; small allocator residual possible |
| NewShell → EndShell | Window + interactive task terminated; ~35 KiB held while open |
| Echo in Shell | File-capture oracle OK |
| Lifecycle `ba06198e` | **PASS**, reclaim **Δ = 0** (not re-executed for another PASS) |

## Disposition

Authoritative store only. Historic TAINTED `e0186352` remains on the target
record with an **admission hold**. Accepted observation-mechanism evidence
(`ba06198e`) is not treated as recovery verification or operator confirmation;
manufactured recovery / `clear_taint` was withdrawn. Sibling disposition stores
are refused.
