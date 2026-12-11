## ADDED Requirements

### Requirement: A SIGTERM that ends the process counts the command in flight once

When SIGTERM ends the process with the default action and a command is in flight, the CLI SHALL export one `devops_cli_command_total` point with `status="terminated"` and one `devops_cli_command_duration_seconds` point for that command. The CLI SHALL export both before the process stops.

A command whose exit that handler recorded SHALL add no second count.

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

### Requirement: A handler that is not the default action records no terminated exit

Where the handler before SIGTERM is a Python callable or `SIG_IGN`, the CLI SHALL export no `status="terminated"` point. The command then returns to the code that records its own exit.

#### Scenario: A Python handler before the CLI handler

- **WHEN** SIGTERM arrives with the default action replaced by a Python callable while a command is in flight
- **THEN** the collector holds no `devops_cli_command_total` point with `status="terminated"`

#### Scenario: SIG_IGN before the CLI handler

- **WHEN** SIGTERM arrives with `SIG_IGN` as the handler before the CLI handler while a command is in flight
- **THEN** the collector holds no `devops_cli_command_total` point with `status="terminated"`

### Requirement: No command in flight records no command exit

A SIGTERM that ends the process SHALL export no `devops_cli_command_total` point when no command is in flight. An example is a process that answers a help query or a version.

#### Scenario: SIGTERM with the default action and no command in flight

- **WHEN** SIGTERM arrives with the default action and no command in flight
- **THEN** the collector holds no `devops_cli_command_total` point with any status

### Requirement: The command span ends with the status terminated

On the SIGTERM that ends the process, the CLI SHALL set `cli.status` to `terminated` on the open `cli.<command>` span and SHALL end that span. Then the span reaches the trace backend with the other spans of the process.

#### Scenario: The handler ends the open command span

- **WHEN** the handler runs with the default action while a `cli.<command>` span is open
- **THEN** the collector holds one ended span named `cli.<command>` whose `cli.status` is `terminated`

### Requirement: The telemetry page names the terminated status

The telemetry page `docs/TELEMETRY.md` SHALL name `terminated` among the status values of `devops_cli_command_total`. Its SIGTERM sentence SHALL say that the command in flight is counted with that status and that its span ends.

#### Scenario: The page is generated from its prose and its instrument descriptions

- **WHEN** `uv run devops docs generate` runs on the tree of the change
- **THEN** `git diff --exit-code docs/TELEMETRY.md` exits 0
- **AND** `grep -q terminated docs/TELEMETRY.md` exits 0
