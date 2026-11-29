# security-scan-surface Specification

## Purpose

Defines the `devops scan` command and module surface after removing the redundant policy suppression engine (`suppression.py`) and dependency remediation planner (`devops scan fix`) in favor of `.trivyignore.yaml` and Renovate (#7505).

## Requirements

### Requirement: Suppression module removed
The `devops_cli.security` package SHALL not provide the `suppression` module.

#### Scenario: Suppression module import fails
- **WHEN** A test imports `devops_cli.security.suppression` with `importlib.import_module`
- **THEN** The import raises `ModuleNotFoundError`

### Requirement: Suppress option removed
The `devops scan` commands SHALL reject the `--suppress` option.

#### Scenario: Suppress option is unknown
- **WHEN** A test invokes `devops scan report --suppress policy.yaml` through the CLI runner
- **THEN** The CLI exits non-zero and reports that `--suppress` is not a valid option

### Requirement: Dependency remediator module removed
The `devops_cli.security` package SHALL not provide the `dependency_remediator` module.

#### Scenario: Dependency remediator import fails
- **WHEN** A test imports `devops_cli.security.dependency_remediator` with `importlib.import_module`
- **THEN** The import raises `ModuleNotFoundError`

### Requirement: Scan fix command removed
The `devops scan` group SHALL not provide the `fix` command.

#### Scenario: Scan fix command is absent
- **WHEN** A test invokes `devops scan fix` through the CLI runner
- **THEN** The CLI exits non-zero and reports that the command does not exist

### Requirement: Scan report keeps findings without a policy
The `devops scan report` command SHALL report the same findings when no suppression policy exists.

#### Scenario: Report with no suppression policy
- **WHEN** A test imports `devops_cli.security.pipeline` and runs the report path with a stub scanner that returns one finding and no policy file
- **THEN** The import succeeds and the report output contains that finding

### Requirement: Documentation drops removed scan features
The user documentation and the CLI reference SHALL not name `devops scan fix` or `--suppress`.

#### Scenario: Documentation scan finds no removed feature
- **WHEN** Generated CLI and MCP reference docs are built and checked outside `docs/adr/`
- **THEN** Neither `devops scan fix` nor `--suppress` appears
