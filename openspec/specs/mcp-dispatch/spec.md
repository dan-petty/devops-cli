# mcp-dispatch Specification

## Purpose

How one MCP tool call reaches the CLI: the call runs one `devops` command in a child process that the process runner owns, the child knows it serves a tool call, a dry-run parent still runs it, a start that fails names the tool, a failed call writes no argument to a log record, and one command runs at a time by default.

## Requirements

### Requirement: Each MCP tool call runs in a child process
The dispatcher SHALL run each tool call as one child process: the Python interpreter of the server with `-P -m devops_cli.entry` and the words of the tool's command, started through the process seam with the tool's timeout, the pipes of both streams and an empty stdin. It SHALL return the exit code of that child and its combined output, `Success` for an empty output with exit code 0 and `no output captured` for an empty output with another code.

#### Scenario: A tool call is dispatched
- **WHEN** A test dispatches `devops workspace -h` with a timeout of 60 seconds over the process fake.
- **THEN** The recorded request holds the argv of the interpreter, `-P`, `-m`, `devops_cli.entry` and `workspace -h`, the timeout, both pipes and an empty stdin, and the dispatch returns the exit code and the output of the fake.

#### Scenario: An empty answer
- **WHEN** The process fake answers a tool call with exit code 0 and no output.
- **THEN** The dispatch returns exit code 0 and the text `Success`.

### Requirement: The child carries the MCP call marker
The dispatcher SHALL set `DEVOPS_CLI_MCP_CALL=1` in the environment of the child, and `in_mcp_call()` SHALL return true when that variable is set and no context variable marks a call.

#### Scenario: The marker in the child environment
- **WHEN** A test dispatches a tool call over the process fake.
- **THEN** The recorded environment holds `DEVOPS_CLI_MCP_CALL=1`.

#### Scenario: A command reads the marker
- **WHEN** A test sets `DEVOPS_CLI_MCP_CALL=1` and calls `in_mcp_call()`.
- **THEN** `in_mcp_call()` returns true.

### Requirement: A dry-run parent runs the child
The dispatcher SHALL mark its process request as a local read, so that a dry-run parent starts the child, which reads `DEVOPS_CLI_DRY_RUN` and plans its own writes.

#### Scenario: A tool call in a dry-run parent
- **WHEN** The process is a dry run and a test dispatches a tool call over the process fake.
- **THEN** The recorded request holds the local read mark, the fake answers with its scripted output rather than planning the call, and the dispatch returns that output.

### Requirement: A dispatch that cannot start the command names the tool
The dispatcher SHALL return exit code 1 with a text that names the command path of the call and the class of the error when the child process does not start.

#### Scenario: A child that does not start
- **WHEN** A test makes the process fake raise `OSError` with the errno of an argument list that is too long for a tool call of `devops gh pr view`.
- **THEN** The dispatch returns exit code 1 and a text that holds `devops gh` and `OSError`.

### Requirement: A NUL byte in an argument is refused before a child starts
The dispatcher SHALL refuse a command line that holds an argument with a NUL byte by raising `ValidationError`, and no child process SHALL start.

#### Scenario: A NUL byte in an argument
- **WHEN** A test dispatches `devops gh issue view` with an argument that holds a NUL byte over the process fake.
- **THEN** The dispatch raises `ValidationError` and the process fake records no call.

### Requirement: A failed dispatch writes no argument to a log record
A dispatch that outlasts its timeout or does not start SHALL write one warning record that names the command path of the call and the class of the error, and no record of the dispatcher SHALL hold an argument value or the message of an error.

#### Scenario: A timeout with an argument
- **WHEN** A test dispatches `devops gh issue comment 1 --body private-text` with a timeout the process fake outlasts.
- **THEN** One warning record names `devops gh issue comment`, and no record holds `private-text`.

### Requirement: Two commands run at the same time by default
The dispatcher SHALL run at most `DEFAULT_MCP_MAX_CONCURRENT_COMMANDS` commands at once, and that value SHALL be 2, so one slow call does not hold back the calls of other clients.

#### Scenario: The default concurrency
- **WHEN** a reader reads `DEFAULT_MCP_MAX_CONCURRENT_COMMANDS` in `src/devops_cli/config/defaults.py`
- **THEN** the value is 2.

#### Scenario: Two calls run at the same time
- **WHEN** `uv run pytest -q tests/ai/mcp/test_mcp_dispatcher.py -k same_time` dispatches two commands whose children wait on one barrier for two parties
- **THEN** both calls return their output, and the barrier does not break.
