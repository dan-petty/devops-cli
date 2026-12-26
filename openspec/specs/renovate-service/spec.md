# renovate-service Specification

## Purpose
How self-hosted Renovate runs in namespace `devops`: the CronJob and its pinned image, the token init container that alone reads the App key, the pod controls under a read-only root, the global config, the cache claim, the network perimeter, the Secret row and the records of its license exception. Renovate runs commands that a repository names, so its pod holds no key of the Service and reaches no internal service.

## Requirements

### Requirement: The Secret row holds the two IDs and the key under their variables
The cluster secret table SHALL hold `devops/renovate`, an optional-feature Secret in stack `devops` with no restart, and three optional keys: the variables of `renovate.github_app_id` and `renovate.github_app_installation_id` from their settings, and of `renovate.github_app_private_key` from its keyring entry. The token container SHALL take it as optional.

#### Scenario: The push
- **WHEN** a person runs `uv run devops k8s push-secrets --stack devops --dry-run`
- **THEN** the dry run writes Secret `devops/renovate` with the keys `DEVOPS_CLI_RENOVATE_GITHUB_APP_ID`, `DEVOPS_CLI_RENOVATE_GITHUB_APP_INSTALLATION_ID` and `DEVOPS_CLI_RENOVATE_GITHUB_APP_PRIVATE_KEY` and no restart, with no value in the output

#### Scenario: A workstation with no Renovate settings
- **WHEN** `devops k8s push-secrets --stack devops` runs with no Renovate setting and no keyring entry
- **THEN** the push skips the three keys with a warning, writes no Secret `renovate`, and exits 0

### Requirement: A security fix of this repository merges itself after the required checks
The `vulnerabilityAlerts` object of `.github/renovate.json` SHALL set `automerge: true`, `automergeType: pr` and `platformAutomerge: true`, for each update type, so GitHub merges a security fix only after the required checks of the ruleset `main` pass. No other part of `.github/renovate.json` SHALL turn automerge on.

#### Scenario: The automerge scope
- **WHEN** Renovate opens a pull request for a security alert, and a person runs `uv run devops gh pr view <number>`
- **THEN** GitHub auto-merge is on for the security fix, and the security fix merges only after the required checks of the ruleset `main` pass

### Requirement: The shared preset merges minor, patch and digest updates after their checks
The shared preset `github>dan-petty/infra//renovate/base` SHALL set `automerge: true`, `automergeType: pr` and `platformAutomerge: false` for the update types `minor`, `patch` and `digest`, so Renovate merges such a pull request itself, on a later run, only when each check of the pull request passed. A major update, a pin and lock file maintenance SHALL wait for a person.

#### Scenario: The config validates
- **WHEN** a person runs `npx --yes --package renovate@44.239.2 -- renovate-config-validator --strict --no-global .github/renovate.json`
- **THEN** the command exits 0

#### Scenario: A minor update with passing checks merges
- **WHEN** Renovate opens a pull request for a minor update in a repository that extends the preset, each check of the pull request passes, and the next run of CronJob `renovate` ends
- **THEN** the body of the pull request says that automerge is on, and Renovate has merged the pull request

#### Scenario: A failing check stops the merge
- **WHEN** a check of a Renovate pull request for a patch update fails, and the next run of CronJob `renovate` ends
- **THEN** the pull request is still open

#### Scenario: A major update waits for a person
- **WHEN** Renovate opens a pull request for a major update that is not a security fix
- **THEN** the body of the pull request says that automerge is off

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

### Requirement: The Renovate config groups logfire with opentelemetry and allows coupled beta releases
The `packageRules` of `.github/renovate.json` SHALL group `logfire`, `logfire-sdk`, and `/^opentelemetry-/`, and set `ignoreUnstable: false` on the `0.x` beta packages so they move with `1.x` updates.

#### Scenario: The opentelemetry config validates
- **WHEN** a person runs `npx --yes --package renovate@44.239.2 -- renovate-config-validator --strict --no-global .github/renovate.json`
- **THEN** the command exits 0

#### Scenario: The main lock resolves with current opentelemetry pins
- **WHEN** a person runs `uv lock --check` on a checkout of main
- **THEN** the command exits 0, with `logfire` and `opentelemetry` at the versions that `pyproject.toml` pins

### Requirement: Repository Renovate configuration keeps auto-merge enabled without approval holds
`.github/renovate.json` SHALL extend `github>dan-petty/github-workflows//renovate/base` and SHALL hold no `packageRules` entry that sets `automerge: false`, `platformAutomerge: false`, or `dependencyDashboardApproval: true`.

#### Scenario: Invariant test verifies Renovate auto-merge rules
- **WHEN** `tests/invariants/test_workflow_contracts.py::test_renovate_config_enables_automerge_without_approval_gates` runs
- **THEN** the test passes and confirms no rule disables auto-merge or requires Dependency Dashboard approval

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

### Requirement: The update of a base image goes first
In `.github/renovate.json`, the rule of the images of the root `Dockerfile` and the group rule of each base image SHALL set the same `prPriority` above 0. No other rule SHALL set `prPriority`. Renovate opens at most 2 pull requests in one run, and it sorts by `prPriority` before the update type and the title.

#### Scenario: The rules of the base images hold the priority
- **WHEN** `tests/invariants/test_workflow_contracts.py::test_renovate_opens_the_updates_of_the_base_images_first` reads the images of the root `Dockerfile` and the `packageRules`
- **THEN** each image has a group rule with `prPriority` above 0, and no other rule sets one

#### Scenario: Pending an agent after the merge
- **WHEN** an agent reads the Dependency Dashboard issue after the next 2 runs of CronJob `renovate`
- **THEN** the section "Rate-Limited" does not list `renovate/devtools` or `renovate/uv`
