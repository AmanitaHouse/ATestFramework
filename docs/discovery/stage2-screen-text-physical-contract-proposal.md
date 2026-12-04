# Physical Session Contract Proposal — defaults-only `amiga_screen_text`

> **Historical proposal.** Authorised physical session was executed and closed
> out under this contract ([`stage2-screen-text-closeout.md`](stage2-screen-text-closeout.md)).
> Binding, runtime paths, TLS fingerprint and screen bodies remain **local**
> operational records. Do not reuse this proposal to mint a new session.

## Operation class

| Class | This proposal |
| --- | --- |
| Bounded Stage 2 read-only discovery (`readonly_discovery`) | **Yes** (do **not** relabel as `bootstrap_discovery`) |
| Continuous operator supervision | **Not required** (ADR-0011 autonomous policy) |
| Manual console telemetry (fresh O7/O8) | **Not required** |
| Repeat bootstrap / RAM: list | **Not required** — retained Observed baseline (+ Observed RAM: list) stand |

## Exact admitted operation

| Field | Value |
| --- | --- |
| Tool | `amiga_screen_text` |
| Arguments (immutable) | `find=""`, `window=""`, `hidden=False`, `x=0`, `y=0`, `width=0`, `height=0` |
| Machine | Registered selector only (bound at call site; refuse substitutes) |
| Wire | `TEXT` (opcode **32**) after characterised connect residuals |
| Budgets | Provider ≤ 120 s; operation ≤ 60 s |
| Failure | Conservative hold; no retry / reconnect / fallback |

Altered filters, region bounds, incorrect types (including bool-as-int), unexpected keys and cross-operation substitutions are refused **before transmission**.

## Extent of screen-text collection

Defaults-only capture reads hooked Intuition/`Text()` content on the **front screen**, window by window (AmiGent render). It does **not**:

- open the AmiGent screen socket (unlike `amiga_screens` / screenshots);
- read screens behind the frontmost screen;
- guarantee visibility of windows opened before the daemon, or text drawn via custom pixel paths;
- establish Workbench-vs-CLI certainty, OS identity, volume layout, `T:` assign, verified operational baseline, or EXEC readiness.

Empty hooked text with recording active is a successful empty capture. `NOTEXT` / missing hooks / pre-1.3.0 messaging is **unsupported** and must not be recorded as Observed success.

## Privacy implications

Screen text may contain Shell output, requester messages, personal labels or secrets.

| Store | Content |
| --- | --- |
| Local authoritative evidence | Full raw / normalised text and local diagnostics retained under operational sensitivity |
| Public fixtures / CI / docs / ordinary result messages / exception summaries | Structured failure categories, counts, emptiness, collection kind, provenance — **no text bodies** and **no free-form provider dumps** |

Failure paths classify on the full provider response but expose only safe public categories derived from that classification (not a blanket communications-loss label, and not truncation alone). Sensitive provider exceptions are suppressed from ordinary rendered traceback chaining while local diagnostics are retained. Public fixtures publish an explicit safe-field allowlist. Communications-loss hold behaviour is preserved. Synthetic canaries must not appear in public summaries, fixture outcomes or ordinary exception rendering.

Operators approving this contract accept local retention of screen content for the authorised run only.

## Pre-operation evidence

| Field | Requirement |
| --- | --- |
| Record type | `ReadonlyDiscoveryPreEvidence` |
| Retained baseline | Observed `amiga_baseline` (host-processing-reconciled path acceptable) |
| Fresh console / re-bootstrap | Refused |

## Host enablement status

Implemented on `feature/stage2-screen-text-enablement`: exact-argument admission, `readonly_discovery`, `discover_screen_text_once`, privacy-aware mapping, isolated FakeAmiga TLS rehearsal (`physical_screen_text_verify.json`). Physical contact still requires a **new** single-use session contract after this proposal is approved.

## Explicit non-authorisation

Accepting or merging host enablement does **not** authorise physical contact, mint a session, deploy a daemon, or enable EXEC / Area C.
