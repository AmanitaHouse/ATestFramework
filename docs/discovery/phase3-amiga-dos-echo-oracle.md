# Phase 3 — AmigaDOS `Echo ATEST_ORACLE_OK` behavioural oracle

> **Status:** Oracle locked. Formal confined Shell-route behavioural test
> executed on ApolloOS (absolute `C:Echo`; not general EXEC). Classic /
> general physical EXEC remains **blocked**. Area C / C-REQ-3 option D
> feasibility is tracked separately
> ([`phase3-area-c-option-d-feasibility.md`](phase3-area-c-option-d-feasibility.md)).
>
> **Capture plumbing note (AmigaOS 3.1 SystemTags):** Shell-internal unqualified
> `Echo` did **not** deliver bytes to a custom `SYS_Output` FileHandle in the
> accepted standalone harness. The bounded-capture experiment that passed used
> external `C:Echo`. Preserve that compatibility finding; the oracle command
> text below remains the behavioural specification for resource-safe EXEC once
> the daemon path is honest — do not conflate the `C:Echo` plumbing proof with
> Shell-internal Echo compatibility.

## 1. Exact command

```text
Echo ATEST_ORACLE_OK
```

No quotes (argument has no spaces), no `NOLINE`, no `TO`, no redirection, no
wildcards, no multi-command line.

**Admitted absolute invoke (Shell-route / bounded capture):** `C:Echo ATEST_ORACLE_OK`.
Same utility and argument as the locked command; absolute path is required for
lock-safe staging and matches the demonstrated ApolloOS capture path. It is
**not** a different oracle or assertion.

## 2. Independent expected behaviour

| Dimension | Expected value | Source (independent of ATestFramework observation) |
| --- | --- | --- |
| Return code | `0` (success / no-error class) | AmigaOS Manual — AmigaDOS script return codes: `0` = command succeeded ([AmigaOS Documentation Wiki — Using Scripts](https://wiki.amigaos.net/wiki/AmigaOS_Manual:_AmigaDOS_Using_Scripts)) |
| Captured stdout (normalised) | Exactly one line equal to `ATEST_ORACLE_OK` | AmigaOS / ApolloOS command reference: `ECHO` writes the specified string to the current output; interactive examples show the string alone on the next line ([Apollo aosref — ECHO](https://www.apollo-computer.com/aosref/echo.html); AmigaOS 3.9 DOS manual `ECHO` examples) |

ApolloKnowledgeBase currently has **no** Echo entry; this oracle is **not** an
AKB measured fact. It is established from the authoritative AmigaDOS /
ApolloOS command references above and is independent of prior
`amiga_list` / baseline / screen_text observations.

## 3. Output normalisation and assertion rules

Host-side normalisation **before** equality:

1. Decode capture as Latin-1 (AmiGent text path).
2. Strip a single trailing CR, LF, or CRLF only (documented line-ending
   normalisation). Do **not** strip leading whitespace or internal newlines.
3. After that strip, the entire capture must equal the byte/string
   `ATEST_ORACLE_OK` — **exact equality**, not substring / contains.

Fail closed if any of:

| Failure mode | Why |
| --- | --- |
| `rc != 0` | Success class not met |
| Normalised stdout ≠ `ATEST_ORACLE_OK` | Wrong or noisy output |
| Normalised stdout equals `Echo ATEST_ORACLE_OK` | Command-transcript / `SET ECHO` style echo of the line — not the Echo utility’s payload |
| Capture contains provider markers (`AMIGENT_`, `ERROR_`, stack dumps, etc.) as the whole normalised body | Provider diagnostic must not satisfy the oracle |
| Multiple lines remain after trailing line-ending strip | Ambient noise / unexpected banner |

Exact equality prevents “contains token somewhere in a diagnostic dump” passes.

## 4. Execution context (do not over-claim)

AmiGent synchronous EXEC runs the line via `SystemTags` with
`SYS_Input = NIL:` and `SYS_Output = <capture FileHandle>` (see AmiGent
`amigentd` runner). That is **not** an interactive Shell CLI session:

- No claim of interactive prompt behaviour, Shell local variables, or
  Workbench-launched CLI coverage.
- The oracle asserts AmigaDOS `Echo` **payload and return code under
  SystemTags-redirected output**, which is the path ATestFramework would use
  once resource-safe EXEC admission exists.
- `workbench` / CLI-without-Workbench environment discrimination remains a
  separate concern; this oracle does not establish environment class.

## 5. Relationship to Area C

The locked oracle is the behavioural specification. A **separately confined**
Shell-route + redirected capture path may exercise it without claiming general
EXEC readiness or `resource_safe_ready`. Classic / general physical EXEC stays
blocked until C-REQ-3 is honestly satisfied for resource-safe admission. No
general EXEC exception is authorised.
