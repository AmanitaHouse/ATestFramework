# `QUALIFICATION_MEASUREMENT_BOUNDARY_REVIEW`

> **Status:** **Completed.** Recommendation: **`PROFILE_UNCHANGED`**. No
> ADR-0015 profile amendment is ratified. The 64-byte tolerance is unchanged.
> The five-cycle stability requirement is unchanged. The unidentified-allocation
> classification is retained:
> `Owner unidentified; stability demonstrated where supported; legitimacy not established.`
>
> This review uses retained observations only. It does not combine those runs
> into a synthetic successful lifecycle.

## 1. Question

Does the current initialisation classification reliably separate Shell-route
retention from observation, preparation and settling effects?

The prescribed initialisation boundary remains `E1_observation_only` to
`Q1I_after`. P0 and K4 are not substitutes for that boundary.

## 2. Comparable retained boundaries

These runs record the same labels and the profile assessed E1 to `Q1I_after`.

| Record | P0 to E1 (Chip, Fast, total) | E1 to `Q1I_after` | `Q2C5_after` present | P0 to K4 |
| --- | --- | --- | --- | --- |
| Qualified Avail `29ae734d` on `qualified-3` | 0, 0, 0 | 1,040 / 320 / 1,360, profile `ACCEPT` | Yes. Fast is 24 bytes above `Q1I_after`; K4 returns to `Q1I_after` | 1,040 / 320 / 1,360 |
| R2 Sort qualification `c435eeb4` | 0, 0, 0 | 1,040 / 320 / 1,360, sealed `ACCEPT`, branch `reference_signature` | Yes. Same 24-byte Fast rise, returned by K4 | 1,040 / 320 / 1,360 |
| R3 Copy qualification `63ddfc2b` | 0, 0, 0 | 1,040 / 320 / 1,360, sealed `ACCEPT`, branch `reference_signature` | Yes. `Q2C3_after` Fast is 24 bytes above `Q1I_after`; `Q2C4_after`, `Q2C5_after` and K4 return to `Q1I_after` | 1,040 / 320 / 1,360 |
| ApolloExplorer qualification `053ba244` on `amigaos31-a4000-ae-1` | 0, 0, 0 | 1,040 / 296 / 1,336, profile `ACCEPT`, branch `reference_signature` | Yes. Five cycles, stability `STABLE`. `Q2C1_after` and `Q2C3_after` stay 24 bytes Fast above the signature; `Q2C2_after`, `Q2C4_after`, `Q2C5_after` and K4 equal it | 1,040 / 320 / 1,360. Qualified cleanup `ACCEPT` |
| Echo qualification `0277f5b2` | 0, 64, 64 | 1,040 / 232 / 1,272, profile `REJECT` | No | 1,040 / 320 / 1,360 |

The ApolloExplorer row is the cleanup qualification artefact
`art-reclamation_diagnostic-5f160692423234e1` from
`AmanitaHouse/ApolloExplorer` at
`atest/docs/evidence/ae-qualified-lifecycle-acceptance/artefacts/053ba244-fbf4-4d33-8442-f1af7444f3f2/`,
content SHA-256 `2dbfd9cad078ac480966da43974732334000a37f66b6f02db1974520ecf47b34`,
introduced by ApolloExplorer `8984903e7606c023b1e126ed63f9ed20372d15ab`.
Its plan is `Q-amigaos31-a4000-workbench-newshell`. The initialisation cold
reading is Chip `2,027,528`, Fast `7,528,872`, total `9,556,400`. After
initialisation the reading is Chip `2,026,488`, Fast `7,528,576`, total
`9,555,064`. Retained Chip `1,040`, Fast `296`, total `1,336` is 24 bytes Fast
and 24 bytes total away from the reference signature, inside the existing
64-byte tolerance, with `signature_reproducible` true. The final reading is
Chip `2,026,488`, Fast `7,528,552`, total `9,555,040`, so cold-to-cleanup
retention is Chip `1,040`, Fast `320`, total `1,360`. The independent
cold-start comparison remains `REJECT` because final memory did not return to
the cold reading. That is the same separation already recorded for the accepted
Avail qualification: cleanup `ACCEPT` does not mean the cold comparison passed.

This ApolloExplorer qualification is not application run `289d6efd`. That run
is the `ApolloExplorerSrv` reclamation failure, baseline `9,468,088`, final
`9,258,360`, delta `209,728`, and it is not an ADR-0015 NewShell initialisation
interval.

On the Avail, Sort and Copy records, E1 equals P0 and `P1_settling#2` does not
move Fast. Their exact post-initialisation reading is Chip `2,026,488`, Fast
`7,528,552`, total `9,555,040`. Each sealed assessment keeps the
unidentified-allocation classification. The ApolloExplorer qualification uses
the same cold reading and the same final retention, with the 24-byte Fast
difference at the initialisation boundary rather than an exact `320`.

The Echo run is the same label set with a different E1 reading. Its profile
cold for initialisation is the E1 reading, Chip `2,027,528`, Fast `7,528,808`,
total `9,556,336`. `Q1I_after` is Chip `2,026,488`, Fast `7,528,576`, total
`9,555,064`. Offline `assess_initialisation` on those two readings reproduces
`REJECT`, retained Chip `1,040`, Fast `232`, total `1,272`, and the existing
reason that the retention matches neither the reference signature nor zero
retention.

## 3. Records that are not the same boundary

| Record | What is established | Why it is not an initialisation-boundary peer |
| --- | --- | --- |
| Reclamation diagnosis `c16114d2` | P0 to E1 is 392 bytes Fast. P0 to K4 is 1,040 / 320 / 1,360. `Q1I_after` is absent | Diagnostic route, not a completed `Q1I` measurement |
| Execution-environment qualification `048cb735` | Same P0 to E1 and P0 to K4 figures. `Q1I_after` is absent | Same limitation |
| Qualified Avail acceptance `d843fcbc` | The raw `Q1I_after` label retains Chip `1,040`, Fast `296`, total `1,336` from E1. The earlier offline reanalysis in [`qualified-application-lifecycle-acceptance.md`](qualified-application-lifecycle-acceptance.md) separated a workspace boundary and reported an equivalent-state E1 to `Q1I_after` of exactly 1,040 / 320 / 1,360 | That reanalysis is already recorded. This review does not replace the raw label with P0 or K4 |
| ApolloExplorer application `289d6efd` | Baseline `9,468,088`, final `9,258,360`, delta `209,728`, target tainted | Application reclamation failure. Distinct from qualification `053ba244` |

## 4. The Echo intervals, as arithmetic only

Free memory falls by the earlier reading minus the later reading.

| Interval | Chip | Fast | Total | Where it is visible |
| --- | ---: | ---: | ---: | --- |
| P0 to `P1_settling#1` | 0 | 0 | 0 | Light sample, no change |
| `P1_settling#1` to `P1_settling#2` | 0 | 64 | 64 | Held through E1 |
| E1 to `Q1I_after` | 1,040 | 232 | 1,272 | Prescribed initialisation boundary |
| `Q1I_after` to K4 | 0 | 24 | 24 | After the plan had already halted |
| P0 to K4 | 1,040 | 320 | 1,360 | Equals the reference signature |

`64 + 232 + 24 = 320` Fast, and `64 + 1,272 + 24 = 1,360` total. That identity
does not move the prescribed boundary and does not name an owner.

Inside the Q1I route the screen-link sample drops Fast by `82,072` and the
following settle sample restores `82,072` before `Q1I_after`. Chip falls by
`1,040` during that route and remains at K4. The later parent-release sample
drops Fast by `82,096`, and K4 restores `82,072`, leaving the 24-byte Fast
difference. These are measured sample deltas. They are not an identification
of the 64-byte pre-E1 change or the 24-byte K4 residual as screen-link memory,
a task, a port, a window, a CLI slot or a filesystem object.

The Q1I framework-resource row for the Echo run records zero retained
framework files, directories, tasks, ports, CLI slots and windows. Cycles 2
to 6 are incomplete because those cycles were not run. The accepted Avail
qualification also records zero retained counts for those six fields at its
cycles while its memory signature is exactly 1,040 / 320 / 1,360. A zero count
therefore does not explain either retention figure.

The 24-byte Fast difference between `Q1I_after` and `Q2C5_after` on the
accepted Avail and Sort records is inside a passing five-cycle stability
window and is gone at K4. Copy's `Q2C5_after` and K4 equal `Q1I_after`. Copy
does show a transient 24-byte Fast rise at `Q2C3_after` (`7,528,576` against
the initialised `7,528,552`); `Q2C4_after` returns to the initialised reading.
The Echo 24-byte difference is between `Q1I_after` and K4, with no cycle
readings. The equal magnitude is not evidence that the allocations are the same.

The ApolloExplorer 24-byte difference is the initialisation retention itself:
Fast `296` rather than `320`, total `1,336` rather than `1,360`. The existing
tolerance accepts it. The Echo discrepancy from the same signature is 88 bytes
Fast and 88 bytes total (`232` and `1,272`). These observations support
retaining the current profile. They do not identify allocation ownership and
they do not justify accepting the Echo discrepancy.

## 5. Profile behaviour that this review leaves in place

`assess_initialisation` still compares the E1 to `Q1I_after` retention with the
reference signature and with zero retention. The recorded flag
`reference_signature_is_reclaim_allowance` is false. The comparator also treats
a field as reproducible when it is within the existing 64-byte tolerance.
The Echo Fast difference from the signature is 88 bytes, so the rejection
stands under an exact comparison and under that tolerance. The ApolloExplorer
24-byte difference is inside that same tolerance and was accepted as
`reference_signature`. This review does not widen the tolerance, does not
remove it, does not add `1,272` as another accepted signature, and does not
treat the ApolloExplorer 24-byte variation as a new signature.

The cold-start comparison on the accepted Avail qualification, the
ApolloExplorer qualification and the Echo run is `REJECT` when P0 to K4 is
1,040 / 320 / 1,360, because that comparison asks whether final memory returned
to the cold reading. It is independent of the initialisation verdict. On Avail
and ApolloExplorer the profile verdict is still `ACCEPT`. On Echo the profile
verdict is `REJECT` because the initialisation boundary did not match.

## 6. Diagnostic correction

The previous cleanup text, `fresh post-cleanup memory observation is missing`,
was emitted both when `K4_final_observation` was absent and when the last
required qualification-cycle reading was absent. The Echo run has K4 and does
not have `Q2C5_after`.

The assessment now records those conditions separately:

- `fresh post-cleanup memory observation is missing` only when K4 is absent.
- `final qualification-cycle comparison reading is absent` only when the last
  required cycle reading is absent.

Either condition still fails the cleanup verdict. A 200-byte Fast shortfall
between the last cycle and K4 still fails because the residual exceeds 64
bytes. The original Echo runner result, profile verdict, artefacts and
`TAINTED` disposition are not rewritten.

## 7. Recommended next decision

Keep the current qualification profile. The recommendation is
`PROFILE_UNCHANGED`. The E1 to `Q1I_after` rule rejected the Echo reading for
the boundary it is defined to judge. The same rule accepted the Avail, Sort
and Copy qualifications whose E1 reading equalled P0, and the ApolloExplorer
qualification `053ba244`, whose 24-byte Fast variation remained inside the
existing tolerance.

Do not amend measurement sequencing in this objective. The 64-byte
pre-initialisation change and the 24-byte K4 residual are described, and their
owners are not established. Subtracting either figure, or moving the boundary
to P0 or K4, would treat an unidentified interval as an allowance.

Further controlled diagnostic evidence would be required before any profile
amendment. That evidence is not authorised here. Qualification as a class is
not blocked: the equivalent-boundary acceptances remain valid. The Echo
pattern remains a correct rejection, and `amigaos31-a4000-echo-1` remains
`TAINTED`.

No emulator launch, live validation, replacement target, physical contact or
release publication is proposed.
