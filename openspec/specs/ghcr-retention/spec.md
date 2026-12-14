# ghcr-retention Specification

## Purpose

How long the four image packages of the repository (devcontainer, service, runner and mcp-server) keep their versions in GHCR: the release tags stay, and untagged images and `sha256-*` attestation tags go after 30 days, so each package stays bounded.

## Requirements

### Requirement: One retention workflow covers the four image packages
The repository SHALL hold `.github/workflows/ghcr-retention.yml`, named `GHCR Retention`, and no `.github/workflows/cleanup-devcontainer.yml`. Its cleanup step SHALL pass `devops-cli/devcontainer`, `devops-cli/service`, `devops-cli/runner` and `devops-cli/mcp-server` to `dataaxiom/ghcr-cleanup-action`, pinned at a 40-character commit SHA.

#### Scenario: The workflow lints
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files` and `uv run pre-commit run zizmor --hook-stage manual --all-files` run on the change
- **THEN** both exit 0 and report no finding for `.github/workflows/ghcr-retention.yml`

### Requirement: The run deletes untagged images and old attestation tags only
The cleanup step MUST set `delete-untagged`, `delete-orphaned-images` and `delete-ghost-images` to true, `delete-tags` to `sha256-*`, `older-than` to `30 days` and `exclude-tags` to `latest,buildcache,buildcache-cli,v*`, so that no run deletes a release tag or a build cache tag.

#### Scenario: A dry run lists no release tag
- **WHEN** a person runs `uv run devops gh api -X POST repos/dan-petty/devops-cli/actions/workflows/ghcr-retention.yml/dispatches -f ref=main -f inputs[dry_run]=true` and reads the log
- **THEN** the log lists only untagged images and `sha256-*` tags older than 30 days, and no `v*`, `latest`, `buildcache` or `buildcache-cli` tag

### Requirement: The schedule and the dry run stay
The workflow SHALL run daily at `0 4 * * *` and SHALL take the boolean input `dry_run` with the default `false`. It MUST hold no `pr-*` tag code, no `pull-requests: read` permission and no `pr_number` or `tag` input.

#### Scenario: A dry run deletes nothing
- **WHEN** the workflow runs with `dry_run: true`
- **THEN** the cleanup step passes `dry-run: true` and deletes no version

### Requirement: An attestation outlives its registry tag
The GitHub attestation store SHALL still hold the attestation of a release image after the run deletes the `sha256-*` tag of that image.

#### Scenario: The store answers for an old release
- **WHEN** `uv run devops gh api repos/dan-petty/devops-cli/attestations/sha256:<digest>` runs for the digest of a `v*` tag older than 30 days of the service package
- **THEN** the answer holds 1 attestation
