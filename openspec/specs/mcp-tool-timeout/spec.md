# mcp-tool-timeout Specification

## Purpose
Enforce bounded execution deadlines across the child process and the external commands of MCP tool invocations so that hung commands stop within their configured timeout budgets and report clear errors.

## Requirements

### Requirement: Each gh resource waits longer than a GitHub read
The MCP server SHALL dispatch the command of each `resource://gh/` resource with the bound `DEFAULT_MCP_TOOL_TIMEOUT_SECONDS`, which is longer than the GitHub session read bound `DEFAULT_GH_SESSION_READ_TIMEOUT_SECONDS`. Thus a GitHub read in the command stops before the dispatch, and the resource gets the error of the read.

#### Scenario: Each gh resource gets the bound around a GitHub read
- **WHEN** a client reads each of the four `resource://gh/` resources: `pages/status`, `issues/status`, `project/status` and `views/status`
- **THEN** the dispatcher gets the command of each one with the bound `DEFAULT_MCP_TOOL_TIMEOUT_SECONDS`

### Requirement: Each GitHub MCP tool waits longer than a GitHub read
The MCP server SHALL dispatch the command of each `gh` and `pr` tool of `CONST_MCP_EXPOSURE_TABLE` with the bound `CONST_MCP_GITHUB_TOOL_TIMEOUT_SECONDS`, which is longer than the GitHub session read bound `DEFAULT_GH_SESSION_READ_TIMEOUT_SECONDS`. Thus a GitHub read in the command stops before the dispatch, and the tool gets the error of the read.

#### Scenario: Each GitHub tool gets the bound around a GitHub read
- **WHEN** the test reads every `gh` and `pr` row of `CONST_MCP_EXPOSURE_TABLE`
- **THEN** each row's timeout equals `CONST_MCP_GITHUB_TOOL_TIMEOUT_SECONDS` and is above `DEFAULT_GH_SESSION_READ_TIMEOUT_SECONDS`

### Requirement: Every MCP tool call stops at its timeout
The MCP server and dispatcher SHALL enforce each tool's configured timeout for each command that a tool runs. The dispatcher SHALL start the command as a child process with the timeout of the tool, and the process runner SHALL stop that child and its descendants when the timeout passes.

#### Scenario: A command exceeds its timeout
- **WHEN** An MCP tool runs a command that outlasts its configured timeout.
- **THEN** The process runner stops the child and its descendants within the timeout budget, and the dispatcher returns exit code 124 with a message naming the command.

#### Scenario: A tool call that outlasts its timeout
- **WHEN** A test makes the process fake answer a tool call of `devops workspace -h` only after its timeout of 0.1 seconds.
- **THEN** The dispatch returns exit code 124 and the text `Command timed out after 0.1 seconds: devops workspace -h`.

### Requirement: The tf_apply tool waits until tofu has saved its state
The dispatcher SHALL run `devops tf apply` with the `interrupt_grace` of `DEFAULT_MCP_TF_INTERRUPT_GRACE_SECONDS`, which is longer than the grace that the nested `devops` gives `tofu` and the stop after it. So a timeout or a cancelled call interrupts the nested `devops` one time and waits for it. The command of each other tool SHALL run without a grace.

#### Scenario: A tf_apply call and a tf_plan call
- **WHEN** a test dispatches `devops tf apply --auto-approve .` and `devops tf plan .` over `process_fake`
- **THEN** the grace of the first call is longer than `DEFAULT_TF_INTERRUPT_GRACE_SECONDS` and `DEFAULT_SHELL_STOP_GRACE_SECONDS` together, and the second call has none
