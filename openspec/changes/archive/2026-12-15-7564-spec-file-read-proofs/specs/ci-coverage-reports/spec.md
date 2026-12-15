## MODIFIED Requirements

### Requirement: CI writes the XML report where diff-cover reads it
The `Changed-Line Coverage` step of the `test` job in `.github/workflows/ci.yml` SHALL run `uv run coverage xml` from the data that the job combined from the shards with `coverage combine`, before diff-cover reads `.data/coverage.xml`.

#### Scenario: The order of the step's commands
- **WHEN** `uv run pre-commit run actionlint --all-files --hook-stage manual` runs on `.github/workflows/ci.yml`
- **THEN** its script runs `uv run coverage xml` before `diff-cover .data/coverage.xml`

#### Scenario: The combined data comes first
- **WHEN** `uv run pre-commit run actionlint --all-files --hook-stage manual` validates the `test` job of `.github/workflows/ci.yml`
- **THEN** the step that runs `coverage combine` comes before the step `Changed-Line Coverage`

### Requirement: The aggregate job keeps the coverage XML as an artifact
The job `test`, named `Tests & Coverage`, in `.github/workflows/ci.yml` SHALL upload `.data/coverage.xml` with `actions/upload-artifact` in a step after `Changed-Line Coverage`, pinned by a full commit SHA, with `retention-days: 7` and `include-hidden-files: true`.

#### Scenario: The job uploads the report
- **WHEN** `uv run pre-commit run actionlint --all-files --hook-stage manual` and `uv run pre-commit run zizmor --all-files --hook-stage manual` run on `.github/workflows/ci.yml`
- **THEN** one step after `Changed-Line Coverage` uses `actions/upload-artifact` pinned by a 40-character commit SHA with `path: .data/coverage.xml`, `include-hidden-files: true` and `retention-days: 7`

#### Scenario: The report survives a failed changed-line gate
- **WHEN** the `Changed-Line Coverage` step exits non-zero
- **THEN** the upload step carries `if: always()` and `if-no-files-found: warn`, so it runs and a missing report warns instead of failing

#### Scenario: A run that writes no report warns
- **WHEN** a push to main or a plan-only pull request runs the job
- **THEN** the upload step writes no artifact and adds no failure, because `if-no-files-found: warn` holds it to a warning
