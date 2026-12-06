## REMOVED Requirements

### Requirement: Every MCP tool stops at its timeout
**Reason**: The requirement bounds "external and in-process commands", and its scenario names an in-process command that runs past its timeout. The dispatcher runs no command in process any more, so both the text and the scenario name a case that cannot arise.
**Migration**: The requirement "Every MCP tool call stops at its timeout" of this capability holds the same deadline for the child process that the process runner starts and stops.

## ADDED Requirements

### Requirement: Every MCP tool call stops at its timeout
The MCP server and dispatcher SHALL enforce each tool's configured timeout for each command that a tool runs. The dispatcher SHALL start the command as a child process with the timeout of the tool, and the process runner SHALL stop that child and its descendants when the timeout passes.

#### Scenario: A command exceeds its timeout
- **WHEN** An MCP tool runs a command that outlasts its configured timeout.
- **THEN** The process runner stops the child and its descendants within the timeout budget, and the dispatcher returns exit code 124 with a message naming the command.

#### Scenario: A tool call that outlasts its timeout
- **WHEN** A test makes the process fake answer a tool call of `devops workspace -h` only after its timeout of 0.1 seconds.
- **THEN** The dispatch returns exit code 124 and the text `Command timed out after 0.1 seconds: devops workspace -h`.
