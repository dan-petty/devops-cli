## MODIFIED Requirements

### Requirement: A Python update that uv cannot lock opens no pull request
`.github/renovate.json` SHALL extend the shared preset `github>dan-petty/github-workflows//renovate/base`, which holds the `pep621` rule with `prCreation` set to `status-success` and `internalChecksAsSuccess` set to `true`, and sets `statusCheckWhen.artifactError` to `always`. The file SHALL NOT repeat these settings, and SHALL hold no `allowedVersions` rule that skips a release, or caps a package, because of a cap of another package.

#### Scenario: A release that a cap of another package forbids opens no pull request
- **WHEN** `pydantic-ai-slim` caps `fastmcp-slim` and Renovate makes the branch for a newer `fastmcp`
- **THEN** `renovate/artifacts` is red and Renovate opens no pull request for that branch

#### Scenario: The update opens when the chain resolves
- **WHEN** a release of `pydantic-ai-slim` lifts the cap and the branch locks
- **THEN** `renovate/artifacts` is green and Renovate opens the pull request on its next run

#### Scenario: The preset gives the settings
- **WHEN** a person runs `renovate --platform=local --dry-run=lookup --require-config=optional` in a checkout of main with LOG_LEVEL=debug
- **THEN** the resolved config shows `statusCheckWhen.artifactError` as `always` and a `pep621` rule with `prCreation` `status-success`
