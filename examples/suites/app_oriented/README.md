# Application-oriented suite

Independent suite exercising application-style concerns (banner/version string,
RAM: scratch lifecycle, portable workspace observation) without ApolloOS
catalogue coupling.

```bash
atest suite examples/suites/app_oriented/suite.manifest.json --adapter simulated
```

Portable observation (`app.workspace_observe`) also runs against
`disposable_amigaos_observation` via a separate target-config.
