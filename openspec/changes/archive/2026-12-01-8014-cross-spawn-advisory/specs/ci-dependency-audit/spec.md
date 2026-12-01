## ADDED Requirements

### Requirement: The root npm lockfile holds a fixed cross-spawn
`package-lock.json` SHALL resolve `cross-spawn` to a release that the advisory GHSA-ghv9-86vm-4v8m does not cover.

#### Scenario: The audit of the lockfile
- **WHEN** `devops ci --check --only audit` runs
- **THEN** it reports no finding for `cross-spawn`
