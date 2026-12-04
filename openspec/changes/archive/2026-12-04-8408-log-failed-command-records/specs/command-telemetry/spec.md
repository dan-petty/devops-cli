## MODIFIED Requirements

### Requirement: Warning and error logs are exported via OTLP with trace correlation
When telemetry is enabled, log records of level WARNING and above, and the INFO records of the loggers `devops_cli.roadmap.job_result` and `devops_cli.command_result`, SHALL be exported to the collector's `/v1/logs` endpoint carrying the active `trace_id` and `span_id`. The INFO records of each other logger SHALL NOT be exported. No exported log payload SHALL contain prompt or reply text.

#### Scenario: A warning is logged during command execution
- **WHEN** a command executes an active trace span and emits a warning log
- **THEN** the log record is exported to `/v1/logs` with `severityText` `WARN`
- **AND** the log record carries the active `traceId` and `spanId`
- **AND** the payload contains no prompt or reply preview text

#### Scenario: A failed command logs an error with trace context
- **WHEN** a command fails with an unhandled exception
- **THEN** an error log is exported to `/v1/logs` with `severityText` `ERROR`
- **AND** the log record carries the active `traceId` and `spanId`

#### Scenario: The record of a reported failure is exported at INFO
- **WHEN** a delegated command reports its own failure and exits with a non-zero code
- **THEN** its record on the logger `devops_cli.command_result` is exported to `/v1/logs` with `severityText` `INFO`
- **AND** the log record carries the `traceId` of the command span

### Requirement: A command that reports its own failure counts once and records its exit code
When a delegated devops command reports its own failure and exits with a non-zero code, `devops_cli_command_total` SHALL count the command one time with the status `error`. The command span SHALL record that code in `cli.exit_code` and the status `error` in `cli.status`. `devops` SHALL exit with that code and SHALL log one record of level INFO with no traceback for the exit.

#### Scenario: A command prints its error and exits 2
- **WHEN** a delegated command prints its error and exits with the code 2
- **THEN** `devops_cli_command_total` has one point with the `command` of the command and the `status` `error`
- **AND** the command span records the `cli.exit_code` `2` and the `cli.status` `error`
- **AND** `devops` exits with the code 2, and logs one INFO record with no traceback for the exit

## ADDED Requirements

### Requirement: A failed command leaves one record that names its command path
When a delegated devops command ends with a non-zero exit code, `devops` SHALL log one record on the logger `devops_cli.command_result`. The record SHALL hold the command group in `cli.command`, the Click command path of the last command that started in `cli.command_path` (`devops <group>` when none started), the exit code in `cli.exit_code` and `error.type`. It SHALL carry the trace id of the command span and SHALL hold no argument value.

#### Scenario: A pass-through of gh fails
- **WHEN** `devops gh issue view 999999999` runs and `gh` exits with the code 1
- **THEN** one INFO record holds the `cli.command` `gh`, the `cli.command_path` `devops gh issue view`, the `cli.exit_code` `1` and the `error.type` `_OTHER`
- **AND** the record carries the `traceId` of the span `cli.gh`
- **AND** no exported record holds `999999999`

#### Scenario: A command succeeds or stops on a usage error
- **WHEN** a command ends with the exit code 0, or stops on a usage error with the exit code 2
- **THEN** no record on the logger `devops_cli.command_result` is exported

### Requirement: The record of a failed command names the class of its error
`error.type` of the record of a failed command SHALL be the class name of the error that ended the command. For an exit that the command raised from an error or while it handled an error, it SHALL be the class name of that error. For an exit with no such error, it SHALL be `_OTHER`.

#### Scenario: A domain error ends a command
- **WHEN** a command raises a `DevOpsCLIError` subclass with the exit code 7
- **THEN** one INFO record holds the `cli.exit_code` `7` and the name of that subclass in `error.type`
- **AND** no exported record holds the value of the argument of the command

#### Scenario: A command exits after it handles an error
- **WHEN** a command of a nested group handles a `TimeoutError` and raises `typer.Exit(3)` from it
- **THEN** one INFO record holds the command path with the group, the nested group and the command, the `cli.exit_code` `3` and the `error.type` `TimeoutError`

#### Scenario: A command calls sys.exit after it handles an error
- **WHEN** a command handles a `ValueError` and calls `sys.exit(4)`
- **THEN** one INFO record holds the `cli.exit_code` `4` and the `error.type` `ValueError`

#### Scenario: An interrupt ends a command
- **WHEN** a `KeyboardInterrupt` (Ctrl-C) ends a command
- **THEN** one INFO record holds the `cli.exit_code` `130` and the `error.type` `KeyboardInterrupt`

### Requirement: The level of the record of a failed command shows who must act
The record of a failed command SHALL have the level INFO when the command reported its own failure, because its caller has the error and the exit code. It SHALL have the level ERROR, with the traceback of the error, when an exception that no command handled ended the command.

#### Scenario: An exception that no command handles
- **WHEN** a command raises a `ValueError` that no code handles
- **THEN** one ERROR record holds the `cli.exit_code` `1`, the `error.type` `ValueError` and the traceback of the error
