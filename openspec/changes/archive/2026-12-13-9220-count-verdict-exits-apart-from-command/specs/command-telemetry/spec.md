## RENAMED Requirements

- FROM: `### Requirement: A usage error counts as a failed command`
- TO: `### Requirement: A usage error counts with the status usage`

## MODIFIED Requirements

### Requirement: A usage error counts with the status usage

`devops_cli_command_total` SHALL count a command that stops on a usage error of Typer one time, with the status `usage`.

#### Scenario: An unexpected extra argument is counted

- **WHEN** a person runs `devops config set <key> <value> <extra>`
- **THEN** `devops_cli_command_total` has one point with the `command` `config` and the `status` `usage`

### Requirement: A command that reports its own failure counts once and records its exit code

When a delegated devops command reports its own failure and exits with a non-zero code, and the exit is no verdict exit and no usage error, `devops_cli_command_total` SHALL count the command one time with the status `error`. The command span SHALL record that code in `cli.exit_code` and the status `error` in `cli.status`. `devops` SHALL exit with that code and SHALL log one record of level INFO with no traceback for the exit.

#### Scenario: A command prints its error and exits 2

- **WHEN** a delegated command prints its error and exits with the code 2, with no verdict exit
- **THEN** `devops_cli_command_total` has one point with the `command` of the command and the `status` `error`
- **AND** the command span records the `cli.exit_code` `2` and the `cli.status` `error`
- **AND** `devops` exits with the code 2, and logs one INFO record with no traceback for the exit

#### Scenario: A command ends with a verdict exit

- **WHEN** a delegated command ends with a verdict exit with the code 2
- **THEN** `devops_cli_command_total` has one point with the `command` of the command and the `status` `verdict`
- **AND** the command span records the `cli.exit_code` `2` and the `cli.status` `verdict`
- **AND** `devops` exits with the code 2

### Requirement: The sub-command histogram names the command group and the sub-command

`devops_cli_subcommand_duration_seconds` SHALL hold the command group in the label `command`, the command path below `devops` in the label `sub_command`, `ok`, `verdict`, `usage` or `error` in the label `status`, and the caller in the label `caller`. A command with no command group above it SHALL name itself in `command` and `sub_command`.

#### Scenario: A sub-command of a command group

- **WHEN** a person runs `devops <group> set <key> <value>` with telemetry export on
- **THEN** `devops_cli_subcommand_duration_seconds` has one point with the `command` `<group>`, the `sub_command` `<group> set`, the `status` `ok` and the `caller` `person`

#### Scenario: A command with no group

- **WHEN** a command `alone` runs with no command group above it
- **THEN** `devops_cli_subcommand_duration_seconds` has one point with the `command` `alone` and the `sub_command` `alone`

### Requirement: A group body sends the sub-command histogram point

A command group that runs its own body with no sub-command SHALL send one point to `devops_cli_subcommand_duration_seconds`, with the group in `command` and in `sub_command` and `ok`, `verdict`, `usage` or `error` in `status`. A run with a sub-command SHALL send one point from that sub-command, and the group body SHALL send none.

#### Scenario: A group with no sub-command

- **WHEN** `devops gh` runs its body
- **THEN** the histogram has one point with `command` `gh`, `sub_command` `gh` and `status` `ok`

#### Scenario: A group with a sub-command

- **WHEN** `devops gh api user` runs
- **THEN** the histogram has one point with `command` `gh` and `sub_command` `gh api`

#### Scenario: A group body that fails

- **WHEN** the body of `devops gh` exits 1
- **THEN** its point holds `status` `error`

## ADDED Requirements

### Requirement: A verdict exit records the status verdict

A command that ends with a verdict exit SHALL record `status="verdict"` on `devops_cli_command_total` and on `devops_cli_subcommand_duration_seconds`, and `verdict` in `cli.status` of the command span. A verdict exit is the exit of a command that reports a check result, such as a blocker, a pending check, a draft or a timeout, and it is not a command error.

#### Scenario: A command raises a verdict exit

- **WHEN** a test runs a command that raises a verdict exit with code 2
- **THEN** `devops_cli_command_total` and `devops_cli_subcommand_duration_seconds` each hold one point with the `status` `verdict`

### Requirement: A plain non-zero exit records the status error

A command that ends with a non-zero exit that is not a verdict exit and not a usage error of Typer SHALL record `status="error"` on both command instruments.

#### Scenario: A command exits 1 with no verdict and no usage error

- **WHEN** a test runs a command that exits 1 with no verdict exit and no usage error
- **THEN** `devops_cli_command_total` and `devops_cli_subcommand_duration_seconds` each hold one point with the `status` `error`

### Requirement: Both command instruments carry the caller label

`devops_cli_command_total` and `devops_cli_subcommand_duration_seconds` SHALL carry the label `caller` with the value of `usage_caller()`: `person`, `agent`, `ci` or `mcp`. The value SHALL be read once for each process.

#### Scenario: Two processes share one instance and name two callers

- **WHEN** two processes with the same `service.instance.id` record a command, one as `agent` and one as `person`
- **THEN** the two points lie in two series that differ in `caller`

### Requirement: The command total carries the version label

`devops_cli_command_total` SHALL carry the label `version` with the release of the running build. The metric Resource SHALL NOT hold `service.version`.

#### Scenario: A build of a shared instance names its version

- **WHEN** a process with `service.instance.id=devops-cli-job` records a command
- **THEN** its `devops_cli_command_total` point holds a non-empty `version`, and the metric Resource holds no `service.version`

### Requirement: The command instrument descriptions name the status values

The descriptions of `devops_cli_command_total` and `devops_cli_subcommand_duration_seconds` SHALL name `ok`, `verdict`, `usage` and `error`, and the command total SHALL also name `terminated`. `uv run devops docs generate` SHALL write those descriptions to `docs/TELEMETRY.md`.

#### Scenario: The generated page names each status

- **WHEN** `uv run devops docs generate` runs
- **THEN** `docs/TELEMETRY.md` names each status in the description of each instrument, and `git diff --exit-code docs/` exits 0
