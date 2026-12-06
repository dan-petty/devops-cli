## ADDED Requirements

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
