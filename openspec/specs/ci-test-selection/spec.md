# ci-test-selection Specification

## Purpose
How pytest-testmon and its data file serve a narrowed test run.

## Requirements

### Requirement: The data file stays out of the repository
The repository MUST ignore the pytest-testmon data file at its default path.

#### Scenario: The data file is ignored
- **WHEN** `git check-ignore -q .testmondata` runs in the checkout after the change
- **THEN** the command exits 0

### Requirement: The plugin and its options are installed
The development environment MUST provide pytest-testmon and its selection options.

#### Scenario: The help of the locked environment
- **WHEN** `uv run pytest --help` runs after `uv sync --locked`
- **THEN** the help text lists `--testmon` and `--testmon-noselect`
