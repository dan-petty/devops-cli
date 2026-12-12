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

### Requirement: Remove the custom import-graph selector
The package SHALL NOT expose `devops_cli.core.test_selection`, and `devops test run --changed` SHALL pass `--testmon` to pytest with no test path of its own.

#### Scenario: Changed run delegates to pytest-testmon
- **WHEN** `devops test run --changed` runs with a fake process runner and `importlib.util.find_spec("devops_cli.core.test_selection")` is checked
- **THEN** pytest receives `--testmon` with no test path argument, no git subprocess runs, and `find_spec` returns `None`

### Requirement: Document testmon selection and flags
`docs/TESTING.md`, `docs/commands/test.md`, and `devops test run --help` SHALL state that `devops test run --changed` runs `pytest --testmon` from the data of the last run (not from `main`), and SHALL document `--testmon-nocollect` (with `--cov`) and `--testmon-noselect` (with `-k`) without describing an import graph.

#### Scenario: Help and docs describe testmon flags
- **WHEN** `devops test run --help`, `docs/TESTING.md`, and `docs/commands/test.md` are inspected
- **THEN** each names `--testmon`, `--testmon-nocollect`, and `--testmon-noselect` and omits import-graph selection
