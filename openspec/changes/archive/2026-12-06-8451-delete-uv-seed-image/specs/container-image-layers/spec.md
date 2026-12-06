## REMOVED Requirements

### Requirement: The uv-seed image pre-populates the dev dependency cache
**Reason**: PR #8071 deleted `bootstrap_checkout` and `_seed_fits` from `src/devops_cli/roadmap/runner_tools.py`, leaving `uv-seed` with no reader across the codebase or cluster.
**Migration**: None. Runner checkouts use `uv sync --locked --group dev` directly.

### Requirement: CI validates the uv-seed target
**Reason**: Deleted together with the unused `uv-seed` target from `Dockerfile`, `.github/actions/image-smoke/action.yml`, and `.github/workflows/ci.yml`.
**Migration**: None.

### Requirement: Release publishes and verifies the uv-seed image
**Reason**: Deleted together with the unused `uv-seed` matrix entry from `.github/workflows/publish.yml`.
**Migration**: None.

## MODIFIED Requirements

### Requirement: The image checks that need no container are build stages
`smoke.Dockerfile` SHALL define the stages `service-smoke`, `mcp-server-smoke` and `runner-smoke`, each of which starts from the image that a build argument names, by default the local tag of the target. The image jobs of `ci.yml` and the `Verify` job of `release-image.yml` SHALL build the stage of each image that they check, and a failed check SHALL fail the build. A release MUST NOT publish a stage of this file.

#### Scenario: The stage runs on the image under test
- **WHEN** a developer builds the `service` target and tags it `devops-cli-service:local` and runs `docker build -f smoke.Dockerfile --target service-smoke .`
- **THEN** the build exits 0

#### Scenario: A forbidden tool fails the stage
- **WHEN** the image that `SERVICE_IMAGE` names holds `uv`
- **THEN** the build of `service-smoke` exits non-zero

#### Scenario: The release tests the pushed digest
- **WHEN** the `Verify` job of an image runs
- **THEN** it builds the stage of that image with the pushed digest as its build argument
