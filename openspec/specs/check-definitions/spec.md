# check-definitions Specification

## Purpose

Each static check of the repository has one definition, a hook of `.pre-commit-config.yaml` that calls its tool, and the Makefile targets and the CI jobs run that definition, so a local result and a CI result agree.

## Requirements

### Requirement: pre-commit holds each static check
Each static check of the repository SHALL run as a hook of `.pre-commit-config.yaml`, which calls its tool directly. The stage `manual` SHALL hold every static check, and `make lint` and the job `Static Analysis` SHALL run it with `pre-commit run --all-files --hook-stage manual`.

#### Scenario: Each static stage passes
- **WHEN** a person runs `make lint`
- **THEN** the command exits 0 and its log names the hook of each static check

### Requirement: No hook calls `devops ci`
No hook of `.pre-commit-config.yaml` SHALL call `devops ci`.

#### Scenario: The hooks name their tools
- **WHEN** a person reads the `entry` of each hook
- **THEN** no entry holds `devops ci`

### Requirement: The OpenSpec hook runs the validator directly
The hook `openspec-validate` SHALL run `openspec validate --all --strict` and SHALL end within 5 minutes.

#### Scenario: The hook passes on a loaded host
- **WHEN** a person runs `pre-commit run openspec-validate --all-files --hook-stage manual`
- **THEN** the command exits 0 and its log holds no `devops ci` command and no exit 124

### Requirement: The pre-push hooks stay under the limit of the agent shell
Each hook of the stage `pre-push` SHALL run under coreutils `timeout`, and the limits and the rest of a push SHALL add up to less than 120 seconds.

#### Scenario: The limits add up
- **WHEN** the test `test_the_pre_push_hooks_end_before_the_agent_shell_limit` runs
- **THEN** it passes

### Requirement: The Makefile holds the targets of a developer and of CI
The Makefile SHALL hold the targets `install`, `lint`, `test`, `test-bwrap` and `build`. `make test` SHALL accept `SHARD` and `SHARDS`, and with `SHARDS` above 1 it SHALL pass the test files of that shard to pytest and check no coverage floor.

#### Scenario: A shard names its test files
- **WHEN** a person runs `make -n test SHARD=2 SHARDS=6`
- **THEN** the command shows one `pytest` call with the test files of shard 2 and with `--cov-fail-under=0`

### Requirement: The check jobs of CI run the hooks and the targets
The jobs `Static Analysis` and `Tests & Coverage` of `.github/workflows/ci.yml` SHALL run `make lint`, `make test-bwrap` and `make test`, and SHALL run no row of `devops ci`.

#### Scenario: The check jobs show the hooks and the targets
- **WHEN** a person opens the run of `ci.yml` on a pull request
- **THEN** the `Static Analysis` log shows `pre-commit run --all-files`, and the test jobs show `make test`

### Requirement: `tests/gate/` is deleted
The repository SHALL hold no file under `tests/gate/`.

#### Scenario: The directory holds no tracked file
- **WHEN** a person runs `git ls-files tests/gate`
- **THEN** the command prints no path

### Requirement: The Ruff caps stay
`pyproject.toml` SHALL keep `max-complexity = 10` and `max-nested-blocks = 4`, and the hook `ruff-check` SHALL read `pyproject.toml` only.

#### Scenario: The caps stay
- **WHEN** a person runs `uv run pytest tests/commands/test_ruff_complexity_cap.py`
- **THEN** the command exits 0

### Requirement: Ruff refuses a new swallowed error
The hook `ruff-check` SHALL apply Ruff's `BLE001`, `S110` and `S112` to each Python file of the repository. `[tool.ruff.lint.per-file-ignores]` of `pyproject.toml` SHALL ignore these rules only in the files that had hits when #8409 selected them, and in each file only the rules that it had.

#### Scenario: A new module swallows an error
- **WHEN** a person runs `uv run ruff check --config pyproject.toml --stdin-filename src/devops_cli/new_module.py -` on a module with a `try` block whose `except Exception` holds only `pass`
- **THEN** Ruff reports `BLE001` and `S110` and exits 1

#### Scenario: The tree passes
- **WHEN** a person runs `uv run pre-commit run ruff-check --all-files`
- **THEN** the command exits 0

### Requirement: Ruff checks the log calls
The hook `ruff-check` SHALL apply Ruff's `LOG`, `G004`, `PLE1205` and `PLE1206` to each Python file of the repository, with no file ignored.

#### Scenario: A log message is an f-string
- **WHEN** a person runs `uv run ruff check --config pyproject.toml --stdin-filename src/devops_cli/new_module.py -` on a module that calls `log.warning(f"failed: {exc}")`
- **THEN** Ruff reports `G004` and exits 1
