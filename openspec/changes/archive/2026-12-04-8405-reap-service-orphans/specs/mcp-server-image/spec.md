## ADDED Requirements

### Requirement: The MCP server image reaps the orphans of a command
The entrypoint of the MCP server image SHALL start `devops` under an init process that is PID 1 of the container and reaps each orphaned child process.

#### Scenario: A command leaves an orphan
- **WHEN** a command in an MCP server container ends while a child process of it still runs, and that child then ends
- **THEN** no process of the container is in state `Z` one second later

#### Scenario: The image loses the init
- **WHEN** the first program of the entrypoint of the built MCP server image does not reap an orphan
- **THEN** the smoke check of the MCP server image fails
