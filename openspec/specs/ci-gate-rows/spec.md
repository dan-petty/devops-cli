# ci-gate-rows Specification

## Purpose
How `devops ci` checks committed files and the configuration of its tools in rows of its own, so that no pytest test starts ruff, ast-grep or kubectl to read a file, and so that a check runs once for the gate and not once for each pytest worker.

## Requirements

### Requirement: The bwrap row runs the sandbox contract suites where the host can make a sandbox
The `bwrap` row of `devops ci` SHALL run the bounded `pytest -m bwrap -n 0` contract suites after verifying `bwrap`, `prlimit`, and a fixed `bwrap` host probe without calling `HostSandbox.build_bwrap_args`. If a binary is missing or the probe exits nonzero, it SHALL skip cleanly (also in cache). If the probe times out, the row MUST fail with `timed_out=True` and `skipped=None`.

#### Scenario: A host that can make the sandbox
- **WHEN** `devops ci --only bwrap` runs and the fixed probe `bwrap --unshare-all --ro-bind / / -- true` exits 0
- **THEN** the row starts `uv run pytest -m bwrap -n 0 --timeout=60` with `tests/sandbox/test_host_sandbox.py` and `tests/ai/test_tool_executor_contract.py`

#### Scenario: A broken product sandbox command does not cause a skip
- **WHEN** `HostSandbox.build_bwrap_args` would produce failing arguments, the fixed probe exits 0, and the suite fails
- **THEN** the host check returns `None`, the row runs the suite without skipping, and the row fails

#### Scenario: A host that cannot make the sandbox
- **WHEN** `devops ci --only bwrap` runs and the fixed probe exits 1 with `bwrap: setting up uid map: Permission denied`
- **THEN** the row starts no test, the gate exits 0, and the output shows `[bwrap] skipped: bubblewrap cannot make a sandbox on this host: bwrap: setting up uid map: Permission denied`

#### Scenario: A fixed-probe timeout fails the row
- **WHEN** the fixed host probe raises `subprocess.TimeoutExpired`
- **THEN** `_execute_check_async` returns a `CheckResult` with `passed=False`, `skipped=None`, and `timed_out=True`, and the `bwrap` row exits 1 without showing `skipped`

#### Scenario: A cached verdict keeps the skip
- **WHEN** a full gate passed with the row skipped, and the gate runs again on the same tree
- **THEN** the cached summary shows the row as skipped and starts no command

### Requirement: A shard test row has its own bound
The `test` row of a shard run SHALL stop at `DEFAULT_CI_TEST_SHARD_TIMEOUT_SECONDS` (900 s), and the unsharded row SHALL keep the default bound. The coverage-index build SHALL stop at `DEFAULT_CI_COVERAGE_INDEX_TIMEOUT_SECONDS` (3600 s).

#### Scenario: A shard test row
- **WHEN** the test row runs with `--shard 2 --shards 4`
- **THEN** its `timeout_seconds` is 900 s and its timeout line names the row

#### Scenario: The unsharded test row
- **WHEN** the test row runs with no shard
- **THEN** its `timeout_seconds` is None and the run takes the default bound

#### Scenario: The index build
- **WHEN** `devops ci coverage --build-index` starts the suite
- **THEN** the run takes `DEFAULT_CI_COVERAGE_INDEX_TIMEOUT_SECONDS` of 3600 s

### Requirement: Each row of the check registry is a subcommand
Each row of `get_check_specs()` SHALL be a subcommand of `devops ci` named after the row, and a row with no hand-written command SHALL get a generated command that runs the same path as `devops ci --only <row>`: the same gate slot, the same telemetry and the same request plan of a narrowed run. The list of commands SHALL come from a static tuple of row names, and the module SHALL NOT call `get_check_specs()` while it imports.

#### Scenario: A row with no hand-written command
- **WHEN** The test runs the row constructs and the row hadolint, each with `--dry-run`.
- **THEN** Each run exits 0, and its request plan holds one request for each command of that row's check spec and no request of another row.

#### Scenario: A row with a hand-written command
- **WHEN** The test runs the lint row with `--dry-run`.
- **THEN** The run exits 0 and plans the fix command of the lint row, which is its hand-written command.

### Requirement: The static row tuple matches the registry
The static tuple of row names in `src/devops_cli/commands/ci.py` SHALL hold the same names, in the same order, as `get_check_specs()`, so that a row that is added, renamed or removed fails the test that compares the two lists.

#### Scenario: A row is added, renamed or removed
- **WHEN** The test compares the static tuple with the names that `get_check_specs()` returns.
- **THEN** The two lists are equal, and the test names the first name that differs.

### Requirement: `--only` and `--skip` select a set of rows
`--only` and `--skip` SHALL accept a comma-separated list and a repeated option, and SHALL select exactly the named rows.

#### Scenario: A comma-separated list of two rows
- **WHEN** The test runs the `ci` group with `--only constructs,openspec --dry-run`.
- **THEN** The run exits 0, and its request plan holds the commands of both rows and no command of another row.

#### Scenario: A repeated option
- **WHEN** The test runs the `ci` group with `--only constructs --only openspec --dry-run`.
- **THEN** The run exits 0, and its request plan holds the commands of both rows and no command of another row.

### Requirement: A wrong row name is a usage error with a close name
A row name that the registry does not hold MUST raise `BadParameter` from the option callback, with up to 3 close row names and the valid row names. The root group MUST record one usage error of kind `bad_value` with command path `ci`, and the run MUST exit 2.

#### Scenario: A misspelled row name of the only option
- **WHEN** The test runs the root CLI with `ci --only constructz`.
- **THEN** The run exits 2, its error text holds `constructs`, and the usage ledger holds one record of kind `bad_value` and command path `ci`.

#### Scenario: A misspelled row name of the skip option
- **WHEN** The test runs the root CLI with `ci --skip constructz`.
- **THEN** The run exits 2, and the usage ledger holds one record of kind `bad_value` and command path `ci`.

### Requirement: The help of the selection options names the rows
The help of `--only` and `--skip` MUST list the row names of the static tuple, so that a caller reads the valid names without a second command.

#### Scenario: A person reads the help of the group
- **WHEN** The test runs `devops ci --help`.
- **THEN** The help text of `--only` and of `--skip` holds each row name of the static tuple.

### Requirement: `devops ci run` is removed
`devops ci run` MUST NOT exist. The root group MUST report the word `run` as an unknown command and exit 2. The text of the removed command MUST NOT appear in `README.md`, in a file under `docs/` or `src/`, or in a test module other than the case that searches for it.

#### Scenario: The removed command
- **WHEN** The test runs the root CLI with `ci run`.
- **THEN** The run exits 2, and the usage ledger holds one record of kind `unknown_command` with command path `ci`.

#### Scenario: No other file names the removed command
- **WHEN** The test searches the tracked files with `git grep` and leaves its own module out.
- **THEN** The search finds no line.

### Requirement: The gate-slot metric description names no removed command
The description of the `CI_GATE_SLOT_WAIT` histogram SHALL be `Time a gate run waited for a free gate slot before its checks started`, which names no command and holds no removed command name.

#### Scenario: The description of the gate-slot histogram
- **WHEN** The test reads the description of `CI_GATE_SLOT_WAIT`.
- **THEN** The description equals `Time a gate run waited for a free gate slot before its checks started`.

### Requirement: The constructs row refuses the process-safety calls
The `constructs` row of `devops ci` SHALL report a violation for a `resource.setrlimit` call whose limit argument is `resource.RLIMIT_NPROC`, for `os.set_blocking` or `fcntl.fcntl` on a literal descriptor 0, 1 or 2 that sets it non-blocking, and for an `os.killpg` call outside the guard-holding functions of `src/devops_cli/core/process.py`. It SHALL report no violation for a literal descriptor above 2.

#### Scenario: A limit of RLIMIT_NPROC
- **WHEN** `devops ci --only constructs` runs on a module that calls `resource.setrlimit(resource.RLIMIT_NPROC, (0, 0))`
- **THEN** ast-grep reports one violation at the call

#### Scenario: A standard descriptor set non-blocking
- **WHEN** `devops ci --only constructs` runs on a module that calls `os.set_blocking(0, False)` and `fcntl.fcntl(1, fcntl.F_SETFL, os.O_NONBLOCK)`
- **THEN** ast-grep reports one violation at each call

#### Scenario: A descriptor above 2
- **WHEN** `devops ci --only constructs` runs on a module that calls `os.set_blocking(3, False)` and `fcntl.fcntl(3, fcntl.F_SETFL, os.O_NONBLOCK)`
- **THEN** ast-grep reports no violation

#### Scenario: A bare process-group signal
- **WHEN** `devops ci --only constructs` runs on a module that calls `os.killpg(os.getpgid(pid), signal.SIGTERM)` at module level
- **THEN** ast-grep reports one violation at the call

#### Scenario: A guarded process-group signal
- **WHEN** `devops ci --only constructs` runs on a module whose guard-holding function calls `os.killpg(pgid, sig)`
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

### Requirement: A row line shows the name that --only and --skip take

The `devops ci` gate SHALL print each row line with its literal name in square brackets, escaped
so that Rich markup does not consume it. The name SHALL be the same string that `--only` and
`--skip` accept. The completed, skipped, timed-out, cancelled and `python_version` lines SHALL
carry it.

#### Scenario: A completed row shows its name

- **WHEN** a row completes and the gate prints its line
- **THEN** the line holds `[<name>]` and Rich renders the name as literal text

#### Scenario: A skipped row shows its name

- **WHEN** a row is skipped
- **THEN** the line holds `[<name>] skipped: <cause>`

#### Scenario: The printed name selects the row

- **WHEN** a user passes the printed name to `--only`
- **THEN** the gate runs that row and prints the same name again

#### Scenario: A name holds markup characters

- **WHEN** a row name holds brackets
- **THEN** the printed line holds the literal name and reads no part of it as markup

### Requirement: The table holds a hadolint row that runs the pre-commit hook
The table of `devops ci` SHALL hold a row `hadolint` whose command runs `uv run pre-commit run hadolint --all-files`.

#### Scenario: The row is the hadolint pre-commit hook
- **WHEN** `devops ci --only hadolint --dry-run` runs
- **THEN** the plan shows `uv run pre-commit run hadolint --all-files`

### Requirement: The kube-linter row lints the product base
The check registry of `devops ci` SHALL hold a row `kube-linter` whose command is `uv run devops k8s lint k8s/devops`, so that the row lints the build of the product base with the checks of `.kube-linter.yaml`.

#### Scenario: The row runs the lint of the product base
- **WHEN** a test reads the check spec of the row `kube-linter`
- **THEN** its command is `uv run devops k8s lint k8s/devops`, and it has no other command

### Requirement: Each check over the budget is named
The gate SHALL print one over-budget finding that names each check whose duration is more than 300 s and states the 300 s budget.

#### Scenario: A slow typecheck step is named
- **WHEN** the typecheck step takes 320 s and the lint step takes 10 s in one run
- **THEN** the finding names the typecheck step and the 300 s budget, and it does not name the lint step

### Requirement: An over-budget check shows on the check page
The gate MUST print the over-budget finding as a GitHub Actions `::warning::` workflow command.

#### Scenario: A shard over the budget shows a warning
- **WHEN** a test shard takes 393 s and the gate prints its over-budget finding
- **THEN** the output line starts with `::warning::` and holds the check name, its duration and the 300 s budget

### Requirement: The test row asks for the 50 slowest tests
The test row SHALL pass `--durations=50` to pytest.

#### Scenario: The pytest arguments hold fifty durations
- **WHEN** the test row builds its pytest arguments
- **THEN** the arguments hold `--durations=50` and hold no `--durations=10`

### Requirement: A run inside the budget prints no finding
The gate MUST print no over-budget finding when every check takes 300 s or less.

#### Scenario: A run at the budget is quiet
- **WHEN** every check takes 300 s or less
- **THEN** the output holds no over-budget finding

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

### Requirement: The hooks row runs the manual stage
The `hooks` row of `devops ci` SHALL run `uv run pre-commit run --all-files --hook-stage manual --show-diff-on-failure` and SHALL sit after the `hadolint` row in `get_check_specs()` and in `CONST_CI_CHECK_ROW_NAMES`. The help text of the row SHALL state that a local run changes files. The help of `devops ci --check` SHALL state that the `hooks` row still changes files.

#### Scenario: The registry holds the hooks row
- **WHEN** A test reads `get_check_spec` and `CHECK_ROW_NAMES` in `src/devops_cli/commands/ci.py`
- **THEN** The command of the row is `uv run pre-commit run --all-files --hook-stage manual --show-diff-on-failure`, and `CHECK_ROW_NAMES` names `hooks` directly after `hadolint`

#### Scenario: A failed hook prints its diff
- **WHEN** The `hooks` row runs and a hook changes a tracked file
- **THEN** The row exits non-zero and prints the diff of that file, because its command holds `--show-diff-on-failure`

#### Scenario: The help of the row states a local change
- **WHEN** A test reads the help that `_row_command` gives the `hooks` row through the `_ROW_HELP` map in `src/devops_cli/commands/ci.py`
- **THEN** The help states that a local run changes files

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

### Requirement: Copilot setup workflow covers every setup input
The `push.paths` and `pull_request.paths` triggers of `.github/workflows/copilot-setup-steps.yml` SHALL list `.github/workflows/copilot-setup-steps.yml`, `.github/actions/devtools-commands/**`, `.devcontainer/Dockerfile`, `.github/actions/setup-toolchain/**`, `uv.lock`, `pyproject.toml`, `.node-version`, `package.json`, `package-lock.json`, and `.pre-commit-config.yaml`, with a comment directly above each path naming the step that reads it and why a change starts a run.

#### Scenario: Workflow checks verify every setup input
- **WHEN** `uv run devops ci --check --only actionlint,zizmor,docs` runs on the workflow
- **THEN** all checks pass on `.github/workflows/copilot-setup-steps.yml`

### Requirement: The constructs row scans the docs theme tree
The constructs row SHALL scan the docs theme tree with the color literal rule, and that rule SHALL hold no ignores entry.

#### Scenario: The scan roots, the rule files and the rule
- **WHEN** A developer runs `uv run ast-grep scan docs/assets/css/site` with a color literal in a CSS file of that folder, and again with the committed theme CSS
- **THEN** The first run reports the literal, the second reports 0 findings, the scan roots of the constructs row hold the docs theme folder, and the rule holds no ignores key
