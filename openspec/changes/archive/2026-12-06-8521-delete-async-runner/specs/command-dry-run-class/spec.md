# command-dry-run-class Delta Specification

## MODIFIED Requirements

### Requirement: uv-request-plans
The four commands `uv lock`, `uv python-install`, `uv run` and `uv sync` SHALL carry the `request-plan` dry-run class and expose `--dry-run`. Under `--dry-run` each command SHALL start no process and SHALL print one request. That request SHALL hold the argument list of the real run.

#### Scenario: Dry run on uv sync
- **WHEN** a user runs `devops uv sync --frozen --dry-run` or `devops --dry-run uv sync --frozen`
- **THEN** no process starts and the plan prints one request whose argument list is `uv sync --frozen`

#### Scenario: Dry run on uv run keeps the tokens after the separator
- **WHEN** a user runs `devops --dry-run uv run -- pytest --dry-run`
- **THEN** no process starts and the plan prints one request whose argument list ends with `run pytest --dry-run`

#### Scenario: The plan matches the real run
- **WHEN** a test runs `devops uv lock --upgrade` against a process fake that records each call
- **THEN** the recorded argument list equals the argument list of the plan that `devops uv lock --upgrade --dry-run` prints

### Requirement: test-request-plans
The commands `test load`, `test run` and `test sandbox` SHALL carry the `request-plan` dry-run class. Under `--dry-run` each command SHALL make no request and print the requests of the real run: one `k6 run` request for `test load`, one `uv run pytest` request for `test run`, and the container lifecycle requests of `docker sandbox` for `test sandbox`. `test sandbox` SHALL refuse a forbidden workspace before it prints the plan.

#### Scenario: Dry run on test load
- **WHEN** a user runs `devops test load smoke.js --vus 5 --duration 5s --dry-run`
- **THEN** no process starts and the plan prints one request `k6 run` with `--vus 5` and `--duration 5s`, and no simulated metrics

#### Scenario: Dry run on test run
- **WHEN** a user runs `devops --dry-run test run tests/unit -x -k parse`
- **THEN** no process starts and the plan prints one request `uv run pytest -x -k parse tests/unit`

#### Scenario: Dry run on test sandbox
- **WHEN** a user runs `devops test sandbox --dry-run --workspace <dir> echo hi` with the Docker client patched to fail
- **THEN** no Docker client is built and the plan prints `DOCKER POST /containers/create` followed by the start, wait, logs and remove requests

#### Scenario: Dry run on test sandbox with a forbidden workspace
- **WHEN** a user runs `devops test sandbox --dry-run --workspace /` with the Docker client patched to fail
- **THEN** the command refuses the workspace, exits with the error status, and prints no plan
