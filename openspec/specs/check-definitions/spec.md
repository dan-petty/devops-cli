# check-definitions Specification

## Purpose

Each static check of the repository has one definition, a hook of `.pre-commit-config.yaml` that calls its tool, and the Makefile targets and the CI jobs run that definition, so a local result and a CI result agree.

## Requirements

### Requirement: pre-commit holds each static check
Each static check of the repository SHALL run as a hook of `.pre-commit-config.yaml`, which calls its tool directly. The stage `manual` SHALL hold every static check, and `make lint` and the job `Static Analysis` SHALL run it with `pre-commit run --all-files --hook-stage manual`.

#### Scenario: Each static stage passes
- **WHEN** a person runs `make lint`
- **THEN** the command exits 0 and its log names the hook of each static check

### Requirement: The OpenSpec hook runs the validator directly
The hook `openspec-validate` SHALL run `openspec validate --all --strict` and SHALL end within 5 minutes.

#### Scenario: The hook passes on a loaded host
- **WHEN** a person runs `pre-commit run openspec-validate --all-files --hook-stage manual`
- **THEN** the command exits 0 and its log holds no exit 124

### Requirement: The pre-push hooks stay under the limit of the agent shell
Each hook of the stage `pre-push` SHALL run under coreutils `timeout`, and the limits and the rest of a push SHALL add up to less than 120 seconds.

#### Scenario: The limits add up
- **WHEN** the test `test_the_pre_push_hooks_end_before_the_agent_shell_limit` runs
- **THEN** it passes

### Requirement: The Makefile holds the targets of a developer and of CI
The Makefile SHALL hold the targets `install`, `lint`, `test`, `test-bwrap`, `test-openspec` and `build`. `make test` SHALL accept `SHARD` and `SHARDS`, and with `SHARDS` above 1 it SHALL pass the test files of that shard to pytest and check no coverage floor.

#### Scenario: A shard names its test files
- **WHEN** a person runs `make -n test SHARD=2 SHARDS=6`
- **THEN** the command shows one `pytest` call with the test files of shard 2 and with `--cov-fail-under=0`

#### Scenario: The openspec target runs the contract cases
- **WHEN** a person runs `make -n test-openspec`
- **THEN** the command shows `openspec_contract` selection on `tests/openspec/test_openspec_contract.py`

### Requirement: The check jobs of CI run the hooks and the targets
The jobs `Static Analysis` and `Tests & Coverage` of `.github/workflows/ci.yml` SHALL run `make lint`, `make test-bwrap`, `make test-openspec` and `make test`.

#### Scenario: The check jobs show the hooks and the targets
- **WHEN** a person opens the run of `ci.yml` on a pull request
- **THEN** the `Static Analysis` log shows `pre-commit run --all-files`, `make test-bwrap` and `make test-openspec`, and the test jobs show `make test`

### Requirement: The Ruff caps stay
`pyproject.toml` SHALL keep `max-complexity = 10` and `max-nested-blocks = 4`, and the hook `ruff-check` SHALL read `pyproject.toml` only.

#### Scenario: The caps stay
- **WHEN** a person runs `uv run pytest tests/commands/test_ruff_complexity_cap.py`
- **THEN** the command exits 0

### Requirement: Ruff refuses a new swallowed error
The hook `ruff-check` SHALL apply Ruff's `BLE001`, `S110` and `S112` to each Python file of the repository. `[tool.ruff.lint.per-file-ignores]` of `pyproject.toml` SHALL hold no entry for these rules, and each line that had a hit when #8409 selected them SHALL carry a `# noqa` with the codes that it had. The advisory of `devops review` SHALL report a new hit in each file. `RUF100` SHALL report a `# noqa` whose hit is gone, and the `--fix` of the hook SHALL remove it.

#### Scenario: A new module swallows an error
- **WHEN** a person runs `uv run ruff check --config pyproject.toml --stdin-filename src/devops_cli/new_module.py -` on a module with a `try` block whose `except Exception` holds only `pass`
- **THEN** Ruff reports `BLE001` and `S110` and exits 1

#### Scenario: A blind except in a file that had a hit
- **WHEN** a person runs `uv run ruff check --config pyproject.toml --stdin-filename src/devops_cli/github/secrets.py -` on a module with a `try` block whose `except Exception` holds only `pass`
- **THEN** Ruff reports `BLE001` and `S110` and exits 1

#### Scenario: The advisory of a review reports a new blind except
- **WHEN** a person runs `uv run ruff check --output-format=sarif --extend-select=BLE001 --stdin-filename src/devops_cli/github/secrets.py -` on that module, as the Ruff scanner of `devops review` builds its command
- **THEN** the SARIF holds a `BLE001` result at line 3

#### Scenario: A noqa whose hit is gone
- **WHEN** a person runs `uv run ruff check --config pyproject.toml --select RUF100` on a file whose line `x = 1  # noqa: BLE001` has no hit
- **THEN** Ruff reports the unused `# noqa` and exits 1, and `uv run ruff check --config pyproject.toml --select RUF100 --fix` removes it

#### Scenario: The tree passes
- **WHEN** a person runs `uv run pre-commit run ruff-check --all-files`
- **THEN** the command exits 0

### Requirement: Ruff checks the log calls
The hook `ruff-check` SHALL apply Ruff's `LOG`, `G004`, `PLE1205` and `PLE1206` to each Python file of the repository, with no file ignored.

#### Scenario: A log message is an f-string
- **WHEN** a person runs `uv run ruff check --config pyproject.toml --stdin-filename src/devops_cli/new_module.py -` on a module that calls `log.warning(f"failed: {exc}")`
- **THEN** Ruff reports `G004` and exits 1

### Requirement: The manual pint hook passes
The repository SHALL hold `.pint.hcl` with a relaxed parser matching `k8s/devops/monitoring/prometheus-rules-values.yaml` and a `repo: local` pre-commit hook `pint` that runs `pint --offline lint k8s/devops/monitoring/prometheus-rules-values.yaml` in the stage `manual`, with `pass_filenames: false` and a `files` pattern that matches the values file and `.pint.hcl`.

#### Scenario: Offline pint hook runs on the product alert rules
- **WHEN** `uv run pre-commit run pint --hook-stage manual --all-files` runs with the devtools `pint` on PATH
- **THEN** the command exits 0 on a valid rule file and exits non-zero naming the rule when an `expr` is broken

### Requirement: The devtools-bin stage and Static Analysis copy pint
The `devtools-bin` stage of `.devcontainer/Dockerfile` MUST copy `/usr/local/bin/pint` from `devtools`, and the `Static Analysis` job in `.github/workflows/ci.yml` MUST list `pint` in the `commands` of the step that copies the devtools tools.

#### Scenario: Workflow and Dockerfile lint pass
- **WHEN** `actionlint` and `zizmor` validate `.github/workflows/ci.yml` and `Static Analysis` runs `make lint`
- **THEN** all checks exit 0 and the `Static Analysis` log shows the `pint` hook passed

### Requirement: The ast-grep hook runs its files in one invocation
The hook `ast-grep-scan` of `.pre-commit-config.yaml` SHALL set `require_serial: true` and SHALL keep the `timeout` guard of its entry, so pre-commit starts the tool once over the files of the hook instead of once for each batch of them.

#### Scenario: The hook passes over all files
- **WHEN** a person runs `uv run pre-commit run ast-grep-scan --all-files --hook-stage manual`
- **THEN** the command exits 0 and its log holds no `exit code: 124`

### Requirement: The kubeconform hook keeps its schemas
The hook `kubeconform` of `.pre-commit-config.yaml` SHALL keep each downloaded schema in a cache folder and SHALL ask only the location that holds the schema of a group. The job `Static Analysis` SHALL restore this folder between its runs. A resource with no schema SHALL fail the hook.

#### Scenario: The schema host does not answer
- **WHEN** the cache folder holds the schema of each kind of `k8s/devops`, and a person runs `HTTPS_PROXY=http://127.0.0.1:1 NO_PROXY=github.com uv run pre-commit run kubeconform --all-files --hook-stage manual`
- **THEN** the hook passes

#### Scenario: An empty cache and no schema host
- **WHEN** the same command runs with `XDG_CACHE_HOME` set to an empty folder
- **THEN** the hook fails and names each schema that it could not download

#### Scenario: A wrong field
- **WHEN** a manifest of `k8s/devops` holds a field that its schema does not name
- **THEN** the hook fails and names the resource and the field

### Requirement: A push, a pull request or a person starts the CI workflow
The workflow `.github/workflows/ci.yml` SHALL run on a push to `main`, on a pull request into `main` and on a manual run. No other event SHALL start it.

#### Scenario: The events of the last runs
- **WHEN** a person runs `devops gh run list -w ci.yml -L 200 --json event`
- **THEN** each event is `push`, `pull_request` or `workflow_dispatch`
