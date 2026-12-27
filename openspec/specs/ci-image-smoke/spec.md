# ci-image-smoke Specification

## Purpose

The smoke checks of the `service`, `runner` and `mcp-server` images: the `smoke.Dockerfile` stages, and the container checks and image size bounds of `.github/scripts/image-smoke.sh`. Pull request checks and release verification run the same stages and the same script.

## Requirements

### Requirement: Shared smoke action
`.github/actions/image-smoke/action.yml` SHALL be a composite action that runs the `smoke.Dockerfile` stage and the `docker run` checks of one image, with one case for each of `service`, `runner`, and `mcp-server`.

#### Scenario: The action passes actionlint and zizmor
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files` runs on the branch
- **THEN** the command exits 0 and reports no finding for `.github/actions/image-smoke/action.yml`

### Requirement: Release caller
The `verify` job of `.github/workflows/release-image.yml` MUST call `.github/actions/image-smoke` in place of its smoke stage step and its smoke test steps, and it SHALL pass the image reference that it pulled by digest.

#### Scenario: The release image workflow passes actionlint and zizmor
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files` runs on the branch
- **THEN** the command exits 0 and reports no finding for `.github/workflows/release-image.yml`

### Requirement: CI callers
The `service-image` and `runner-image` jobs of `.github/workflows/image.yml` MUST pass `smoke.Dockerfile` and `.github/scripts/image-smoke.sh` to the reusable image workflow, sharing the same smoke script that `.github/actions/image-smoke` runs.

#### Scenario: The CI workflow passes actionlint and zizmor
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files` runs on the branch
- **THEN** the command exits 0 and reports no finding for `.github/workflows/image.yml`

### Requirement: Workflow documents
`docs/CLUSTER.md` and `RELEASE_CYCLE.md` SHALL name the one smoke definition that CI and the release run: `smoke.Dockerfile` with `.github/scripts/image-smoke.sh`, which `.github/actions/image-smoke` runs for the release.

#### Scenario: The documents pass their check
- **WHEN** `uv run pre-commit run docs-check --hook-stage manual --all-files` runs on the branch
- **THEN** the command exits 0 and reports no broken link and no stale text

### Requirement: The size check adds the unpacked layers
The size check of `.github/scripts/image-smoke.sh` SHALL add the sizes that `docker history` gives for the layers of the `runner` or `mcp-server` image. It SHALL run after a container of the image ran. It SHALL print the sum and the limit of the image. It SHALL fail when the sum is over the limit, when the sum is 0 and when `docker history` fails.

#### Scenario: The unpacked layers are over the limit
- **WHEN** the sum of the layers is over the limit of the image, and `docker image inspect` gives a size under the limit
- **THEN** the log shows the sum and the limit, and the check fails

#### Scenario: Docker counts the packed and the unpacked layers together
- **WHEN** the sum of the layers is under the limit of the image, and `docker image inspect` gives a size over the limit
- **THEN** the check passes

#### Scenario: Docker gives no size
- **WHEN** `docker history` fails or gives 0 for each layer
- **THEN** the check fails
