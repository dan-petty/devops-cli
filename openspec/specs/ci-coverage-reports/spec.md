# ci-coverage-reports Specification

## Purpose
Which coverage reports and data files `make test` writes and keeps, and where CI's changed-line coverage step gets the XML report that diff-cover reads.

## Requirements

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

### Requirement: The coverage report leaves out a line that carries a noqa
`[tool.coverage.report]` of `pyproject.toml` SHALL set `exclude_also` to `# noqa: (BLE001|S110|S112)(, (BLE001|S110|S112))*$`, so `coverage report` and `coverage xml` leave out each line whose `# noqa` holds only these codes and no reason, and the block that it opens. A line with a reason stays measured. The `Changed-Line Coverage` step SHALL count no changed line that the report does not measure.

#### Scenario: The coverage configuration holds the pattern
- **WHEN** `uv run coverage debug config` prints the active settings of coverage
- **THEN** it reports `exclude_also: # noqa: (BLE001|S110|S112)(, (BLE001|S110|S112))*$` and `fail_under: 85.0`

#### Scenario: A changed line that only adds the comment
- **WHEN** a probe module whose changed line is `except ValueError:  # noqa: BLE001`, whose handler no test enters, is measured with `uv run coverage run` and read with `uv run coverage report --fail-under=0 --format=total`
- **THEN** the figure is 100, and the report names no missing line of the module

#### Scenario: The changed-line step of a pull request
- **WHEN** the `Changed-Line Coverage` step of the job `Tests & Coverage` runs `uv run diff-cover .data/coverage.xml --compare-branch=origin/main --config-file pyproject.toml` on a pull request whose changed lines only add such a `# noqa`
- **THEN** the step reports 90 % or more and exits 0

#### Scenario: The diff-cover table holds no line exclusion
- **WHEN** `uv run python -c "import tomllib, pathlib; print(tomllib.loads(pathlib.Path('pyproject.toml').read_text())['tool']['diff_cover'])"` runs
- **THEN** it prints `{'fail_under': 90}` and no `exclude_lines`
