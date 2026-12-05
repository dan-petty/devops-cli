# ci-image-smoke Specification

## Purpose

Shared composite smoke action (`.github/actions/image-smoke/action.yml`) used by both pull-request CI checks and release verification to run `smoke.Dockerfile` stages, container checks, and image size bounds consistently for `service`, `runner`, `mcp-server`, and `uv-seed`.

## Requirements

### Requirement: Shared smoke action
`.github/actions/image-smoke/action.yml` SHALL be a composite action that runs the `smoke.Dockerfile` stage and the `docker run` checks of one image, with one case for each of `service`, `runner`, `mcp-server`, and `uv-seed`.

#### Scenario: The action passes actionlint and zizmor
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files` runs on the branch
- **THEN** the command exits 0 and reports no finding for `.github/actions/image-smoke/action.yml`

### Requirement: Release caller
The `verify` job of `.github/workflows/release-image.yml` MUST call `.github/actions/image-smoke` in place of its smoke stage step and its smoke test steps, and it SHALL pass the image reference that it pulled by digest.

#### Scenario: The release image workflow passes actionlint and zizmor
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files` runs on the branch
- **THEN** the command exits 0 and reports no finding for `.github/workflows/release-image.yml`

### Requirement: CI callers
The `service-image` and `mcp-server-image` jobs of `.github/workflows/ci.yml` MUST call `.github/actions/image-smoke` in place of their smoke stage and smoke test steps.

#### Scenario: The CI workflow passes actionlint and zizmor
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files` runs on the branch
- **THEN** the command exits 0 and reports no finding for `.github/workflows/ci.yml`

### Requirement: Workflow documents
`docs/CLUSTER.md` and `RELEASE_CYCLE.md` SHALL name `.github/actions/image-smoke` as the one smoke definition that CI and the release run.

#### Scenario: The documents pass their check
- **WHEN** `uv run pre-commit run docs-check --hook-stage manual --all-files` runs on the branch
- **THEN** the command exits 0 and reports no broken link and no stale text
