# Spec Delta

## MODIFIED Requirements

### Requirement: Each MCP tool call runs in a child process
The dispatcher SHALL run each tool call as one child process: the Python interpreter of the server with `-P -m devops_cli.entry` and the words of the tool's command, started through the process seam with the tool's timeout, the pipes of both streams and an empty stdin. It SHALL return the exit code of that child and its combined output, `Success` for an empty output with exit code 0 and `no output captured` for an empty output with another code.

#### Scenario: A tool call is dispatched
- **WHEN** A test dispatches `devops workspace -h` with a timeout of 60 seconds over the process fake.
- **THEN** The recorded request holds the argv of the interpreter, `-P`, `-m`, `devops_cli.entry` and `workspace -h`, the timeout, both pipes and an empty stdin, and the dispatch returns the exit code and the output of the fake.

#### Scenario: An empty answer
- **WHEN** The process fake answers a tool call with exit code 0 and no output.
- **THEN** The dispatch returns exit code 0 and the text `Success`.

#### Scenario: A normal child keeps its result
- **WHEN** `uv run pytest -q tests/ai/mcp/test_dispatcher_cancellation.py -k normal_child` dispatches a call over `process_fake` that answers exit code 7, `out` on stdout and `err` on stderr, and then dispatches a second call on the same one slot with a timeout of 5 s
- **THEN** the first dispatch returns exit code 7 and a text that holds `out` and `err`, and the second dispatch returns the answer of the fake.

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

## ADDED Requirements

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
