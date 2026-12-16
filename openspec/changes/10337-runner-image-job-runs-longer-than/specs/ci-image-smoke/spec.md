# Spec Delta

## MODIFIED Requirements

### Requirement: CI callers
The `service-image` job of `.github/workflows/image.yml` MUST pass `smoke.Dockerfile` and `.github/scripts/image-smoke.sh` to the reusable image workflow. The `runner-image` job MUST call `.github/actions/image-smoke` for the targets `runner` and `mcp-server`. Both jobs share the same smoke script that `.github/actions/image-smoke` runs.

#### Scenario: The CI workflow passes actionlint and zizmor
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files` runs on the branch
- **THEN** the command exits 0 and reports no finding for `.github/workflows/image.yml`

#### Scenario: The Runner Image job checks both targets
- **WHEN** a person reads the `Runner Image` job of a pull request run of `image.yml`
- **THEN** the log shows the smoke checks for `runner` and `mcp-server`, each run through `.github/actions/image-smoke` with its local image reference
