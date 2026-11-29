# ci-test-selection Specification

## Purpose
How `devops ci test` turns its path arguments into the test modules that pytest runs, and when it refuses a path instead of reporting success without a test.

## Requirements

### Requirement: A directory argument selects tests or is refused
`devops ci test` SHALL expand a directory under `tests/` to the test modules inside it, at any depth. It SHALL expand a directory under `src/` to the Python modules inside it and map them to tests as it maps a file. It SHALL refuse a directory that gives no module, and a directory outside `src/` and `tests/`, with exit status 1 and an error that names the directory, and SHALL start no pytest.

#### Scenario: A tests directory runs its test modules
- **WHEN** `devops ci test tests/pkg` runs, and `tests/pkg` holds `test_a.py`, `deep/test_b.py` and `helper.py`
- **THEN** pytest is started with `tests/pkg/test_a.py` and `tests/pkg/deep/test_b.py`
- **AND** `tests/pkg/helper.py` is not among its arguments

#### Scenario: A tests directory without a test module is refused
- **WHEN** `devops ci test tests/empty` runs, and `tests/empty` holds no test module
- **THEN** the command exits with status 1 and its error names `tests/empty`
- **AND** no pytest is started

#### Scenario: A directory outside the source and test trees is refused
- **WHEN** `devops ci test docs` runs
- **THEN** the command exits with status 1 and its error names `docs`
- **AND** no pytest is started

#### Scenario: A source directory runs the tests that cover its modules
- **WHEN** `devops ci test src/devops_cli/security` runs, and a test module imports a module of that directory
- **THEN** pytest is started with that test module

#### Scenario: A file that maps to no test still passes
- **WHEN** `devops ci test README.md` runs
- **THEN** the command exits with status 0 and starts no pytest

### Requirement: A path that does not exist is refused
`devops ci test` SHALL refuse a path that does not exist, with exit status 1 and an error that names the path, and SHALL start no pytest. A trigger file that is gone, such as a deleted `conftest.py`, SHALL still force the full run.

#### Scenario: A path that does not exist is refused
- **WHEN** `devops ci test tests/missing` runs, and `tests/missing` does not exist, with or without `--fallback`
- **THEN** the command exits with status 1 and its error names `tests/missing`
- **AND** no pytest is started

#### Scenario: A deleted trigger file still forces the full run
- **WHEN** `devops ci test conftest.py` runs, and `conftest.py` does not exist
- **THEN** the command runs the full suite

### Requirement: A narrowed run from a source path uses pytest-testmon
The `devops ci test` command SHALL add `--testmon` to the pytest command when it maps a source path to test modules.

#### Scenario: The recorded run carries the testmon option
- **WHEN** a test doubles `asyncio.create_subprocess_exec` with `record_spawns` from `tests/support/session_spawns.py` and runs `devops ci test src/devops_cli/security/secrets.py`
- **THEN** the recorded argv contains `--testmon` and the test modules that the selector maps for that source

### Requirement: A full-run trigger runs the whole suite
The command MUST add `--testmon-noselect` and no `--testmon` when a given path names a full-run trigger.

#### Scenario: A changed conftest file
- **WHEN** a test gives `tests/conftest.py` as the path and runs `devops ci test`
- **THEN** the recorded argv contains `--testmon-noselect` and does not contain `--testmon`

### Requirement: A fallback full run runs the whole suite
The command MUST add `--testmon-noselect` when the selection falls back to the whole suite.

#### Scenario: A source module that no test covers
- **WHEN** a test gives a source module that no test module covers and runs `devops ci test` with the fallback on
- **THEN** the recorded argv contains `--testmon-noselect` and does not contain `--testmon`

### Requirement: A direct test target runs in full
The command MUST run every test of a path that is already a test module or a test directory, with no testmon option.

#### Scenario: A given test module
- **WHEN** a test runs `devops ci test tests/commands/test_ci.py`
- **THEN** the recorded argv contains `tests/commands/test_ci.py` and neither `--testmon` nor `--testmon-noselect`

### Requirement: A repeat run narrows nothing
The command MUST run every selected test on each `--repeat` run, with no testmon option.

#### Scenario: Three shuffled runs
- **WHEN** a test runs `devops ci test --repeat 3 -- tests/commands/test_ci.py`
- **THEN** each of the three recorded argv lists contains neither `--testmon` nor `--testmon-noselect`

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
