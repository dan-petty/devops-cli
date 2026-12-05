## ADDED Requirements

### Requirement: The target make test-bwrap runs the sandbox contract suites
The target `make test-bwrap` SHALL run the `pytest -m bwrap -n 0 --timeout=60` contract suites `tests/sandbox/test_host_sandbox.py` and `tests/ai/test_tool_executor_contract.py`. A test SHALL skip where `bwrap` is not installed or cannot make a sandbox.

#### Scenario: A host that can make the sandbox
- **WHEN** `make test-bwrap` runs
- **THEN** it starts `uv run --no-sync pytest -m bwrap -n 0 --timeout=60` with `tests/sandbox/test_host_sandbox.py` and `tests/ai/test_tool_executor_contract.py`

#### Scenario: A host that cannot make the sandbox
- **WHEN** `make test-bwrap` runs where `bwrap` is not installed
- **THEN** the tests skip with their cause and the target exits 0

## MODIFIED Requirements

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

### Requirement: Copilot setup workflow covers every setup input
The `push.paths` and `pull_request.paths` triggers of `.github/workflows/copilot-setup-steps.yml` SHALL list `.github/workflows/copilot-setup-steps.yml`, `.github/actions/devtools-commands/**`, `.devcontainer/Dockerfile`, `.github/actions/setup-toolchain/**`, `uv.lock`, `pyproject.toml`, `.node-version`, `package.json`, `package-lock.json`, and `.pre-commit-config.yaml`, with a comment directly above each path naming the step that reads it and why a change starts a run.

#### Scenario: Workflow checks verify every setup input
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files && uv run pre-commit run docs-check --hook-stage manual --all-files` runs on the workflow
- **THEN** all checks pass on `.github/workflows/copilot-setup-steps.yml`

### Requirement: The constructs row scans the docs theme tree
The hook `ast-grep-scan` SHALL scan the docs theme tree with the color literal rule, and that rule SHALL hold no ignores entry.

#### Scenario: The scan roots, the rule files and the rule
- **WHEN** A developer runs `uv run ast-grep scan docs/assets/css/site` with a color literal in a CSS file of that folder, and again with the committed theme CSS
- **THEN** The first run reports the literal, the second reports 0 findings, the scan roots of `sgconfig.yml` hold the docs theme folder, and the rule holds no ignores key

## REMOVED Requirements

### Requirement: The bwrap row runs the sandbox contract suites where the host can make a sandbox
**Reason**: The requirement is rewritten for the hooks and targets that replace `devops ci` (#8042), and its scenarios change with it.
**Migration**: See the added requirement "The target make test-bwrap runs the sandbox contract suites".

### Requirement: A shard test row has its own bound
**Reason**: The requirement describes a part of `devops ci`, which is deleted (#8042).
**Migration**: The hooks of `.pre-commit-config.yaml` and the targets of the Makefile hold each check that this requirement named.

### Requirement: Each row of the check registry is a subcommand
**Reason**: The requirement describes a part of `devops ci`, which is deleted (#8042).
**Migration**: The hooks of `.pre-commit-config.yaml` and the targets of the Makefile hold each check that this requirement named.

### Requirement: The static row tuple matches the registry
**Reason**: The requirement describes a part of `devops ci`, which is deleted (#8042).
**Migration**: The hooks of `.pre-commit-config.yaml` and the targets of the Makefile hold each check that this requirement named.

### Requirement: `--only` and `--skip` select a set of rows
**Reason**: The requirement describes a part of `devops ci`, which is deleted (#8042).
**Migration**: The hooks of `.pre-commit-config.yaml` and the targets of the Makefile hold each check that this requirement named.

### Requirement: A wrong row name is a usage error with a close name
**Reason**: The requirement describes a part of `devops ci`, which is deleted (#8042).
**Migration**: The hooks of `.pre-commit-config.yaml` and the targets of the Makefile hold each check that this requirement named.

### Requirement: The help of the selection options names the rows
**Reason**: The requirement describes a part of `devops ci`, which is deleted (#8042).
**Migration**: The hooks of `.pre-commit-config.yaml` and the targets of the Makefile hold each check that this requirement named.

### Requirement: `devops ci run` is removed
**Reason**: The requirement names `devops ci`, which is deleted (#8042).
**Migration**: Each static check is a hook of `.pre-commit-config.yaml`, and each build or test run is a target of the Makefile.

### Requirement: The gate-slot metric description names no removed command
**Reason**: The requirement describes a part of `devops ci`, which is deleted (#8042).
**Migration**: The hooks of `.pre-commit-config.yaml` and the targets of the Makefile hold each check that this requirement named.

### Requirement: A row line shows the name that --only and --skip take
**Reason**: The requirement describes a part of `devops ci`, which is deleted (#8042).
**Migration**: The hooks of `.pre-commit-config.yaml` and the targets of the Makefile hold each check that this requirement named.

### Requirement: The table holds a hadolint row that runs the pre-commit hook
**Reason**: The requirement describes a part of `devops ci`, which is deleted (#8042).
**Migration**: The hooks of `.pre-commit-config.yaml` and the targets of the Makefile hold each check that this requirement named.

### Requirement: The kube-linter row lints the product base
**Reason**: The requirement describes a part of `devops ci`, which is deleted (#8042).
**Migration**: The hooks of `.pre-commit-config.yaml` and the targets of the Makefile hold each check that this requirement named.

### Requirement: Each check over the budget is named
**Reason**: The requirement describes a part of `devops ci`, which is deleted (#8042).
**Migration**: The hooks of `.pre-commit-config.yaml` and the targets of the Makefile hold each check that this requirement named.

### Requirement: An over-budget check shows on the check page
**Reason**: The requirement describes a part of `devops ci`, which is deleted (#8042).
**Migration**: The hooks of `.pre-commit-config.yaml` and the targets of the Makefile hold each check that this requirement named.

### Requirement: The test row asks for the 50 slowest tests
**Reason**: The requirement describes a part of `devops ci`, which is deleted (#8042).
**Migration**: The hooks of `.pre-commit-config.yaml` and the targets of the Makefile hold each check that this requirement named.

### Requirement: A run inside the budget prints no finding
**Reason**: The requirement describes a part of `devops ci`, which is deleted (#8042).
**Migration**: The hooks of `.pre-commit-config.yaml` and the targets of the Makefile hold each check that this requirement named.

### Requirement: The hooks row runs the manual stage
**Reason**: The requirement describes a part of `devops ci`, which is deleted (#8042).
**Migration**: The hooks of `.pre-commit-config.yaml` and the targets of the Makefile hold each check that this requirement named.
