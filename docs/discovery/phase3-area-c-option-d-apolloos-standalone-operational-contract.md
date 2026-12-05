# ApolloOS R10 — physical standalone operational contract (unissued)

> **Unissued.** No physical contact, operational mint, deployment, AmiGent EXEC,
> daemon replacement, persistent S: marker, unrestricted MCP, or Area C merge.
> `resource_safe_ready()` remains **false**. AmiGent PRs #32/#33 stay **draft**.
> Daemon feature development remains **frozen** (R98: capture `signal_die` sync
> + standalone harness only; no amigentd feature work).

## 1. Source revision and build

| Item | Binding |
| --- | --- |
| Repository | AmanitaHouse/amigent (`spike/creq3-option-d-bounded-fh`) |
| Source revision | `1b56403427124ee8e8bfb59da3dc4dca061b2190` |
| Issued AmiGent tip | `1b56403427124ee8e8bfb59da3dc4dca061b2190` |
| Build flags | `-O2 -m68020 -noixemul -Wall -s` (m68k-amigaos-gcc) |
| Sources | `tests/native/amiga/bounded_output_physical_standalone_harness.c`, `tests/native/amiga/bounded_flood_writer.c`, `src/native/amiga/daemon/bounded_output_capture.h`, `bounded_output_fh.h` |

## 2. Binary digests (tip-bound)

| Binary | SHA-256 | Size |
| --- | --- | --- |
| `bounded_output_physical_standalone_harness` | `4418fa972c12441c2237287cc5e20c23005f3c81410494f55d5002e65749eab2` | 18124 |
| `bounded_flood_writer` | `823f88e43e4d0ec115817fda0504a8557ef3486c587413417c8678860b0755f7` | 2072 |

## 3. RAM namespace, staging, invocation

| Item | Binding |
| --- | --- |
| Namespace | `RAM:atest-apollo-standalone/` (exclusive; ordinary invoke **FAIL-STOP** if pre-existing) |
| Materialise | `RAM:atest-apollo-standalone/mat-out` |
| Flood writer (staged) | absolute `RAM:atest-apollo-standalone/bounded_flood_writer` |
| Load volume | Existing volatile or read-only source — **not** `C:` |
| SELF | absolute path to tip harness on that load volume |
| WRITER source | absolute path to tip writer on that load volume |
| APPROVED | sibling `sa-approved.digests` with lines `harness <sha256> <size>` and `writer <sha256> <size>` |
| Disposable binding | `SELF=DH1:Harness/bounded_output_physical_standalone_harness` `WRITER=DH1:Harness/bounded_flood_writer` `APPROVED=DH1:Harness/sa-approved.digests` |
| Staging method | Verify SELF+WRITER digests/sizes against APPROVED; stage writer **only** into exclusive RAM namespace; copy bound to exact approved length; ownership on `MODE_NEWFILE`; reject read errors / short / long |
| Persistent writes | **None** (no `C:` copies; no `S:` marker; RAM only + host-held stdout log) |
| Invocation | `DH1:Harness/bounded_output_physical_standalone_harness ATTEST_RAM SELF=DH1:Harness/bounded_output_physical_standalone_harness WRITER=DH1:Harness/bounded_flood_writer APPROVED=DH1:Harness/sa-approved.digests` |
| Attestation | **ATTEST_RAM** session argument only when Handler BSTR is cleared — **no** `S:amigent.ram-volatile` |

## 4. Echo command

| Item | Binding |
| --- | --- |
| Command | `C:Echo ATEST_ORACLE_OK` |
| Availability | `Lock(C:Echo)` before Echo case; missing → **STOP: command unavailable** |
| Oracle | `rc == 0` **and** normalised captured bytes exactly `ATEST_ORACLE_OK` (15 bytes) |
| Ceiling | **32** bytes (`ECHO_CEILING`) |
| Exact lengths | limit accepted **32**; span accepted **6**; flood accepted **64** |
| Flood | absolute staged writer only; sticky trip ≠ child rc |

## 5. Numerical resource reserve

Printed as `reserve need=` before cases. Rehearsal observed **312832** bytes.

Composition: `amigent_bound_budget_bytes(32)` + `amigent_bound_budget_bytes(64)` + `AMIGENT_BOUND_SAFETY_MARGIN` + 64KiB staging band + 8KiB uncertainty retain band.

Session **must not start** if `AvailMem(MEMF_LARGEST) < need`.

## 6. Finite case sequence (one invocation, fail-fast)

1. `reserve_owned`
2. `collision_refusal_probe` (second CreateDir on owned ns)
3. `exact_limit_and_span` — always safe teardown after capture create; retain if uncertain
4. `finalize_materialise_echo` — rc==0 + oracle + materialise Close/bytes
5. `flood_sticky_overflow` — absolute staged writer; length 64

After any FAIL-STOP or UNCERTAIN-HALT: **no further cases**. No automatic retries.

## 7. Session bound

| Item | Binding |
| --- | --- |
| Invocations | **One** harness process |
| Wall-clock | **≤ 10 minutes** stop/escalation boundary (not a hung-process termination guarantee) |
| Timeout | Operator stops at 10 minutes; treat as escalation; do not assume process death |

## 8. Termination evidence

- Stdout: `ALL PASS` **only** if all cases passed **and** owned cleanup verified namespace absent
- Otherwise: `FAIL-STOP` / `UNCERTAIN-HALT` / `CLEANUP-FAIL` with ownership flags retained
- Workbench/CLI returned; no amigentd left running
- Host retains stdout log off-target

## 9. Cleanup verification

On success path: delete owned `mat-out`, staged writer, namespace; verify `Lock(NS_ROOT)` fails; print `cleanup ok: namespace absent`.

On delete failure: preserve ownership flags; print ownership retained; **never** print `ALL PASS`.

On UNCERTAIN-HALT with live handler: do not FreeSignal/FreeVec/Abort the handler.

## 10. Operator recovery (safe conditions)

| Condition | Action |
| --- | --- |
| Success + cleanup ok | None |
| FAIL-STOP before uncertainty, cleanup ok | None |
| CLEANUP-FAIL / ownership retained | Remove only owned RAM objects listed in the ownership line if safe; else reboot |
| UNCERTAIN-HALT / live uncertain handler | **Do not** FreeSignal, FreeVec, or Abort the handler. **Reboot / power-cycle**. Re-check namespace absent before any retry |
| 10-minute escalation with possible hang | Power-cycle; same as uncertain — no manual signal/resource freeing |

## 11. Disposition

| Gate | Status |
| --- | --- |
| Physical EXEC | blocked |
| resource_safe_ready | false |
| AmiGent #32/#33 | draft |
| Daemon replacement | out of scope / frozen |
| Area C merge | blocked |

## 12. Focused disposable rehearsal (not physical)

Private WinUAE disposable (AmigaOS 3.1). Not a substitute for physical authorisation.

| Exercise | Result |
| --- | --- |
| Successful completion | `ALL PASS`; verified digests; cleanup ok |
| Ordinary invoke vs existing namespace | `FAIL-STOP: staging namespace collision (exists)` |
| Assertion-failure teardown | `forced assertion` + `capture teardown complete` + cleanup ok |
| Cleanup failure | `FORCE_CLEANUP_FAIL` / `CLEANUP-FAIL`; ownership retained; **no** `ALL PASS` |
| C: staging refusal | `FAIL-STOP: C: staging/source refused (no persistent writes)` |

### Pass1 stdout

```
physical_standalone_harness tip-bound R98
dos.library 40.3  echo_ceiling=32 flood_ceiling=64
RAM: cleared Handler path; ATTEST_RAM session attestation accepted
reserve need=312832 largest=8059040
verified SELF size=18124 sha=4418fa972c12441c2237287cc5e20c23005f3c81410494f55d5002e65749eab2
verified WRITER size=2072 sha=823f88e43e4d0ec115817fda0504a8557ef3486c587413417c8678860b0755f7
owned namespace RAM:atest-apollo-standalone
staged writer absolute path RAM:atest-apollo-standalone/bounded_flood_writer len=2072
CASE reserve_owned
CASE collision_refusal_probe
CASE exact_limit_and_span
capture teardown complete
capture teardown complete
CASE finalize_materialise_echo
  echo rc=0
capture teardown complete
CASE flood_sticky_overflow
  flood rc=10 (not equated to trip)
capture teardown complete
cleanup ok: namespace absent
ALL PASS
```

### Collision (ordinary)

```
physical_standalone_harness tip-bound R98
dos.library 40.3  echo_ceiling=32 flood_ceiling=64
RAM: cleared Handler path; ATTEST_RAM session attestation accepted
reserve need=312832 largest=8059040
verified SELF size=18124 sha=4418fa972c12441c2237287cc5e20c23005f3c81410494f55d5002e65749eab2
verified WRITER size=2072 sha=823f88e43e4d0ec115817fda0504a8557ef3486c587413417c8678860b0755f7
FAIL-STOP: staging namespace collision (exists)
```

### Assertion teardown

```
physical_standalone_harness tip-bound R98
dos.library 40.3  echo_ceiling=32 flood_ceiling=64
RAM: cleared Handler path; ATTEST_RAM session attestation accepted
reserve need=312832 largest=8059040
verified SELF size=18124 sha=4418fa972c12441c2237287cc5e20c23005f3c81410494f55d5002e65749eab2
verified WRITER size=2072 sha=823f88e43e4d0ec115817fda0504a8557ef3486c587413417c8678860b0755f7
owned namespace RAM:atest-apollo-standalone
staged writer absolute path RAM:atest-apollo-standalone/bounded_flood_writer len=2072
CASE reserve_owned
CASE collision_refusal_probe
CASE exact_limit_and_span
FAIL-STOP: forced assertion after capture create
capture teardown complete
assertion-failure teardown done
cleanup ok: namespace absent
1 FAIL (halt=1 cleanup_ok=1 owned ns=0 mat=0 writer=0)
```

### Cleanup failure

```
physical_standalone_harness tip-bound R98
dos.library 40.3  echo_ceiling=32 flood_ceiling=64
RAM: cleared Handler path; ATTEST_RAM session attestation accepted
reserve need=312832 largest=8059040
verified SELF size=18124 sha=4418fa972c12441c2237287cc5e20c23005f3c81410494f55d5002e65749eab2
verified WRITER size=2072 sha=823f88e43e4d0ec115817fda0504a8557ef3486c587413417c8678860b0755f7
owned namespace RAM:atest-apollo-standalone
staged writer absolute path RAM:atest-apollo-standalone/bounded_flood_writer len=2072
CASE reserve_owned
CASE collision_refusal_probe
CASE exact_limit_and_span
capture teardown complete
capture teardown complete
CASE finalize_materialise_echo
  echo rc=0
capture teardown complete
CASE flood_sticky_overflow
  flood rc=10 (not equated to trip)
capture teardown complete
FORCE_CLEANUP_FAIL: preserving ownership; cleanup uncertain
CLEANUP-FAIL: ownership preserved for recovery
1 FAIL (halt=1 cleanup_ok=0 owned ns=1 mat=1 writer=1)
```

### Staging refusal

```
physical_standalone_harness tip-bound R98
dos.library 40.3  echo_ceiling=32 flood_ceiling=64
RAM: cleared Handler path; ATTEST_RAM session attestation accepted
reserve need=312832 largest=8059040
FAIL-STOP: C: staging/source refused (no persistent writes)
```

## 13. Approval digest calculation (unambiguous)

**Preimage:** the complete UTF-8 bytes of this operational contract file
(`docs/discovery/phase3-area-c-option-d-apolloos-standalone-operational-contract.md`),
including staging, recovery, cleanup, binary digests, reserve, invocation and
rehearsal — **not** the short proposal summary alone.

**Zero-mask rule:** replace the 64 hex digits inside the `contract_sha256` field
below with sixty-four ASCII `0` characters, then SHA-256 the resulting file bytes
(LF newlines, no BOM). The digest must equal the recorded value.

**Host verify:**

```
python3 -c "from pathlib import Path; import hashlib,re; t=Path('docs/discovery/phase3-area-c-option-d-apolloos-standalone-operational-contract.md').read_text(encoding='utf-8'); t2=re.sub(r'(contract_sha256 \(zero-masked\):\s*`)[0-9a-f]{64}(`)', r'\\g<1>'+('0'*64)+r'\\g<2>', t, count=1); print(hashlib.sha256(t2.encode()).hexdigest())"
```

contract_sha256 (zero-masked): `80ca68f94da82a80077ffef9e2f2f20e6a3875b9e43d0ce474288699c126ebd2`

## 14. Operator approval response (template)

```
APPROVED: ApolloOS R10 physical standalone operational contract
contract_sha256: <value from section 13>
source_revision: 1b56403427124ee8e8bfb59da3dc4dca061b2190
binary_harness_sha256: 4418fa972c12441c2237287cc5e20c23005f3c81410494f55d5002e65749eab2
binary_writer_sha256: 823f88e43e4d0ec115817fda0504a8557ef3486c587413417c8678860b0755f7
namespace: RAM:atest-apollo-standalone/
staging: SELF/WRITER/APPROVED on volatile or read-only load paths (not C:)
attest: ATTEST_RAM session-only
operator: <name>
date: <ISO-8601>
```
