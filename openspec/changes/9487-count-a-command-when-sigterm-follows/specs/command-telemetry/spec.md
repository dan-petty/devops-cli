# Spec Delta

## MODIFIED Requirements

### Requirement: A SIGTERM that ends the process counts the command in flight once

When SIGTERM ends the process with the default action and a command is in flight, the CLI SHALL export one `devops_cli_command_total` point and one `devops_cli_command_duration_seconds` point for that command. The CLI SHALL export both before the process stops. When the handler counts the exit, the total point SHALL have `status="terminated"`.

A command whose exit that handler recorded, or that counted its own exit before that handler ran, SHALL add no second count.

#### Scenario: The streamable HTTP MCP server

- **WHEN** a `devops mcp serve --transport streamable-http` process that is not PID 1 answers `/healthz` and then receives SIGTERM
- **THEN** the collector that the process exports to holds `devops_cli_command_total` with `command="mcp"` and `status="terminated"`, and one `devops_cli_command_duration_seconds` point for `mcp`

#### Scenario: The Service serve path

- **WHEN** the `UvicornStarter` path of `devops serve` runs in a process that is not PID 1, answers `/healthz` and then receives SIGTERM
- **THEN** the collector holds `devops_cli_command_total` with `command="serve"` and `status="terminated"`

#### Scenario: The stdio MCP server that uvicorn does not run

- **WHEN** SIGTERM ends a `devops mcp serve --transport stdio` process
- **THEN** the collector holds exactly one `devops_cli_command_total` point, with `command="mcp"` and `status="terminated"`

#### Scenario: The handler takes the record before the command returns

- **WHEN** the handler runs with the default action while a command is in flight, and that command then returns 0
- **THEN** the collector holds exactly one `devops_cli_command_total` point for that command, with `status="terminated"`
- **AND** the collector holds no point for that command with `status="ok"`

#### Scenario: The command counted its exit before the handler runs

- **WHEN** a command counts its own exit, and the handler then runs with the default action before the command clears its record
- **THEN** the collector holds exactly one `devops_cli_command_total` point for that command, with the status of that exit, and one `devops_cli_command_duration_seconds` observation for it
- **AND** the collector holds the span `cli.<command>` with `cli.status` set to `terminated`

## ADDED Requirements

### Requirement: A SIGTERM after the claim defers the count

When SIGTERM arrives with the default action after `main.py` claims the exit of the command in flight and before both command metric points are emitted, the SIGTERM handler SHALL defer its work. `main.py` SHALL run the deferred handler after both points are emitted.

#### Scenario: The signal comes after the claim

- **WHEN** a command in flight claims its exit and SIGTERM arrives with the default action before the command emits both points
- **THEN** the collector holds exactly one `devops_cli_command_total` point with the status of the command's own exit and one `devops_cli_command_duration_seconds` observation for it
- **AND** the collector holds the span `cli.<command>` with `cli.status` set to `terminated`
- **AND** the handler stops the process after both points are exported

### Requirement: SIGTERM between the two emits waits for the second emit

When SIGTERM arrives with the default action after the first of the two command metric points is emitted and before the second, the SIGTERM handler SHALL defer its work until both points are emitted.

#### Scenario: The signal comes between the two emits

- **WHEN** SIGTERM arrives with the default action after the first command metric point is emitted and before the second
- **THEN** the collector holds exactly one `devops_cli_command_total` point and one `devops_cli_command_duration_seconds` observation for the command
- **AND** the handler stops the process only after the second point

### Requirement: SIGTERM before the claim counts the terminated command

A SIGTERM that arrives before `main.py` claims the exit of the command in flight SHALL count the command once with the status `terminated` and SHALL add one `devops_cli_command_duration_seconds` observation. The later claim SHALL add no point.

#### Scenario: The signal comes before the claim

- **WHEN** SIGTERM arrives with the default action while a command is in flight and before the command claims its exit
- **THEN** the collector holds exactly one `devops_cli_command_total` point with `status="terminated"` and one `devops_cli_command_duration_seconds` observation for the command
- **AND** the later claim adds no point

### Requirement: The deferred handler ends before a later signal

The deferral SHALL end before the deferred handler runs, so a later SIGTERM takes the normal stop path and adds no second count.

#### Scenario: The signal comes after the deferred handler

- **WHEN** SIGTERM arrives with the default action after the deferred handler ran and before `_delegate` clears the command in flight
- **THEN** the collector holds no second `devops_cli_command_total` point and no second `devops_cli_command_duration_seconds` observation for the command
- **AND** the handler takes the normal stop path
