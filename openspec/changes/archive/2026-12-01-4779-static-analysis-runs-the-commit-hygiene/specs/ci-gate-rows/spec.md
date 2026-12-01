## ADDED Requirements

### Requirement: The table holds a hooks row that runs the manual stage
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

### Requirement: The manual stage runs the nine hygiene hooks
The file `.pre-commit-config.yaml` SHALL give `trailing-whitespace`, `end-of-file-fixer`, `mixed-line-ending`, `check-yaml`, `detect-private-key`, `check-merge-conflict`, `check-toml`, `check-json` and `ruff-format` the stages `[pre-commit, manual]`, and `check-added-large-files` the stages `[pre-commit]`. The `manual` stage MUST NOT run `ruff-check` or `check-added-large-files`, and the `pre-push` stage MUST NOT run a hook before `branch-current`.

#### Scenario: The manual stage names the nine hooks and neither unsafe hook
- **WHEN** `uv run devops ci --check --only hooks` runs on the default branch
- **THEN** The row exits 0, its output names each of the nine hooks, and it names neither `ruff check` nor `check for added large files`

### Requirement: The tooling cache restores the pre-commit hook environments
The default `tooling-cache-paths` of `.github/actions/setup-toolchain/action.yml` SHALL hold `~/.cache/pre-commit`, and the key of that cache SHALL include the content of `.pre-commit-config.yaml`. A Static Analysis run that restores the cache SHALL keep the `hooks` row within 10 s.

#### Scenario: The workflow and the action validate
- **WHEN** `uv run devops ci --check --only actionlint,zizmor` validates `.github/workflows/ci.yml` and `.github/actions/setup-toolchain/action.yml`
- **THEN** The command exits 0

#### Scenario: A warm cache keeps the row within 10 s
- **WHEN** The Static Analysis job runs a second time and `.github/actions/setup-toolchain/action.yml` restores the tooling cache of the first run
- **THEN** `uv run devops ci --check --only hooks` in that job exits 0 in at most 10 s
