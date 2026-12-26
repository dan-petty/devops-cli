# mcp-dispatch Specification

## Purpose

How one MCP tool call reaches the CLI: the call runs one `devops` command in a child process that the process runner owns, the child knows it serves a tool call, a dry-run parent still runs it, a start that fails names the tool, a failed call writes no argument to a log record, and one command runs at a time by default.

## Requirements

### Requirement: Each MCP tool call runs in a child process
The dispatcher SHALL run each tool call as one child process: the Python interpreter of the server with `-P -W ignore -m devops_cli.entry` and the words of its command, through the process seam with its timeout, the pipes of both streams and an empty stdin. It SHALL return the exit code of the child and its combined output, or its stdout alone for a brain command that succeeds, `Success` for an empty output with exit code 0 and `no output captured` for an empty output with another code.

#### Scenario: A tool call is dispatched
- **WHEN** A test dispatches `devops workspace -h` with a timeout of 60 seconds over the process fake.
- **THEN** The recorded request holds the argv of the interpreter, `-P`, `-W`, `ignore`, `-m`, `devops_cli.entry` and `workspace -h`, the timeout, both pipes and an empty stdin, and the dispatch returns the exit code and the output of the fake.

#### Scenario: An empty answer
- **WHEN** The process fake answers a tool call with exit code 0 and no output.
- **THEN** The dispatch returns exit code 0 and the text `Success`.

#### Scenario: A normal child keeps its result
- **WHEN** `uv run pytest -q tests/ai/mcp/test_dispatcher_cancellation.py -k normal_child` dispatches a call over `process_fake` that answers exit code 7, `out` on stdout and `err` on stderr, and then dispatches a second call on the same one slot with a timeout of 5 s
- **THEN** the first dispatch returns exit code 7 and a text that holds `out` and `err`, and the second dispatch returns the answer of the fake.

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

### Requirement: One command runs at a time by default
A dispatcher that is built with no slot count SHALL run at most `DEFAULT_MCP_MAX_CONCURRENT_COMMANDS` commands at once, and that value SHALL be 1. The stdio server SHALL use such a dispatcher.

#### Scenario: The default concurrency
- **WHEN** `uv run pytest -q tests/commands/test_mcp_serve_stdio_and_sse.py -k own_slots` runs `devops mcp serve` with a stub start of FastMCP
- **THEN** its dispatcher has `DEFAULT_MCP_MAX_CONCURRENT_COMMANDS` slots, which is 1 in `src/devops_cli/config/defaults.py`.

### Requirement: The HTTP server runs two commands at the same time
`devops mcp serve --transport streamable-http` SHALL run its tools on a dispatcher with `DEFAULT_MCP_HTTP_MAX_CONCURRENT_COMMANDS` slots, and that value SHALL be 2, so one slow call does not hold back the calls of other clients. The stdio server SHALL keep `DEFAULT_MCP_MAX_CONCURRENT_COMMANDS` slots. The container of Deployment `mcp-server` SHALL have a CPU limit of one core for each slot, so each of two children that start at once gets one core.

#### Scenario: Each server has its own slots
- **WHEN** `uv run pytest -q tests/commands/test_mcp_serve.py tests/commands/test_mcp_serve_stdio_and_sse.py -k own_slots` runs `devops mcp serve` with a stub start of FastMCP, and with `--transport streamable-http` and the `server_starter` fixture
- **THEN** the stdio server serves on `DEFAULT_MCP_MAX_CONCURRENT_COMMANDS` slots, and the streamable-http server on `DEFAULT_MCP_HTTP_MAX_CONCURRENT_COMMANDS` slots.

#### Scenario: Two calls run at the same time
- **WHEN** `uv run pytest -q tests/ai/mcp/test_mcp_dispatcher.py -k same_time` dispatches two commands on a dispatcher with `DEFAULT_MCP_HTTP_MAX_CONCURRENT_COMMANDS` slots, and the children wait on one barrier for two parties
- **THEN** both calls return their output, and the barrier does not break.

#### Scenario: Two calls next to each other
- **WHEN** after the release, an agent opens a session on `/planning/mcp` with curl through `kubectl --context "$ctx" -n devops port-forward svc/mcp-server 18001:8001` (an `initialize` request, the `Mcp-Session-Id` header of its answer, and a `notifications/initialized` request), sends a JSON-RPC `tools/call` request for `gh_issue_view` with that header, 3 times alone, 3 times while a `k8s_status` request runs, and 3 times while a `gh_issue_triage` request runs, and reads the `data:` line of each `text/event-stream` answer
- **THEN** each response is HTTP 200 with `isError` false, and the median time of each group of requests next to another request is less than 1.5 times the median time of the requests alone. The result gives the throttled CFS periods of container `mcp-server` next to the times.

### Requirement: The wait for a slot counts against the timeout of the call
The dispatcher SHALL wait for a free slot for at most the timeout of the call, and SHALL give the child only the part of the timeout that the wait left. When no slot is free within the timeout, or a call that had to wait for its slot finds no time left, the call SHALL start no child and SHALL return exit code 124 and a message that names the command. A call that finds a free slot at once SHALL give its child the whole timeout.

#### Scenario: No free slot
- **WHEN** `uv run pytest -q tests/ai/mcp/test_mcp_dispatcher.py -k no_free_slot` dispatches a slow command on a dispatcher with one slot, and then a second command with a timeout of 0 s
- **THEN** the second call returns exit code 124 and `No command slot was free within 0 seconds: devops gh issue view 1`, and no child starts.

#### Scenario: A failed child frees its slot
- **WHEN** `uv run pytest -q tests/ai/mcp/test_mcp_dispatcher.py -k slot_back` makes the child of a call on one slot time out, or fail to start, and then dispatches a second call with a timeout of 1 s
- **THEN** the second call returns the output of its child, not 124.

#### Scenario: The child gets the rest of the timeout
- **WHEN** `uv run pytest -q tests/ai/mcp/test_mcp_dispatcher.py -k part_of_the_timeout` dispatches a command with a timeout of 5 s while a slow command holds the one slot, and the `clock` fixture moves 1 s when the call starts its wait
- **THEN** the child of the second call gets a timeout of 4 s, and both calls return their output.

#### Scenario: No time left after the wait
- **WHEN** `uv run pytest -q tests/ai/mcp/test_mcp_dispatcher.py -k no_time_left` holds the only slot, moves the `clock` fixture past the timeout, and releases the slot to the waiting dispatch
- **THEN** the waiting dispatch returns exit code 124 and starts no child.

### Requirement: A cancelled call stops its child and frees its slot
The dispatcher SHALL pass a cancellation probe to the process runner. When a client stops a running call, the probe SHALL raise, the dispatch SHALL re-raise the error, and the dispatcher SHALL release the slot. The process runner stops the child process tree (see `process-seam`).

#### Scenario: A stopped call
- **WHEN** `uv run pytest -q tests/ai/mcp/test_dispatcher_cancellation.py -k stopped_call` dispatches a call on one slot from an AnyIO worker thread (`anyio.to_thread.run_sync`) over `process_fake` with an answer whose `side_effect` calls the `cancel_probe` that the call holds until the probe raises, and cancels the task of that thread, and then dispatches a second call with a timeout of 5 s
- **THEN** the recorded call holds a `cancel_probe`, the first dispatch raised the error of the probe, and the second dispatch returns the answer of the fake.

### Requirement: The default cancellation probe
The default cancellation probe SHALL call `anyio.from_thread.check_cancelled()` and SHALL treat the `RuntimeError` that the call raises outside an AnyIO worker thread as no cancellation.

#### Scenario: The default probe in a plain thread
- **WHEN** `uv run pytest -q tests/ai/mcp/test_dispatcher_cancellation.py -k default_probe` dispatches a call from a plain thread over `process_fake` with an answer whose `side_effect` calls the `cancel_probe` that the call holds
- **THEN** the probe returns and raises no `RuntimeError`.

### Requirement: A timeout keeps its stop and its slot
The dispatcher SHALL return exit code 124 for a child that the runner reports as timed out, and SHALL release the slot.

#### Scenario: A child that outlives its timeout
- **WHEN** `uv run pytest -q tests/ai/mcp/test_dispatcher_cancellation.py -k timeout_slot` dispatches a call with a timeout of 1 s over `process_fake` that raises `subprocess.TimeoutExpired`, and then dispatches a second call on the same one slot with a timeout of 5 s
- **THEN** the first dispatch returns exit code 124 and `Command timed out after 1 seconds`, and the second dispatch returns the answer of the fake.

### Requirement: The child renders for a wide terminal

The dispatcher SHALL set `COLUMNS` to `160` in the environment of the child `devops` process. The dispatcher SHALL remove trailing spaces from each line of the output that it returns.

#### Scenario: A generated tool returns a 120-column table

- **WHEN** a test in `tests/ai/mcp/test_mcp_dispatcher.py` runs a generated tool whose stub child renders a 120-column Rich table at the width of the `COLUMNS` in its environment
- **THEN** the child environment holds `COLUMNS=160`, each column head is whole, and no output line ends with a space
