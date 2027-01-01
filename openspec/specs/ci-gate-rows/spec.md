# ci-gate-rows Specification

## Purpose
How the hooks of `.pre-commit-config.yaml` and the targets of the Makefile check committed files and the configuration of their tools, so that no pytest test starts ruff, ast-grep or kubectl to read a file, and so that a check runs once and not once for each pytest worker.

## Requirements

### Requirement: The constructs row refuses the process-safety calls
The hook `ast-grep-scan` SHALL report a violation for a `resource.setrlimit` call whose limit argument is `resource.RLIMIT_NPROC`, for `os.set_blocking` or `fcntl.fcntl` on a literal descriptor 0, 1 or 2 that sets it non-blocking, and for an `os.killpg` call outside the guard-holding functions of `src/devops_cli/core/process.py`. It SHALL report no violation for a literal descriptor above 2.

#### Scenario: A limit of RLIMIT_NPROC
- **WHEN** `uv run pre-commit run ast-grep-scan --all-files` runs on a module that calls `resource.setrlimit(resource.RLIMIT_NPROC, (0, 0))`
- **THEN** ast-grep reports one violation at the call

#### Scenario: A standard descriptor set non-blocking
- **WHEN** `uv run pre-commit run ast-grep-scan --all-files` runs on a module that calls `os.set_blocking(0, False)` and `fcntl.fcntl(1, fcntl.F_SETFL, os.O_NONBLOCK)`
- **THEN** ast-grep reports one violation at each call

#### Scenario: A descriptor above 2
- **WHEN** `uv run pre-commit run ast-grep-scan --all-files` runs on a module that calls `os.set_blocking(3, False)` and `fcntl.fcntl(3, fcntl.F_SETFL, os.O_NONBLOCK)`
- **THEN** ast-grep reports no violation

#### Scenario: A bare process-group signal
- **WHEN** `uv run pre-commit run ast-grep-scan --all-files` runs on a module that calls `os.killpg(os.getpgid(pid), signal.SIGTERM)` at module level
- **THEN** ast-grep reports one violation at the call

#### Scenario: A guarded process-group signal
- **WHEN** `uv run pre-commit run ast-grep-scan --all-files` runs on a module whose guard-holding function calls `os.killpg(pgid, sig)`
- **THEN** ast-grep reports no violation

### Requirement: A CLI start loads no pydantic and only the help catalog
A fresh interpreter that imports `devops_cli.dry_run.state` SHALL load neither `devops_cli.dry_run.models` nor `pydantic`. A fresh interpreter that imports `devops_cli.main` SHALL load no `pydantic` and SHALL build `devops_cli.lang.en.help` alone, with no `devops_cli.lang.en.messages` and no `devops_cli.lang.en.errors`.

#### Scenario: A start that imports the dry-run state
- **WHEN** a fresh interpreter imports `devops_cli.dry_run.state`
- **THEN** `devops_cli.dry_run.models` and `pydantic` are not in its modules

#### Scenario: A start that imports the CLI main
- **WHEN** a fresh interpreter imports `devops_cli.main`
- **THEN** `pydantic` is not in its modules

#### Scenario: A start that builds the help catalog
- **WHEN** a fresh interpreter imports `devops_cli.main`
- **THEN** `devops_cli.lang.en.messages` and `devops_cli.lang.en.errors` are not in its modules and `devops_cli.lang.en.help` is

### Requirement: A GitHub command loads no model client
A fresh interpreter that imports `devops_cli.commands.gh` or `devops_cli.commands.pr`, or that counts a request to GitHub, SHALL load neither `pydantic_ai` nor `fastmcp`, and SHALL NOT load `devops_cli.roadmap.implement.implement_pull`.

#### Scenario: The start of a GitHub command
- **WHEN** a fresh interpreter imports `devops_cli.commands.gh`
- **THEN** `pydantic_ai` and `fastmcp` are not in its modules

#### Scenario: The count of a request
- **WHEN** a fresh interpreter calls `count_request` of `devops_cli.github.rate_limiter`
- **THEN** `pydantic_ai` and `fastmcp` are not in its modules

### Requirement: Staged ast-grep commit scan and rule-gated tests
`.pre-commit-config.yaml` SHALL configure `ast-grep-scan` to run `uv run --no-sync ast-grep scan` over staged Python files matching `^(src|tests)/` with `types: [python]` (without `pass_filenames: false`), and SHALL configure `ast-grep-test` to run `uv run --no-sync ast-grep test --skip-snapshot-tests` only for files matching `^(\.ast-grep/|sgconfig\.yml$)`.

#### Scenario: Staged scan and source-only skip of rule tests
- **WHEN** `ast-grep-scan` runs over staged Python files and `ast-grep-test` runs for `src/devops_cli/config/constants.py`
- **THEN** `ast-grep-scan` runs only on staged paths under `src/` and `tests/`, and `ast-grep-test` is skipped.

### Requirement: Local Ruff hooks run from the project environment
`.pre-commit-config.yaml` SHALL use `language: unsupported` for local hooks and run `ruff-check` (`--config pyproject.toml --fix`) and `ruff-format` locally via `uv run --no-sync ruff` in `[pre-commit, pre-push, manual]`.

#### Scenario: Local Ruff hooks validate cleanly
- **WHEN** `uv run pre-commit validate-config` checks `.pre-commit-config.yaml`
- **THEN** configuration validation passes.

### Requirement: Large-file checks stay out of manual and branch-current stays first in pre-push
The file `.pre-commit-config.yaml` SHALL keep `check-added-large-files` in `[pre-commit]` only, and the `pre-push` stage MUST NOT run a hook before `branch-current`.

#### Scenario: Large-file hook stays out of manual and branch-current stays first
- **WHEN** `uv run pre-commit run --all-files --hook-stage manual` runs on the default branch
- **THEN** `check for added large files` does not run, and in `pre-push` `branch-current` runs first

### Requirement: The tooling cache restores the pre-commit hook environments
The default `tooling-cache-paths` of `.github/actions/setup-toolchain/action.yml` SHALL hold `~/.cache/pre-commit`, and the key of that cache SHALL include the content of `.pre-commit-config.yaml`. A Static Analysis run that restores the cache SHALL keep `make lint` fast.

#### Scenario: The workflow and the action validate
- **WHEN** `actionlint` and `zizmor` validate `.github/workflows/ci.yml` and `.github/actions/setup-toolchain/action.yml`
- **THEN** Both commands exit 0

#### Scenario: A warm cache keeps make lint within budget
- **WHEN** The Static Analysis job runs a second time and `.github/actions/setup-toolchain/action.yml` restores the tooling cache of the first run
- **THEN** `make lint` in that job exits 0 within the 5 minute job limit

### Requirement: The constructs row scans the docs theme tree
The hook `ast-grep-scan` SHALL scan the docs theme tree with the color literal rule, and that rule SHALL hold no ignores entry.

#### Scenario: The scan roots, the rule files and the rule
- **WHEN** A developer runs `uv run ast-grep scan docs/assets/css/site` with a color literal in a CSS file of that folder, and again with the committed theme CSS
- **THEN** The first run reports the literal, the second reports 0 findings, the scan roots of `sgconfig.yml` hold the docs theme folder, and the rule holds no ignores key

### Requirement: The target make test-bwrap runs the sandbox contract suites
The target `make test-bwrap` SHALL run the `pytest -m bwrap -n 0 --timeout=60` contract suites `tests/sandbox/test_host_sandbox.py` and `tests/ai/test_tool_executor_contract.py`. A test SHALL skip where `bwrap` is not installed or cannot make a sandbox.

#### Scenario: A host that can make the sandbox
- **WHEN** `make test-bwrap` runs
- **THEN** it starts `uv run --no-sync pytest -m bwrap -n 0 --timeout=60` with `tests/sandbox/test_host_sandbox.py` and `tests/ai/test_tool_executor_contract.py`

#### Scenario: A host that cannot make the sandbox
- **WHEN** `make test-bwrap` runs where `bwrap` is not installed
- **THEN** the tests skip with their cause and the target exits 0

### Requirement: The ast-grep rule tests run in the manual stage
The hook `ast-grep-test` of `.pre-commit-config.yaml` SHALL declare `stages: [pre-commit, manual]`, so that the stage `manual` of `make lint` and the `Static Analysis` check of CI run `ast-grep test --skip-snapshot-tests`.

#### Scenario: The stage manual runs the rule tests
- **WHEN** `uv run pre-commit run ast-grep-test --all-files --hook-stage manual` runs
- **THEN** pre-commit runs the hook `ast-grep-test` and exits 0, and the rule tests report no failure

#### Scenario: A rule with a wrong pattern fails the hook
- **WHEN** a rule of `.ast-grep/rules/` holds a pattern that its case in `.ast-grep/rule-tests/` does not match, and `uv run pre-commit run ast-grep-test --all-files --hook-stage manual` runs
- **THEN** the hook `ast-grep-test` fails and pre-commit exits 1
