# Qualified application lifecycle acceptance fixtures

These fixtures package retained evidence for the offline measurement-boundary
investigation of run `d843fcbc-38b7-4c5a-b9c1-812990b6e29b`. They do not
reclassify the authentic live `REJECTED` outcome and do not claim that an
environment is now qualified.

## Normalisation and exclusions

- Absolute paths under the repository, AmiGent source, Amiga source,
  `Program Files`, `WindowsApps`, Local AppData and the user profile are
  replaced by stable angle-bracket placeholders.
- AmiGent keys, key paths, private key material, credentials, passwords,
  secrets and similarly named fields are excluded recursively.
- Machine IDs, run IDs, session IDs, endpoint ports, memory measurements,
  digests and dispositions are retained.
- Binary diagnostic artefacts are not copied. Their relevant memory timelines,
  equivalent-state measurements and ownership events are decoded into JSON.
- The two files at the fixture root are historical closeout artefacts and are
  retained byte-for-byte.

## Integrity

`MANIFEST.json` records every fixture's SHA-256, byte size and the SHA-256 of
each retained source used to copy or derive it. Generated analysis files list
all source inputs rather than pretending to be raw observations.

`preservation/protected-state-comparison.json` covers the installed authority
anchor, the complete registered-target set, all disposition target records
found under the authoritative host-state roots (including historical preserved
records), both held qualified targets, release tags, the 64-byte tolerance,
the historical closeout fixtures and the WinUAE process count.
