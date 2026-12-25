# renovate-service delta

## MODIFIED Requirements

### Requirement: The Renovate config moves pydantic-ai with its harness and holds fastmcp alone
The `packageRules` of `.github/renovate.json` SHALL put `pydantic-ai`, `pydantic-ai-slim` and `pydantic-ai-harness` in one group, and SHALL NOT put `fastmcp` in it, so a `fastmcp` release that `pydantic-ai-slim` caps cannot hold the group. The group SHALL set `separateMajorMinor` to `false`, so a major version of one of the three comes in the same pull request. The file SHALL hold no rule for a package that no file of the repository names.

#### Scenario: The config validates
- **WHEN** a person runs `npx --yes --package renovate@44.239.2 -- renovate-config-validator --strict --no-global .github/renovate.json`
- **THEN** the command exits 0

#### Scenario: The pinned set resolves
- **WHEN** a person runs `uv lock --check` on a checkout of main
- **THEN** the command exits 0, with pydantic-ai and fastmcp at the versions that `pyproject.toml` pins

#### Scenario: An unlockable fastmcp holds no other update
- **WHEN** a release of `fastmcp` that `pydantic-ai-slim` caps and a release of `pydantic-ai` that locks are both new
- **THEN** Renovate opens the pull request of `pydantic-ai` and opens none for `fastmcp`

#### Scenario: A major version of the harness comes with its pydantic-ai
- **WHEN** a new major version of `pydantic-ai-harness` pins a new minor version of `pydantic-ai-slim`, and the next run of CronJob `renovate` ends
- **THEN** the Dependency Dashboard issue lists one update for the group `pydantic-ai`, and it moves both packages

### Requirement: A Python update that uv cannot lock opens no pull request
`.github/renovate.json` SHALL extend the shared preset `github>dan-petty/github-workflows//renovate/base`, which holds the `pep621` rule with `prCreation` set to `status-success` and `internalChecksAsSuccess` set to `true`, and sets `statusCheckWhen.artifactError` to `always`. The file SHALL NOT repeat these settings, and SHALL hold no `allowedVersions` rule that skips a release, or caps a package, because of a cap of another package.

#### Scenario: A release that a cap of another package forbids opens no pull request
- **WHEN** `pydantic-ai-slim` caps `fastmcp-slim` and Renovate makes the branch for a newer `fastmcp`
- **THEN** `renovate/artifacts` is red and Renovate opens no pull request for that branch

#### Scenario: The update opens when the chain resolves
- **WHEN** a release of `pydantic-ai-slim` that lifts the cap is on `main`, and Renovate makes the branch again because of a new version, a conflict with `main` or its deletion
- **THEN** `renovate/artifacts` is green and Renovate opens the pull request on its next run

#### Scenario: The preset gives the settings
- **WHEN** a person runs `renovate --platform=local --dry-run=lookup --require-config=optional` in a checkout of main with LOG_LEVEL=debug
- **THEN** the resolved config shows `statusCheckWhen.artifactError` as `always` and a `pep621` rule with `prCreation` `status-success`
