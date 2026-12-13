# Native Shell interactive return-code diagnostic

> **Status:** closed on 2026-12-13. One Commodore AmigaOS 3.1 disposable
> session observed the bytes of decimal 7. That observation is only this
> command pair on this target. It is not an arbitrary return-code result,
> not ApolloOS behaviour, not application acceptance, and not ADR-0015
> qualification. Reclamation remains `CLEANUP_FAILED`. The target remains
> `TAINTED`. The one-target budget is exhausted. Independent review
> accepted this observation.

## Question

Whether a separate interactive Shell command can capture the numeric value
7 after `C:Execute` of an owned `Quit 7` script.

The admitted guest commands, with nothing between them, were:

```
C:Execute RAM:atest-shell-rc/quit7.script
Echo >RAM:atest-shell-rc/case7.rc $RC
```

The owned script bytes were `Quit 7` plus a newline (`5175697420370a`).
The read-back was the same bytes. `case7.rc` was absent before either
command: the staging listing contained only `quit7.script`.

## Execution identity

| Item | Value |
| --- | --- |
| Execution revision | `1bad1b84c2f14796a0220033baa3576e931c224c` |
| Tree | `30320e7444887d4164c1b6f20f39fcb0d97f54f4` |
| Package | `0.1.0rc4.dev0` |
| Wheel SHA-256 | `6c469c7d2d7f92f8a0407ee76ac6658d1099d188be877d4793bc47ffbc8583c4` |
| Machine | `amigaos31-a4000-shell-rc-interactive-1` |
| Endpoint | `127.0.0.1:16831` |
| Run | `479ad396-305b-4a05-a81b-cd66177bc6ef` |
| Session | `disposable-amigaos31-a4000-shell-rc-interactive-1-a0b61cf85e89` |
| WinUAE pid | 20296 |

The persisted capture artefact binds that run, session, machine and
objective. The managed-session record carries the same session id.

## What the Shell showed

The session opened one Shell, `AmigaShell` at (0, 0), 640 by 130. After
`C:Execute RAM:atest-shell-rc/quit7.script`, the same window showed that
command and a new empty `4.Ram Disk:>` prompt. The capture command was
typed only after that completion. The window then showed both commands and
an empty prompt again. The directory listing during the capture poll named
`case7.rc` and `quit7.script`.

The retrieved file bytes are `370a`, which is the character `7` and a
newline. SHA-256
`10159baf262b43a92d95db59dae1f72c645127301661e0a3ce4e38b295a97c58`.
The numeric interpretation is 7, status `observed`. The retrieval
provenance is `shell_route.get_bytes`.

On this AmigaOS 3.1 disposable, after `C:Execute` of this owned `Quit 7`
script returned to the same Shell, the next command
`Echo >RAM:atest-shell-rc/case7.rc $RC` wrote those bytes. This does not
establish any other numeric code, and it does not establish ApolloOS
behaviour.

`EndShell` then ran. The Shell window and the Shell task were absent.
Staging was listed absent. The screen-health observation was healthy.

## Reclamation

Cold Stage 3 free bytes were 9556400. The execution reading was 9554648.
The final cleanup reading was 9555040. The cold-to-cleanup difference is
1360 bytes, which exceeds the 64-byte tolerance. The execution-to-cleanup
difference is 392 bytes. The historical 1360-byte initialisation signature
was not subtracted. Numeric observation and reclamation stay separate:
functional `PASS` records only the admitted numeric assertion. Cleanup is
`CLEANUP_FAILED`. The authoritative disposition is `TAINTED`.

## Session and refusal

Managed teardown reported `verified` true. The process and its descendants
were gone, the endpoint was released, and no WinUAE process remained.

Before launch, an outside-session attempt (`blocked-8f9c3dfa-d2ed-430d-bdbd-a2d4d7befaf1`)
was refused because `ATEST_MANAGED_SESSION_RECORD` was unset. After the
target became `TAINTED`, a later attempt
(`blocked-84dede9c-5095-4960-8177-1b3ef7c720fe`) was refused before contact
because the authoritative disposition is `TAINTED`. That refusal is the
disposition gate, so it is not labelled as the managed-session gate. No
replacement session was started.

## Preservation

The original artefacts, registration, session record, provisioning manifest
and UAE configuration are under
`docs/discovery/fixtures/native-shell-interactive-return-code/`.
`host-amigent.key` is not included. The earlier tainted targets, their
evidence, the host admission anchor, published tags and release assets are
unchanged. ADR-0015 and ADR-0016 are unchanged. Pull Request #66 remains
preserved and unmerged.

Independent review accepted the observation above. The reviewed evidence
head is `ec023db3862a0b98e8517cb460cd6b37566cf13b`. The squash on `main` is
`2eff3474d2b4bb17bd00b5a656435c81d057ec5f`. Both trees are
`7e6b0925ce00d7688bf5cebac8a954ba76914e9b`. The feature branch is preserved
at the reviewed head.

No further disposable return-code diagnostic variation is authorised. The
Shell capture investigation is closed. Formal Sort is the next programme
objective. Phase 5 remains in progress. No physical Echo implementation and
no physical diagnostic is authorised.
