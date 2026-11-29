## ADDED Requirements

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
