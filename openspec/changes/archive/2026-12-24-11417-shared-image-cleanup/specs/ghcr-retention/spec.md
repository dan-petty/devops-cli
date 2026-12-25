# ghcr-retention Specification

## RENAMED Requirements

- FROM: `### Requirement: The run deletes untagged images and old attestation tags only`
- TO: `### Requirement: The run deletes old untagged images and keeps each release tag`

## MODIFIED Requirements

### Requirement: One retention workflow covers the four image packages
The repository SHALL hold `.github/workflows/ghcr-retention.yml`, named `GHCR Retention`, and no `.github/workflows/cleanup-devcontainer.yml`. Its one job SHALL call `dan-petty/github-workflows/.github/workflows/ghcr-retention.yml`, pinned at a 40-character commit SHA with the release tag in a comment. The job SHALL grant only `packages: write` and SHALL pass `devops-cli/devcontainer`, `devops-cli/service`, `devops-cli/runner` and `devops-cli/mcp-server` as `packages`.

#### Scenario: The workflow lints
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files` and `uv run pre-commit run zizmor --hook-stage manual --all-files` run on the change
- **THEN** both exit 0 and report no finding for `.github/workflows/ghcr-retention.yml`

### Requirement: The run deletes old untagged images and keeps each release tag
The call MUST pass `delete-untagged`, `delete-orphaned-images` and `delete-ghost-images` as true, `older-than` as `30 days` and `exclude-tags` as `latest,buildcache,buildcache-cli,v*`, so that no run deletes a release tag or a build cache tag. It MUST pass no `delete-tags`: the attestation of an image has the tag `sha256-<digest>`, and the action keeps or deletes it with that image.

#### Scenario: A dry run lists no release tag
- **WHEN** a person runs `uv run devops gh api -X POST repos/dan-petty/devops-cli/actions/workflows/ghcr-retention.yml/dispatches -f ref=main -f inputs[dry_run]=true` and reads the log
- **THEN** no group `Finding ... to delete` and no group `Deleting packages` names a `v*`, `latest`, `buildcache` or `buildcache-cli` tag

### Requirement: The schedule and the dry run stay
The workflow SHALL run daily at `0 4 * * *` and SHALL take the boolean input `dry_run` with the default `false`. It MUST hold no `pr-*` tag code, no `pull-requests: read` permission and no `pr_number` or `tag` input.

#### Scenario: A dry run deletes nothing
- **WHEN** the workflow runs with `dry_run: true`
- **THEN** the call passes `dry-run: true` and the run deletes no version

## REMOVED Requirements

### Requirement: An attestation outlives its registry tag
**Reason**: No run deletes the `sha256-<digest>` tag of an image that stays, so the check of the attestation store proves a deletion that does not occur (triage answer of 2026-12-07 on #4816).
**Migration**: None.
