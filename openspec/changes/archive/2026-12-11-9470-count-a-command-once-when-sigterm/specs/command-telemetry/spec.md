## MODIFIED Requirements

### Requirement: A SIGTERM that ends the process counts the command in flight once

When SIGTERM ends the process with the default action and a command is in flight, the CLI SHALL export one `devops_cli_command_total` point with `status="terminated"` and one `devops_cli_command_duration_seconds` point for that command. The CLI SHALL export both before the process stops.

A command whose exit that handler recorded, or that counted its own exit before that handler ran, SHALL add no second count.

A SIGTERM while `main.py` counts the exit can drop that count (#9487).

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
