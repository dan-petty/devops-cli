## MODIFIED Requirements

### Requirement: Shared smoke action
`.github/actions/image-smoke/action.yml` SHALL be a composite action that runs the `smoke.Dockerfile` stage and the `docker run` checks of one image, with one case for each of `service`, `runner`, and `mcp-server`.

#### Scenario: The action passes actionlint and zizmor
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files` runs on the branch
- **THEN** the command exits 0 and reports no finding for `.github/actions/image-smoke/action.yml`
