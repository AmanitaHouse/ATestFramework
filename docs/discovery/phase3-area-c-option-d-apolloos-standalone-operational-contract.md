# ApolloOS R10 — physical standalone operational contract (unissued)

> **Unissued.** No physical contact, operational mint, deployment, AmiGent EXEC,
> daemon replacement, persistent S: marker, unrestricted MCP, or Area C merge
> until explicit operator approval of this contract digest.
> `resource_safe_ready()` remains **false**. AmiGent PRs #32/#33 stay **draft**.
> Daemon feature development remains **frozen** (R99: capture `signal_die` sync
> + standalone harness only; no amigentd feature work).

## 1. Source revision and build

| Item | Binding |
| --- | --- |
| Repository | AmanitaHouse/amigent (`spike/creq3-option-d-bounded-fh`) |
| Source revision | `a5a002b816421ae74c437ac0cd745fa21dab4fc9` |
| Issued AmiGent tip | `a5a002b816421ae74c437ac0cd745fa21dab4fc9` |
| Build flags | `-O2 -m68020 -noixemul -Wall -s` (m68k-amigaos-gcc) |
| Sources | `tests/native/amiga/bounded_output_physical_standalone_harness.c`, `tests/native/amiga/bounded_flood_writer.c`, `src/native/amiga/daemon/bounded_output_capture.h`, `bounded_output_fh.h` |

## 2. Binary digests (tip-bound)

| Binary | SHA-256 | Size |
| --- | --- | --- |
| `bounded_output_physical_standalone_harness` | `78496be6b19d31738dfa6effc9f214910a75c27a9e7be58aafffbeb3ef9cf507` | 18408 |
| `bounded_flood_writer` | `823f88e43e4d0ec115817fda0504a8557ef3486c587413417c8678860b0755f7` | 2072 |

## 3. Registered physical target

| Item | Binding |
| --- | --- |
| Framework target | `apollo-v4-sa-phys-1` |
| Machine selector | `V4SA` |
| AmiGent roster id | `amiga-38581fb312185f6b85f1ab249458af36` |
| Disposition prerequisite | target `CLEAN` / admissible before any session |
| Network / MCP / AmiGent EXEC | **not** used for this standalone experiment |
| Persistent target writes | **none** (no `C:` copies, no `S:` marker, no SYS:/HD install) |

## 4. Physical staging plan (volatile / read-only only)

### 4.1 Host-held tip artefacts (operator verifies before transfer)

On the operator host, retain exactly:

- `bounded_output_physical_standalone_harness` — SHA-256 `78496be6b19d31738dfa6effc9f214910a75c27a9e7be58aafffbeb3ef9cf507`, size 18408
- `bounded_flood_writer` — SHA-256 `823f88e43e4d0ec115817fda0504a8557ef3486c587413417c8678860b0755f7`, size 2072
- Manifest file `sa-approved` with **exact** contents (LF, no BOM):

```
harness 78496be6b19d31738dfa6effc9f214910a75c27a9e7be58aafffbeb3ef9cf507 18408
writer 823f88e43e4d0ec115817fda0504a8557ef3486c587413417c8678860b0755f7 2072
```

### 4.2 Transfer method

1. Prepare a **session removable read-only medium** (operator-labelled; removed after the session) holding the three artefacts above.
2. On `apollo-v4-sa-phys-1`, present that medium as an existing read-only volume (not `C:`).
3. Create the volatile load directory with AmigaDOS **`C:MakeDir`** (not `MakDir`):

```
C:MakeDir RAM:atest-apollo-load
```

4. Copy **only** into the volatile load directory (RAM: — reboot-volatile):

```
Copy <RO-VOL>:bounded_output_physical_standalone_harness RAM:atest-apollo-load/bounded_output_physical_standalone_harness
Copy <RO-VOL>:bounded_flood_writer RAM:atest-apollo-load/bounded_flood_writer
Copy <RO-VOL>:sa-approved RAM:atest-apollo-load/sa-approved
```

5. Remove or unmount the removable medium before invocation if the operator requires no attached RO volume during the run (artefacts remain in RAM:).

### 4.3 Authorised paths after transfer

| Role | Exact path |
| --- | --- |
| SELF | `RAM:atest-apollo-load/bounded_output_physical_standalone_harness` |
| WRITER source | `RAM:atest-apollo-load/bounded_flood_writer` |
| APPROVED manifest | `RAM:atest-apollo-load/sa-approved` |
| Exclusive harness namespace | `RAM:atest-apollo-standalone/` (created by harness; refuse if pre-existing) |
| Staged writer | `RAM:atest-apollo-standalone/bounded_flood_writer` |
| Materialise | `RAM:atest-apollo-standalone/mat-out` |

### 4.4 Staging ownership

| Object | Owner | Cleanup duty |
| --- | --- | --- |
| `RAM:atest-apollo-load/` and its three artefacts | **Operator** | Delete after success, or reboot |
| `RAM:atest-apollo-standalone/` subtree | **Harness** (on successful create) | Harness owned-only delete + namespace absence check |
| Live uncertain capture/handler | **Retained** | **No** ordinary cleanup; reboot |

### 4.5 Staged binary verification (harness)

Before cases, harness:

1. Refuses any `C:` SELF/WRITER/APPROVED path
2. Reads `sa-approved`; verifies SELF and WRITER size + SHA-256
3. Stages writer into exclusive namespace bound to exact approved length; ownership on `MODE_NEWFILE`; reject read errors / short / long

### 4.6 Invocation (one process)

```
cd RAM:atest-apollo-load
bounded_output_physical_standalone_harness ATTEST_RAM
```

Defaults bind SELF/WRITER/APPROVED to the §4.3 paths. Optional overrides allowed only to other volatile/read-only absolute paths (still never `C:`).

### 4.7 Session attestation

- **ATTEST_RAM** on the command line when RAM: Handler BSTR is cleared
- **No** `S:amigent.ram-volatile` or other persistent marker for this experiment
- Operator approval response (§14) attests this session to this contract digest

## 5. Echo command

| Item | Binding |
| --- | --- |
| Command | `C:Echo ATEST_ORACLE_OK` |
| Availability | `Lock(C:Echo)` before Echo case; missing → **STOP: command unavailable** |
| Oracle | `rc == 0` **and** normalised captured bytes exactly `ATEST_ORACLE_OK` (15 bytes) |
| Ceiling | **32** bytes |
| Exact lengths | limit **32**; span **6**; flood **64** |

## 6. Numerical resource reserve

Printed as `reserve need=`. Rehearsal observed **312832** bytes.

Session **must not start** if `AvailMem(MEMF_LARGEST) < need`.

## 7. Finite case sequence (fail-fast; no automatic retries)

1. `reserve_owned`
2. `collision_refusal_probe`
3. `exact_limit_and_span` — always teardown after create; retain if uncertain
4. `finalize_materialise_echo`
5. `flood_sticky_overflow`

Handler shutdown: Forbid-synced die latch + Signal **before** Permit; uncertain retain preserved; ordinary owned cleanup **skipped** on lifetime uncertainty.

## 8. Session bound

| Item | Binding |
| --- | --- |
| Invocations | **One** harness process |
| Wall-clock | **≤ 10 minutes** stop/escalation boundary (not a hung-process termination guarantee) |

## 9. Termination and cleanup evidence

- `ALL PASS` only if cases passed **and** harness namespace absent after owned cleanup
- Lifetime uncertainty → `UNCERTAIN-HALT` / skip ordinary cleanup / ownership printed / **reboot**
- Cleanup failure → ownership retained; never `ALL PASS`
- Operator deletes `RAM:atest-apollo-load/` after success (or reboot)

## 10. Operator recovery

| Condition | Action |
| --- | --- |
| Success + harness cleanup ok | Delete operator load dir (or reboot) |
| FAIL-STOP; cleanup ok | Same |
| CLEANUP-FAIL / ownership retained | Owned RAM objects only if safe; else reboot |
| UNCERTAIN-HALT / live handler | **Do not** FreeSignal/FreeVec/Abort. **Reboot**. |
| 10-minute escalation | Power-cycle; no manual resource freeing |

## 11. Disposition

| Gate | Status |
| --- | --- |
| Physical EXEC | blocked until explicit approval of this contract |
| resource_safe_ready | false |
| AmiGent #32/#33 | draft |
| Daemon replacement | frozen / out of scope |
| Area C merge | blocked |

## 12. Focused disposable regression (not physical)

Private WinUAE disposable used **only** to regress harness behaviour with the same volatile load layout (`C:MakeDir RAM:atest-apollo-load` + Copy + `cd` invoke). Not a substitute for physical authorisation. Prior accepted R97/R98 native evidence retained; integrated daemon matrix not repeated.

| Exercise | Result |
| --- | --- |
| Successful completion | `ALL PASS`; digests verified; cleanup ok |
| Ordinary existing namespace | `FAIL-STOP: staging namespace collision (exists)` |
| Assertion-failure teardown | teardown complete + cleanup ok |
| Cleanup failure | ownership retained; **no** `ALL PASS` |
| `C:` staging refusal | `FAIL-STOP: C: staging/source refused` |

### Pass1 stdout

```
physical_standalone_harness tip-bound R99
dos.library 40.3  echo_ceiling=32 flood_ceiling=64
RAM: cleared Handler path; ATTEST_RAM session attestation accepted
reserve need=312832 largest=7983440
verified SELF size=18408 sha=78496be6b19d31738dfa6effc9f214910a75c27a9e7be58aafffbeb3ef9cf507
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
physical_standalone_harness tip-bound R99
dos.library 40.3  echo_ceiling=32 flood_ceiling=64
RAM: cleared Handler path; ATTEST_RAM session attestation accepted
reserve need=312832 largest=7983440
verified SELF size=18408 sha=78496be6b19d31738dfa6effc9f214910a75c27a9e7be58aafffbeb3ef9cf507
verified WRITER size=2072 sha=823f88e43e4d0ec115817fda0504a8557ef3486c587413417c8678860b0755f7
FAIL-STOP: staging namespace collision (exists)
```

### Assertion teardown

```
physical_standalone_harness tip-bound R99
dos.library 40.3  echo_ceiling=32 flood_ceiling=64
RAM: cleared Handler path; ATTEST_RAM session attestation accepted
reserve need=312832 largest=7983440
verified SELF size=18408 sha=78496be6b19d31738dfa6effc9f214910a75c27a9e7be58aafffbeb3ef9cf507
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
1 FAIL (halt=1 cleanup_ok=1 uncertain=0 owned ns=0 mat=0 writer=0)
```

### Cleanup failure

```
physical_standalone_harness tip-bound R99
dos.library 40.3  echo_ceiling=32 flood_ceiling=64
RAM: cleared Handler path; ATTEST_RAM session attestation accepted
reserve need=312832 largest=7983440
verified SELF size=18408 sha=78496be6b19d31738dfa6effc9f214910a75c27a9e7be58aafffbeb3ef9cf507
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
1 FAIL (halt=1 cleanup_ok=0 uncertain=0 owned ns=1 mat=1 writer=1)
```

### Staging refusal

```
physical_standalone_harness tip-bound R99
dos.library 40.3  echo_ceiling=32 flood_ceiling=64
RAM: cleared Handler path; ATTEST_RAM session attestation accepted
reserve need=312832 largest=7983440
FAIL-STOP: C: staging/source refused (no persistent writes)
```

## 13. Approval digest calculation (unambiguous)

**Preimage:** complete UTF-8 bytes of this operational contract file
(`docs/discovery/phase3-area-c-option-d-apolloos-standalone-operational-contract.md`),
including physical staging, recovery, cleanup, digests and rehearsal — **not**
the short proposal summary alone.

**Zero-mask rule:** replace the 64 hex digits in the `contract_sha256 (zero-masked)`
field below with sixty-four ASCII `0` characters, then SHA-256 the resulting
bytes (LF newlines, no BOM). The digest must equal the recorded value.

**Host verify:**

```
python3 -c "from pathlib import Path; import hashlib,re; t=Path('docs/discovery/phase3-area-c-option-d-apolloos-standalone-operational-contract.md').read_text(encoding='utf-8'); t2=re.sub(r'(contract_sha256 \(zero-masked\):\s*`)[0-9a-f]{64}(`)', r'\\g<1>'+('0'*64)+r'\\g<2>', t, count=1); print(hashlib.sha256(t2.encode()).hexdigest())"
```

contract_sha256 (zero-masked): `06a26c3094d9950b4b2a0a340f3baea612b128666d06e45b5f813642bdab08cf`

## 14. Operator approval response (template)

```
APPROVED: ApolloOS R10 physical standalone operational contract
contract_sha256: <value from section 13>
source_revision: a5a002b816421ae74c437ac0cd745fa21dab4fc9
binary_harness_sha256: 78496be6b19d31738dfa6effc9f214910a75c27a9e7be58aafffbeb3ef9cf507
binary_writer_sha256: 823f88e43e4d0ec115817fda0504a8557ef3486c587413417c8678860b0755f7
framework_target: apollo-v4-sa-phys-1
load: RAM:atest-apollo-load/
namespace: RAM:atest-apollo-standalone/
staging: operator RO medium → C:MakeDir + Copy into RAM:atest-apollo-load only (not C:)
attest: ATTEST_RAM session-only; this approval binds the session
operator: <name>
date: <ISO-8601>
```
