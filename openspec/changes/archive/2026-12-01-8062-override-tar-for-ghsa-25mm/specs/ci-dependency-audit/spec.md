## ADDED Requirements

### Requirement: The root npm lockfile holds a fixed tar
`package-lock.json` SHALL resolve `tar` to a release that the advisory GHSA-25mm-r35j-6hgm does not cover.

#### Scenario: The audit of the lockfile
- **WHEN** `devops ci --check --only audit` runs
- **THEN** it reports no finding for `tar`
