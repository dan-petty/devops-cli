## RENAMED Requirements

- FROM: `### Requirement: The Renovate config moves pydantic-ai and fastmcp together and skips a release that no lock can hold`
- TO: `### Requirement: The Renovate config moves pydantic-ai and fastmcp together`

## MODIFIED Requirements

### Requirement: The Renovate config moves pydantic-ai and fastmcp together
The `packageRules` of `.github/renovate.json` SHALL put `pydantic-ai`, `pydantic-ai-slim`, `pydantic-ai-harness` and `fastmcp` in one group, so one pull request moves a pydantic-ai cap on `fastmcp-slim` and the `fastmcp` pin together. The file SHALL hold no rule for a package that no file of the repository names.

#### Scenario: The config validates
- **WHEN** a person runs `npx --yes --package renovate@44.239.2 -- renovate-config-validator --strict --no-global .github/renovate.json`
- **THEN** the command exits 0

#### Scenario: The pinned set resolves
- **WHEN** a person runs `uv lock --check` on a checkout of main
- **THEN** the command exits 0, with pydantic-ai and fastmcp at the versions that `pyproject.toml` pins

### Requirement: The Renovate config groups logfire with opentelemetry and allows coupled beta releases
The `packageRules` of `.github/renovate.json` SHALL group `logfire`, `logfire-sdk`, and `/^opentelemetry-/`, and set `ignoreUnstable: false` on the `0.x` beta packages so they move with `1.x` updates.

#### Scenario: The opentelemetry config validates
- **WHEN** a person runs `npx --yes --package renovate@44.239.2 -- renovate-config-validator --strict --no-global .github/renovate.json`
- **THEN** the command exits 0

#### Scenario: The main lock resolves with current opentelemetry pins
- **WHEN** a person runs `uv lock --check` on a checkout of main
- **THEN** the command exits 0, with `logfire` and `opentelemetry` at the versions that `pyproject.toml` pins

## ADDED Requirements

### Requirement: A Python update that uv cannot lock opens no pull request
A rule of `.github/renovate.json` for the `pep621` manager SHALL set `prCreation` to `status-success` and `internalChecksAsSuccess` to `true`, and the file SHALL set `statusCheckWhen.artifactError` to `always`. The file SHALL hold no `allowedVersions` rule that skips a release, or caps a package, because of a cap of another package.

#### Scenario: A release that a cap of another package forbids opens no pull request
- **WHEN** `pydantic-ai-slim` caps `fastmcp-slim` and Renovate makes the branch for a newer `fastmcp`
- **THEN** `renovate/artifacts` is red and Renovate opens no pull request for that branch

#### Scenario: The update opens when the chain resolves
- **WHEN** a release of `pydantic-ai-slim` lifts the cap and the branch locks
- **THEN** `renovate/artifacts` is green and Renovate opens the pull request on its next run
