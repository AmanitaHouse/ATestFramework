# Stage 2 — Operator Preflight Worksheet (practical)

> **Status:** Concise worksheet derived from O1–O11. **Do not execute physical commands yet.** Cursor prepares host evidence layout; the operator performs only indispensable physical observations when separately scheduled.
>
> Related: [`physical-stage2-operator-preflight-instructions.md`](physical-stage2-operator-preflight-instructions.md), [`stage-2-operator-assisted-procedure.md`](stage-2-operator-assisted-procedure.md), [`physical-stage2-readiness.md`](physical-stage2-readiness.md), ADR-0011.

## Who does what

| Actor | Does |
| --- | --- |
| Cursor / host | Evidence dirs under authoritative disposition root; runtime inventory; binding draft; TLS pin file presence; repo/CI admin |
| Operator | Console observations and decisions listed below |

## Indispensable operator checks (block admission if missing)

| # | Check | Record |
| --- | --- | --- |
| O2 | Environment class | Workbench / CLI-without-WB / uncertain: ________ |
| O3 | OS / machine strings | ________ |
| O7 | Memory (`Avail` etc.) + **reserve judgement** adequate for one baseline? | figures: ________ ; reserve: yes/no |
| O8 | Responsiveness + `RAM:` usable | responsive: yes/no ; RAM: yes/no |
| O9 | Physical recovery available | console/power/observe: ________ |
| O10 | Confirm binding (roster ≠ hardware id; explicit endpoint) | confirmed: yes/no |
| — | No other AmiGent clients will use this target during the session | confirmed: yes/no |

## May remain unavailable (baseline-only; EXEC stays blocked)

| # | Field | Value or `unavailable` |
| --- | --- | --- |
| O4 | Live `T:` / Assign | ________ |
| O5 | Daemon path/flags/revision | ________ |
| O8 | Volume free-space detail | ________ |

## Host (Cursor) completes

- [ ] Dedicated `f3990b6` candidate path recorded (≠ production 1.4.0)
- [ ] `AMIGENT_TESTING` / `READ_ONLY` / `REQUIRE_TLS` intended
- [ ] Authoritative disposition store inspected (admissible)
- [ ] TLS pin file present for selected identity
- [ ] Session id + evidence path under authoritative root

## Limits (when a session is later authorised — ADR-0011)

Provider lifetime **120 s**; combined baseline operation **60 s** (includes connection + TLS handshake). Independent 10 s / 15 s TCP/TLS deadlines withdrawn for the initial supervised session. No automatic retry.

## Not this worksheet

Physical MCP contact, EXEC, production upgrades, or minting real physical authorisation.
