# Delta for roadmap-implement-step/shell

## ADDED Requirements

### Requirement: Forward a usage error from the step shell
The implement step SHALL forward each valid usage-error ledger record from the scratch `home` to the job telemetry (`cli_usage_error` log record and `devops_cli_usage_error_total` counter) with the caller `agent` and the agent tool `devops_implement`.

#### Scenario: Wrong devops form in a step shell
- **WHEN** a test runs a step whose shell call records a `devops ci constructz` usage error in the ledger under the scratch `home`
- **THEN** the job telemetry receives one `cli_usage_error` log record with `usage.caller="agent"`, `usage.agent_tool="devops_implement"`, and `usage.kind="unknown_command"`, and one `devops_cli_usage_error_total` increment

### Requirement: Keep the sandbox environment unchanged
The implement step MUST add no variable to the child shell environment returned by `shell_environment`.

#### Scenario: Child environment keys
- **WHEN** a test calls `shell_environment(home, source)` without broker configuration
- **THEN** the returned mapping holds only the existing base keys and holds no `OTEL_` or ledger-path key

### Requirement: Drain the ledger after each command
The implement step SHALL drain the usage-error ledger after each shell tool call and once at the end of the step, reading only complete newline-terminated lines from a byte offset and resetting the offset if the file shrinks.

#### Scenario: Two drains after two shell calls
- **WHEN** a test writes one complete ledger line and one partial line on the first call, drains, then completes the partial line and adds a second complete line before the second drain
- **THEN** the first drain emits one record, the second drain emits two records (each emitted once), and no partial line is emitted prematurely

### Requirement: Drop an unknown ledger field
The implement step SHALL drop a ledger line that does not parse as a JSON object, holds a field not defined by `UsageErrorRecord`, or fails `UsageErrorRecord` validation, and SHALL count each dropped line.

#### Scenario: Ledger line with an unknown field
- **WHEN** a test gives the drainer a ledger line containing an extra field not defined on `UsageErrorRecord`
- **THEN** no usage-error telemetry is emitted for that line and the drainer increments its dropped count

### Requirement: Keep argument values out of the record
The forwarded usage-error record MUST hold only schema fields sanitized via CLI-name validation and MUST hold no argument value.

#### Scenario: Ledger line with an argument value
- **WHEN** a test gives the drainer a ledger line whose `name` field holds an argument value that is not a valid CLI name
- **THEN** the emitted `cli_usage_error` log record sets `usage.name` to `<value>` and no field holds the argument value
